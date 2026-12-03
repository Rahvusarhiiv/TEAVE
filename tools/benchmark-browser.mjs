// Local Chromium worker benchmark (requires Playwright and a Pyodide distribution).
// Usage: node tools/benchmark-browser.mjs PYODIDE_DIR DEPS_ZIP BASELINE_WHL NEW_WHL SAMPLE_TXT [LANG]
// DEPS_ZIP contains langdetect, phonenumbers, and six at its root.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createServer} from "node:http";
import {createRequire} from "node:module";
import {basename, join} from "node:path";

const [pyodide, deps, baseline, candidate, document, language = "et"] = process.argv.slice(2);
if (!document) throw new Error("Provide Pyodide dir, dependencies ZIP, old and new wheels, and sample");
const {chromium} = createRequire(import.meta.url)(process.env.TEAVE_PLAYWRIGHT_PATH || "playwright");
const worker = `
import {loadPyodide} from "/pyodide/pyodide.mjs";
onmessage = async ({data}) => {
    try {
        const py = await loadPyodide({indexURL: location.origin + "/pyodide/"});
        for (const [url, directory] of [["/deps", "/deps"], ["/" + data.wheel, "/package"]]) {
            const archive = await (await fetch(url)).arrayBuffer();
            py.unpackArchive(archive, "zip", {extractDir:directory});
        }
        py.globals.set("sample_text", await (await fetch("/sample")).text());
        py.globals.set("lang", data.language);
        py.globals.set("variant", data.variant);
        const report = await py.runPythonAsync(\`
import sys, json, statistics, time, hashlib
from dataclasses import asdict
sys.path[:0] = ['/package', '/deps']
from teave.browser import BrowserAnalyzer

analyzer = BrowserAnalyzer(accelerate=(variant == 'wasm')) if variant != 'baseline' else BrowserAnalyzer()
async def measure(tasks):
    elapsed = []
    for _ in range(10):
        start = time.perf_counter()
        result = await analyzer.analyze(sample_text, lang, tasks=tasks)
        elapsed.append(1000 * (time.perf_counter() - start))
    data = asdict(result.analysis)
    return {
        'first_ms': round(elapsed[0], 1),
        'median_ms': round(statistics.median(elapsed[1:]), 1),
        'dates': len(result.analysis.dates),
        'pii': len(result.analysis.pii),
        'digest': hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
        'accelerated_tasks': getattr(result, 'accelerated_tasks', ()),
    }

result = {'characters': len(sample_text)}
for key, tasks in [('together', ('datetime', 'pii')), ('dates', ('datetime',)), ('pii', ('pii',))]:
    result[key] = await measure(tasks)
json.dumps(result)
\`);
        postMessage(JSON.parse(report));
    } catch (error) {
        postMessage({error: String(error)});
    }
};
`;

const assets = {"/deps": deps, "/baseline": baseline, "/candidate": candidate, "/sample": document};
const server = createServer(async (req, res) => {
    try {
        const url = new URL(req.url, "http://localhost").pathname;
        if (url === "/") return res.writeHead(200, {"Content-Type": "text/html"}).end("<!doctype html>");
        if (url === "/worker.mjs") return res.writeHead(200, {"Content-Type": "text/javascript"}).end(worker);
        const file = url.startsWith("/pyodide/") ? join(pyodide, basename(url)) : assets[url];
        if (file) return res.writeHead(200, {"Content-Type":
            file.endsWith(".wasm") ? "application/wasm" :
            /\.m?js$/.test(file) ? "text/javascript" : "application/octet-stream"}).end(await readFile(file));
        res.writeHead(404).end();
    } catch (error) {
        res.destroy(error);
    }
});

await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
    browser = await chromium.launch();
    const page = await browser.newPage();
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    const results = {};
    for (const variant of ["baseline", "python", "wasm"]) {
        results[variant] = await page.evaluate(({variant, language}) => new Promise((resolve, reject) => {
            const worker = new Worker("/worker.mjs", {type: "module"});
            const timeout = setTimeout(() => { worker.terminate(); reject(new Error("Benchmark timed out")); }, 120_000);
            worker.onmessage = ({data}) => {
                clearTimeout(timeout);
                worker.terminate();
                if (data.error) reject(new Error(data.error));
                else resolve(data);
            };
            worker.onerror = event => {
                clearTimeout(timeout);
                worker.terminate();
                reject(new Error(event.message));
            };
            worker.postMessage({variant, language, wheel: variant === "baseline" ? "baseline" : "candidate"});
        }), {variant, language});
    }
    console.log(JSON.stringify({chromium: browser.version(), ...results}, null, 2));
    assert.deepEqual(results.wasm.together.accelerated_tasks, ["datetime", "pii"]);
    for (const mode of ["python", "wasm"])
        for (const task of ["together", "dates", "pii"])
            assert.equal(results[mode][task].digest, results.baseline[task].digest);
} finally {
    await browser?.close();
    server.close();
}
