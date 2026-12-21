"""Verify identify_service URL validation (no external network needed).

All hosts (including private / loopback / link-local / intranet hosts) are
allowed so self-hosted sites can be identified; only non-http(s) schemes,
missing hostnames and invalid ports are rejected.
"""
from __future__ import annotations

from app.services import identify_service as svc

allowed = [
    "http://10.10.1.100:8090/HXCloud",
    "http://127.0.0.1/",
    "http://localhost/",
    "http://192.168.1.1/",
    "http://172.16.0.1/",
    "http://169.254.169.254/latest/meta-data/",
    "http://metadata.google.internal/",
    "http://[::1]/",
    "https://example.com/path?a=1",
]
for url in allowed:
    try:
        svc.validate_url(url)
    except svc.IdentifyError as exc:
        raise AssertionError(f"URL should be allowed: {url} ({exc})")

assert svc.validate_url("http://10.10.1.100:8090/HXCloud") == "http://10.10.1.100:8090/HXCloud"
assert svc.validate_url("https://example.com/path?a=1") == "https://example.com/path?a=1"
assert svc.validate_url("https://EXAMPLE.com") == "https://example.com/"
assert svc.validate_url("http://[::1]:8080") == "http://[::1]:8080/"
assert svc.validate_url("https://example.com") == "https://example.com/"

rejected = [
    "ftp://example.com/",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "http:///no-host",
    "http://example.com:badport/",
]
for url in rejected:
    try:
        svc.validate_url(url)
    except svc.IdentifyError:
        pass
    else:
        raise AssertionError(f"URL should be rejected: {url}")

print("IDENTIFY URL VALIDATION TEST: OK")
