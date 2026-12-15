import os

import pytest

from teave import PII_BACKEND
from teave._python_scanner import Scanner as PythonScanner


def test_installed_backend():
    assert PII_BACKEND in {"python", "rust"}
    if expected := os.getenv("TEAVE_EXPECT_BACKEND"):
        assert PII_BACKEND == expected


def test_python_scanner_codepoint_offsets_and_checksums():
    text = "📚Õie: 010101-123n; EE38 2200 2210 2014 5685; 2001:db8::1; https://example.org/a)."
    hits = [(text[start:end], label, status) for start, end, label, status in PythonScanner(1).scan(text)]
    assert hits == [
        ("010101-123n", "FI_PERSONAL_CODE", "checksum-and-calendar"),
        ("EE38 2200 2210 2014 5685", "IBAN_CODE", "checksum"),
        ("2001:db8::1", "IP_ADDRESS", "syntax"),
        ("https://example.org/a", "URL", "syntax"),
    ]


def test_python_scanner_matches_native_in_single_and_batched_mode():
    if PII_BACKEND != "rust":
        pytest.skip("Parity against Rust runs on each native wheel")
    from teave._native import Scanner as RustScanner

    examples = [
        "info@example.org", "xx@too-many-dots..ee", "aK@example.org",
        "aİ@example.org", "web@example.ee-invalid", "https://example.org/a",
        "httpſ://example.org", "www.example.org/x", "2001:db8::1", "::",
        "192.0.2.1", "192.01.2.1", "192.0.2.256", "192.0.2.1.5",
        "versioon 1.2.3.4", "v2.3.4.5", "[::]", "[::ffff:192.0.2.128]",
        "37605030299", "37605030298", "010101-123N", "010101-123A",
        "290200A1239", "EE38 2200 2210 2014 5685", "EE38 2200 2210 2014 568K",
        "de89 3704 0044 0532 0130 00", "4111 1111 1111 1111", "4111-1111-1111-1111-5",
        "2223000048400011", "6221260000000000", "4111 1111 1111 1112", "79927398713",
    ]
    contexts = [
        ("", ""), ("🧪 Õie: ", ")."), ("Ö", "õ"), ("_", "_"),
        ("#", ";"), (".", "."), ("@", "-"), ("%", " 1"),
        ("\u0308", "\u0308"), ("\u200d", "\u200d"), ("\u2003", "\u2003"),
    ]
    texts = [left + example + right for example in examples for left, right in contexts]
    texts += [" ".join(examples), "🪆 " + "\n".join(examples), ""]
    python, rust = PythonScanner(4), RustScanner(4)
    assert python.scan_many(texts) == rust.scan_many(texts)
    assert python.scan_many(texts) == [python.scan(text) for text in texts]


def test_ip_addresses_exclude_version_numbers_and_bare_colons():
    text = "🧩 v1.2.3.4 versioon 2.3.4.5; ::::; ::; IP 192.0.2.1. IPv6: [::ffff:192.0.2.128]"
    hits = PythonScanner(1).scan(text)
    assert [text[start:end] for start, end, kind, _ in hits if kind == "IP_ADDRESS"] == [
        "192.0.2.1", "::ffff:192.0.2.128",
    ]
