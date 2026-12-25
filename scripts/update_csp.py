"""Generate deterministic CSP and referrer metadata for every HTML page."""

from __future__ import annotations

import argparse
import base64
import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
JSON_LD_RE = re.compile(
    r'<script\s+type="application/ld\+json">(.*?)</script>',
    re.DOTALL,
)
CSP_RE = re.compile(
    r'^\s*<meta\s+http-equiv="Content-Security-Policy"[^>]*\s*/>\n?',
    re.MULTILINE,
)
REFERRER_RE = re.compile(
    r'^\s*<meta\s+name="referrer"[^>]*\s*/>\n?',
    re.MULTILINE,
)
VIEWPORT_RE = re.compile(r'^(\s*<meta\s+name="viewport"[^>]*\s*/>\n)', re.MULTILINE)


def script_hashes(source: str) -> list[str]:
    """Return CSP hashes for the page's non-executable JSON-LD blocks."""
    hashes = []
    for payload in JSON_LD_RE.findall(source):
        digest = hashlib.sha256(payload.encode("utf-8")).digest()
        hashes.append(f"'sha256-{base64.b64encode(digest).decode('ascii')}'")
    return hashes


def policy_for(source: str) -> str:
    script_sources = " ".join(["'self'", *script_hashes(source)])
    directives = [
        "default-src 'self'",
        "base-uri 'none'",
        "object-src 'none'",
        f"script-src {script_sources}",
        "script-src-attr 'none'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self'",
        "font-src 'self'",
        "connect-src 'none'",
        "frame-src 'none'",
        "media-src 'none'",
        "worker-src 'none'",
        "form-action 'none'",
        "upgrade-insecure-requests",
    ]
    return "; ".join(directives)


def secured_source(source: str) -> str:
    """Replace generated security metadata without changing page content."""
    source = CSP_RE.sub("", source)
    source = REFERRER_RE.sub("", source)
    policy = policy_for(source)
    metadata = (
        f'  <meta http-equiv="Content-Security-Policy" content="{policy}" />\n'
        '  <meta name="referrer" content="no-referrer" />\n'
    )
    secured, count = VIEWPORT_RE.subn(r"\1" + metadata, source, count=1)
    if count != 1:
        raise ValueError("missing or ambiguous viewport metadata")
    return secured


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check",
        action="store_true",
        help="report stale metadata without modifying files",
    )
    args = parser.parse_args()

    stale = []
    for path in sorted(ROOT.rglob("*.html")):
        source = path.read_text(encoding="utf-8")
        secured = secured_source(source)
        if source == secured:
            continue
        if args.check:
            stale.append(path.relative_to(ROOT))
        else:
            path.write_text(secured, encoding="utf-8")

    if stale:
        for path in stale:
            print(f"stale CSP metadata: {path}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
