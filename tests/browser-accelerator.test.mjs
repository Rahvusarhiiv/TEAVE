import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import test from "node:test";

const wasm = process.env.TEAVE_TEST_WASM;

test("the browser Rust ABI uses code-point offsets and resets between calls", {skip: !wasm}, async () => {
    const bytes = await readFile(wasm);
    assert.deepEqual(WebAssembly.Module.imports(await WebAssembly.compile(bytes)), []);
    const {instance} = await WebAssembly.instantiate(bytes);
    const {memory, teave_abi_version, teave_input, teave_extract, teave_output} = instance.exports;
    assert.equal(teave_abi_version(), 1);
    function run(text, mode) {
        const input = new TextEncoder().encode(text);
        const ptr = teave_input(input.length);
        new Uint8Array(memory.buffer, ptr, input.length).set(input);
        const size = teave_extract(mode);
        assert.ok(size >= 0);
        assert.ok(new Uint8Array(memory.buffer, ptr, input.length).every(n => n === 0));
        return Array.from(new Uint32Array(memory.buffer, teave_output(), size));
    }

    assert.deepEqual(run("🚂õ19 ٢0 2", 0), [2, 6, 8]);
    assert.deepEqual(run("📜 Kirjuta: info@example.org. IP: 192.0.2.1.", 1), [11, 27, 0, 0, 33, 42, 2, 0]);
    assert.deepEqual(run("ää", 1), []);
    assert.deepEqual(run("4", 0), [0]);
    assert.deepEqual(run("", 0), []);
});
