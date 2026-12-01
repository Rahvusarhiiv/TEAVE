# Release TEAVE

Pull requests and merges to main test an sdist, a universal wheel, and platform wheels. A **version
tag on a commit already in main** runs the same checks, then publishes those
artifacts; ordinary pushes do not publish. PyPI versions are immutable, so
automatically uploading the same version on every commit would fail.

## One-time setup (repository and PyPI maintainers)

1. In GitHub Settings → Environments, create `pypi`. Restrict it to release tags
   matching `v*`; enable required reviewer approval where available. Protect
   main and consider a tag ruleset to limit who can create or move release tags.
2. In [PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/adding-a-publisher/),
   register a GitHub publisher for TEAVE:

   | Field | Value |
   | --- | --- |
   | Owner | Rahvusarhiiv |
   | Repository | TEAVE |
   | Workflow filename | release.yml |
   | Environment | pypi |

   If TEAVE has no release and was set up as a pending project, use
   [PyPI's pending-publisher form](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
   with the same values. No API token is needed.

## Each release

1. Update the version once in `Cargo.toml` (maturin derives Python metadata).
   Refresh `Cargo.lock` with `cargo check` and update `CHANGELOG.md` in the same PR.
2. After CI and review, merge the PR. From an up-to-date main, create and push
   the matching tag, e.g. `git tag -a v0.1.0 -m "TEAVE 0.1.0"` and
   `git push origin v0.1.0`.
3. Check GitHub Actions, approve the environment deployment if configured, and
   smoke-test `pip install TEAVE==0.1.0` from PyPI.

The publishing job alone receives OIDC rights and does not check out or execute
repository code. Artifacts are produced and tested by separate read-only jobs.
Native wheels target standard CPython (stable ABI starting at 3.10): Linux
x86-64/ARM64 (glibc 2.28+), macOS Intel/Apple Silicon, and Windows x64. The
universal `py3-none-any` wheel uses the same version and project metadata and
doesn't contain the extension. The optional PyTorch and ONNX backends depend
on their runtime wheel availability.

To build just the fallback on a build host with Python 3.11+:

```bash
python -m pip install build tomli-w twine
python tools/build_pure_wheel.py --outdir dist
python -m twine check --strict dist/*-py3-none-any.whl
```

Local checks with Rust and CPython installed:

```bash
python -m pip install '.[test,ner,onnx]' onnx maturin twine
python -m pytest
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
maturin build --locked --release --sdist
python -m twine check --strict target/wheels/*
```
