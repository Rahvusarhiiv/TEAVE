"""Build a compiler-free TEAVE wheel using the native build's project metadata."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib

import tomli_w

ROOT = Path(__file__).resolve().parents[1]


def build(outdir: Path, wasm: Path | None = None) -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
    # Version and all runtime dependencies come from the usual native build
    # inputs. Only the build backend and presence of the extension differ.
    project["dynamic"].remove("version")
    if not project["dynamic"]:
        del project["dynamic"]
    project["version"] = version
    config = {
        "build-system": {"requires": ["setuptools>=77"], "build-backend": "setuptools.build_meta"},
        "project": project,
        "tool": {"setuptools": {
            "packages": {"find": {"where": ["python"], "namespaces": False}},
            "package-data": {"teave": ["py.typed", "_pii_patterns.tsv", "_country_names_et.tsv", "_browser_*.mjs", "_accelerator.wasm"]},
        }},
    }

    with TemporaryDirectory(prefix="teave-pure-wheel-") as workdir:
        stage = Path(workdir)
        shutil.copytree(
            ROOT / "python" / "teave", stage / "python" / "teave",
            ignore=lambda folder, names: [
                name for name in names
                if name == "__pycache__"
                or not (Path(folder, name).is_dir() or name.endswith((".py", ".tsv", ".typed", ".mjs")))
            ],
        )
        for path in ("README.md", "LICENSE"):
            shutil.copyfile(ROOT / path, stage / path)
        if wasm is not None:
            with wasm.open("rb") as source:
                if source.read(8) != b"\x00asm\x01\x00\x00\x00":
                    raise ValueError("--wasm must be a WebAssembly v1 module")
            shutil.copyfile(wasm, stage / "python" / "teave" / "_accelerator.wasm")
        (stage / "pyproject.toml").write_text(tomli_w.dumps(config), encoding="utf-8")
        subprocess.run(
            [sys.executable, "-m", "build", "--wheel", "--outdir", str(outdir.resolve()), workdir],
            check=True,
        )
    if not (outdir / f"teave-{version}-py3-none-any.whl").is_file():
        raise RuntimeError("The build did not produce the expected universal TEAVE wheel")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=ROOT / "dist")
    parser.add_argument("--wasm", type=Path, help="Optional prebuilt browser accelerator; no build required")
    args = parser.parse_args()
    build(args.outdir, args.wasm)
