"""Time local extraction without model downloads; compare complete result digests."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path
from statistics import median
from time import perf_counter
from xml.etree import ElementTree

import teave


def sample(path, limit):
    if path.is_file():
        return path.read_bytes().decode("utf-8")[:limit]
    pages = []
    length = 0
    for file in sorted(path.glob("*.xml")):
        page = "\n\n".join(node.text for node in ElementTree.parse(file).iter()
                           if node.tag.rsplit("}", 1)[-1] == "Unicode" and node.text)
        pages.append(page)
        length += len(page) + 2
        if length >= limit + 2:
            break
    return "\n\n".join(pages)[:limit]


def measure(fn, repeats):
    start = perf_counter()
    value = fn()
    cold = (perf_counter() - start) * 1000
    timings = []
    for _ in range(repeats):
        start = perf_counter()
        fn()
        timings.append((perf_counter() - start) * 1000)
    return value, {"first_ms": round(cold, 1), "median_ms": round(median(timings), 1)}


def digest(value):
    return sha256(json.dumps(asdict(value), sort_keys=True).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=Path, help="UTF-8 text file or directory of PAGE XML")
    parser.add_argument("--language", default="et")
    parser.add_argument("--characters", type=int, default=50_000)
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--batch", type=int, default=0, help="Also test this many sample documents")
    parser.add_argument("--processes", type=int, default=0, help="Also use a reusable server pool for the batch")
    parser.add_argument("--export-text", type=Path, help="Write exact sample for a local browser benchmark")
    args = parser.parse_args()
    text = sample(args.document, args.characters)
    if not text:
        parser.error("No text found")
    if args.export_text:
        args.export_text.write_text(text, encoding="utf-8")
    analyzer = teave.Analyzer(workers=args.workers)
    report = {"version": teave.__version__, "pii_backend": teave.PII_BACKEND,
              "language": args.language, "characters": len(text), "workers": args.workers}
    for key, tasks in (("together", ("datetime", "pii")), ("dates", ("datetime",)), ("pii", ("pii",))):
        value, times = measure(lambda: analyzer.analyze(text, args.language, tasks=tasks), args.repeats)
        report[key] = {**times, "dates": len(value.dates), "pii": len(value.pii), "digest": digest(value)}
    if args.batch:
        docs = [text] * args.batch
        value, times = measure(lambda: analyzer.analyze_many(docs, args.language), args.repeats)
        report["batch"] = {**times, "documents": args.batch,
                           "same_results": all(digest(v) == report["together"]["digest"] for v in value)}
        if args.processes:
            with ProcessPoolExecutor(args.processes, mp_context=get_context("spawn")) as pool:
                value, times = measure(lambda: analyzer.analyze_many(
                    docs, args.language, process_pool=pool), args.repeats)
            report["process_batch"] = {**times, "documents": args.batch, "processes": args.processes,
                                       "same_results": all(digest(v) == report["together"]["digest"] for v in value)}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
