#!/usr/bin/env python3
"""Validate the restrictive CSP emitted for the packaged MaaleNex WebView app."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import sys


class PolicyParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.policies = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "meta":
            values = dict(attrs)
            if values.get("http-equiv", "").lower() == "content-security-policy":
                self.policies.append(values.get("content", ""))


path = Path(sys.argv[1])
parser = PolicyParser()
parser.feed(path.read_text(encoding="utf-8"))
if len(parser.policies) != 1:
    raise SystemExit(f"FAIL: expected one CSP meta tag, found {len(parser.policies)}")

directives = {}
for item in parser.policies[0].split(";"):
    parts = item.strip().split()
    if parts:
        name = parts[0].lower()
        if name in directives:
            raise SystemExit(f"FAIL: duplicate CSP directive {name}")
        directives[name] = parts[1:]

expected = {
    "default-src": ["'self'"],
    "base-uri": ["'none'"],
    "object-src": ["'none'"],
    "frame-src": ["'none'"],
    "child-src": ["'none'"],
    "form-action": ["'self'"],
    "script-src": ["'self'"],
    "script-src-attr": ["'none'"],
    "style-src": ["'self'", "'unsafe-inline'"],
    "style-src-attr": ["'unsafe-inline'"],
    "media-src": ["'self'"],
    "worker-src": ["'self'", "blob:"],
    "manifest-src": ["'self'"],
}
for name, values in expected.items():
    if directives.get(name) != values:
        raise SystemExit(f"FAIL: {name} expected {values}, got {directives.get(name)}")

for name in ("img-src", "font-src", "connect-src"):
    if "'self'" not in directives.get(name, []):
        raise SystemExit(f"FAIL: {name} must include 'self'")

for name in ("img-src", "font-src", "connect-src"):
    values = directives[name]
    if "*" in values or any("*." in value for value in values):
        raise SystemExit(f"FAIL: wildcard source in {name}: {values}")

connect = directives["connect-src"]
if "https://api.example.invalid" not in connect:
    raise SystemExit(f"FAIL: configured HTTPS API origin missing from connect-src: {connect}")
if connect.count("https://api.example.invalid") != 1:
    raise SystemExit(f"FAIL: API origin must occur exactly once: {connect}")
if "https://tiles.openfreemap.org" not in connect:
    raise SystemExit(f"FAIL: OpenFreeMap origin missing from connect-src: {connect}")
api_sources = [
    value for value in connect
    if value not in {"'self'", "https://api.example.invalid", "https://tiles.openfreemap.org"}
]
if api_sources:
    raise SystemExit(f"FAIL: unexpected external connect sources: {api_sources}")

for name, values in directives.items():
    if "'unsafe-eval'" in values:
        raise SystemExit(f"FAIL: unsafe-eval is prohibited in {name}")
    if name.startswith("script") and "'unsafe-inline'" in values:
        raise SystemExit(f"FAIL: unsafe-inline scripts are prohibited in {name}")

print("PASS: exactly one restrictive Content-Security-Policy is present")
print("PASS: exact HTTPS API origin is allowlisted for packaged requests")
print("PASS: OpenFreeMap is the only map-network origin")
print("PASS: wildcard hosts, unsafe-eval and inline scripts are prohibited")
