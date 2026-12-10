"""Optional, self-contained Rust/Wasm kernels for Pyodide."""

from importlib.resources import files
import sys

_KINDS = ("EMAIL_ADDRESS", "URL", "IP_ADDRESS", "EE_PERSONAL_CODE",
          "FI_PERSONAL_CODE", "CREDIT_CARD", "IBAN_CODE")
_VALIDATIONS = ("syntax", "checksum-and-calendar", "checksum")
_MAX_UTF8_BYTES = 16 * 1024 * 1024
_MIN_CHARS = 2048
_instance = None
_unavailable = False


class Accelerator:
    def __init__(self, exports, uint8array, uint32array):
        self._exports = exports
        self._uint8 = uint8array
        self._uint32 = uint32array

    def _words(self, text: str, mode: int):
        if len(text) > _MAX_UTF8_BYTES:
            raise ValueError("Text exceeds the accelerator buffer")
        encoded = text.encode("utf-8")
        if len(encoded) > _MAX_UTF8_BYTES:
            raise ValueError("Text exceeds the accelerator buffer")
        exports = self._exports
        pointer = exports.teave_input(len(encoded))
        self._uint8.new(exports.memory.buffer, pointer, len(encoded)).assign(encoded)
        length = exports.teave_extract(mode)
        if length < 0:
            raise ValueError("Invalid accelerator request")
        return self._uint32.new(exports.memory.buffer, exports.teave_output(), length).to_py().tolist()

    def digit_starts(self, text: str) -> list[int]:
        return self._words(text, 0)

    def pii(self, text: str) -> list[tuple[int, int, str, str]]:
        words = iter(self._words(text, 1))
        return [(start, end, _KINDS[kind], _VALIDATIONS[validation])
                for start, end, kind, validation in zip(words, words, words, words, strict=True)]


async def browser_accelerator(length: int) -> Accelerator | None:
    global _instance, _unavailable
    if sys.platform != "emscripten" or _unavailable or not _MIN_CHARS <= length <= _MAX_UTF8_BYTES:
        return None
    if _instance is None:
        try:
            from js import Uint8Array, Uint32Array, WebAssembly
            from pyodide.ffi import to_js

            data = files("teave").joinpath("_accelerator.wasm").read_bytes()
            exports = (await WebAssembly.instantiate(to_js(data))).instance.exports
            if exports.teave_abi_version() != 1:
                raise ValueError("Unknown TEAVE accelerator ABI")
            _instance = Accelerator(exports, Uint8Array, Uint32Array)
        except Exception:
            # Missing asset, restricted Wasm policy or incompatible host.
            _unavailable = True
    return _instance
