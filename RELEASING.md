# Release TEAVE

Pull requests test an sdist, a universal wheel, and platform wheels; only
the latest run for a given PR is kept running. Merging does not trigger a
third build. A **version tag on a commit already in main** builds and tests
the exact tagged revision, then publishes those artifacts. Creating a GitHub
Release for an existing tag does not trigger another run. Use the manual
workflow dispatch for validation without publishing (run it on a branch).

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

1. Update the version in `Cargo.toml`. Both maturin and the universal wheel
   builder derive Python package metadata from it. Refresh `Cargo.lock` with
   `cargo check` and update `CHANGELOG.md` in the same PR.
2. After CI and review, merge the PR. Fetch main and check that the tag does
   not already exist before tagging the merged version. For example:

   ```bash
   teave_version=0.2.13  # Set this to the version reviewed in the release PR.
   teave_tag="v${teave_version}"
   git fetch --no-tags origin main
   git show origin/main:Cargo.toml
   git ls-remote --tags origin "refs/tags/${teave_tag}"
   ```

   When the remote tag does not exist and the manifest matches the intended
   version, run `git tag -a "$teave_tag" origin/main -m "TEAVE $teave_version"`
   and `git push origin "refs/tags/$teave_tag"`. If the remote tag already exists,
   inspect it with `git fetch --no-tags origin "refs/tags/$teave_tag"` and
   `git show FETCH_HEAD:Cargo.toml`. Pushing the same tag again will not trigger
   a new run. If it points to the wrong revision, coordinate with a release
   maintainer before correcting an unpublished tag, or use a new release version.
3. Check GitHub Actions, approve the environment deployment if configured, and
   smoke-test `python -m pip install "TEAVE==$teave_version"` from PyPI.

The publishing job alone receives OIDC rights and does not check out or execute
repository code. Artifacts are produced and tested by separate read-only jobs.
Native wheels target standard CPython (stable ABI starting at 3.10): Linux
x86-64/ARM64 (glibc 2.28+), macOS Intel/Apple Silicon, and Windows x64. The
universal `py3-none-any` wheel uses the same version and project metadata and
doesn't contain the CPython extension. The released universal wheel includes
a browser-only Wasm data file. This is optional at runtime and building
the fallback alone does not require Rust. The optional PyTorch and ONNX backends depend
on their runtime wheel availability.

To build just the fallback on a build host with Python 3.11+:

```bash
python -m pip install build tomli-w twine
python tools/build_pure_wheel.py --outdir dist
python -m twine check --strict dist/*-py3-none-any.whl
```

To match the published browser-ready universal wheel, also build the optional
asset and pass it to the same script:

```bash
rustup target add wasm32-unknown-unknown
cargo rustc --release --locked --target wasm32-unknown-unknown -- -C strip=symbols
python tools/build_pure_wheel.py --outdir dist --wasm target/wasm32-unknown-unknown/release/_native.wasm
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
