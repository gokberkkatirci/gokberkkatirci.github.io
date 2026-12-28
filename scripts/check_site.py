#!/usr/bin/env python3
"""Run dependency-free structural checks for the static website."""

from __future__ import annotations

import ast
from collections import Counter
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

from update_csp import policy_for


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_POST_STRUCTURE = {
    "battery-chemistries": {"h2": 9, "h3": 15, "table": 3, "refs": 12},
    "bms-emc-basics": {"h2": 5, "h3": 22, "table": 6, "refs": 32},
    "bms-emc-report": {"h2": 15, "h3": 0, "table": 10, "refs": 13},
    "bms-emc-validation": {"h2": 6, "h3": 32, "table": 18, "refs": 34},
    "bms-soc-soh-estimation": {"h2": 11, "h3": 31, "table": 5, "refs": 69},
    "can-networks": {"h2": 14, "h3": 41, "table": 1, "refs": 38},
    "canopen": {"h2": 15, "h3": 3, "table": 4, "refs": 18},
    "chip-eis": {"h2": 12, "h3": 20, "table": 2, "refs": 102},
    "eis-data-analysis-methods": {"h2": 11, "h3": 28, "table": 2, "refs": 98},
    "eis-workflow-tutorial": {"h2": 10, "h3": 2, "table": 1, "refs": 28},
    "nonlinear-harmonic-eis": {"h2": 10, "h3": 24, "table": 1, "refs": 60},
}
CONVERSION_RESIDUE = {
    "double-escaped HTML entity": re.compile(r"&amp;(?:ndash|mdash|quot|#x27);", re.I),
    "paper-oriented wording": re.compile(r"\b(?:the|this) paper\b|supplementary material", re.I),
    "journal boilerplate": re.compile(
        r"<h[2-6][^>]*>\s*(?:<[^>]+>\s*)*(?:acknowledge?ments?|funding|competing interests?"
        r"|conflicts? of interest|author contributions?|supporting information"
        r"|data availability)\s*<|\bthis (?:manuscript|review article)\b",
        re.I,
    ),
    "malformed LaTeX URL": re.compile(r"\\url\s*https?://", re.I),
    "LaTeX emphasis command": re.compile(r"\{\\em\s+"),
    "duplicated section reference": re.compile(r"Sections?&nbsp;Section", re.I),
}
FORBIDDEN_PUBLIC_SUFFIXES = {
    ".arxml",
    ".asc",
    ".blf",
    ".dbc",
    ".eml",
    ".mf4",
    ".msg",
    ".ods",
    ".ppt",
    ".pptx",
    ".aux",
    ".bak",
    ".bbl",
    ".bib",
    ".csv",
    ".doc",
    ".docx",
    ".dta",
    ".env",
    ".key",
    ".keystore",
    ".log",
    ".jks",
    ".mobileprovision",
    ".odt",
    ".out",
    ".p12",
    ".pdf",
    ".pem",
    ".pfx",
    ".rtf",
    ".sqlite",
    ".sqlite3",
    ".swp",
    ".tex",
    ".tsv",
    ".xls",
    ".xlsx",
    ".db",
}
FORBIDDEN_PUBLIC_DIRECTORIES = {
    ".claude",
    ".idea",
    ".vscode",
    "Converted_for_DRTtools",
    "EIS_Fit_Results",
    "__pycache__",
    "build",
    "dist",
}
FORBIDDEN_PUBLIC_NAMES = {
    ".DS_Store",
    ".env",
    "id_ed25519",
    "id_rsa",
}
ALLOWED_PUBLIC_ARCHIVES = {Path("Codes/eis-fit-gui-source.zip")}
HARDWARE_PAGES = {
    Path("index.html"),
    Path("projects/can-isospi-adapter/index.html"),
    Path("projects/guitar-electronics/index.html"),
}
EMPLOYER_PATTERN = re.compile(r"conductix|wampfler|munich electrification|lilium", re.I)
MATH_PAGES = {
    Path("blog/battery-chemistries/index.html"),
    Path("blog/bms-emc-basics/index.html"),
    Path("blog/bms-soc-soh-estimation/index.html"),
    Path("blog/canopen/index.html"),
    Path("blog/chip-eis/index.html"),
    Path("blog/eis-data-analysis-methods/index.html"),
    Path("blog/eis-workflow-tutorial/index.html"),
    Path("blog/nonlinear-harmonic-eis/index.html"),
    Path("projects/gamry-eis-analysis/index.html"),
    Path("projects/multisine-eis/index.html"),
}
MATH_ASSETS = {
    "../../assets/vendor/katex/katex.min.css?v=0.17.0",
    "../../assets/vendor/katex/katex.min.js?v=0.17.0",
    "../../assets/vendor/katex/contrib/auto-render.min.js?v=0.17.0",
    "../../js/math.js?v=20261227b",
}
FORBIDDEN_PYTHON_IMPORTS = {
    "ftplib",
    "httpx",
    "requests",
    "smtplib",
    "socket",
    "subprocess",
    "urllib",
}
FORBIDDEN_PYTHON_CALLS = {"eval", "exec", "os.system"}
CREDENTIAL_PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"(?:github_pat_|gh[opusr]_)[A-Za-z0-9_]{20,}"),
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "Slack token": re.compile(r"xox[baprs]-[0-9A-Za-z-]{20,}"),
    "Stripe live key": re.compile(r"sk_live_[0-9A-Za-z]{20,}"),
}
LOCAL_PATH_PATTERN = re.compile(
    r"(?:/" r"Users/|/" r"home/|[A-Za-z]:\\Users\\)"
)
EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
VENDOR_HASHES = {
    Path("assets/fonts/inter/InterVariable.woff2"):
        "693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3",
    Path("assets/fonts/inter/InterVariable-Italic.woff2"):
        "e564f652916db6c139570fefb9524a77c4d48f30c92928de9db19b6b5c7a262a",
    Path("assets/vendor/katex/katex.min.css"):
        "a34ad8fc188e8f5a3af7ceaa2a58d7210c6c9171335a15bff2b48ebcd6a6f5b0",
    Path("assets/vendor/katex/katex.min.js"):
        "45fbe318fea878fdc0a111913dc1f87894b2c439360d0228c086ef313f213efc",
    Path("assets/vendor/katex/contrib/auto-render.min.js"):
        "e5372d199bcdae8b4de71d0f7ceba72a4ba12774a27c60a6f1f77d03b3228ee4",
}


class PageParser(HTMLParser):
    """Collect the page information needed by the checks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.ids: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.images: list[dict[str, str | None]] = []
        self.tags: Counter[str] = Counter()
        self.canonical = False
        self.og_image = False
        self.json_ld: list[str] = []
        self.csp: list[str] = []
        self.referrer: list[str] = []
        self.inline_handlers: list[str] = []
        self.inline_styles: list[str] = []
        self.inline_scripts = 0
        self.external_subresources: list[str] = []
        self.unsafe_blank_targets: list[str] = []
        self._json_ld_buffer: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        self.tags[tag] += 1
        for name, _ in attrs:
            if name.lower().startswith("on"):
                self.inline_handlers.append(f"{tag}[{name}]")
            if name.lower() == "style":
                self.inline_styles.append(tag)
        if values.get("id"):
            self.ids.append(values["id"] or "")
        for attribute in ("href", "src"):
            if values.get(attribute):
                self.links.append((attribute, values[attribute] or ""))
        if tag == "img":
            self.images.append(values)
        if tag == "link" and values.get("rel") == "canonical":
            self.canonical = True
        if tag == "meta" and values.get("property") == "og:image":
            self.og_image = True
        if tag == "meta" and (values.get("http-equiv") or "").lower() == (
            "content-security-policy"
        ):
            self.csp.append(values.get("content") or "")
        if tag == "meta" and (values.get("name") or "").lower() == "referrer":
            self.referrer.append(values.get("content") or "")
        if tag == "script" and values.get("type") == "application/ld+json":
            self._json_ld_buffer = []
        elif tag == "script" and not values.get("src"):
            self.inline_scripts += 1

        target = values.get("target")
        if target == "_blank":
            rel = set((values.get("rel") or "").lower().split())
            if not {"noopener", "noreferrer"}.issubset(rel):
                self.unsafe_blank_targets.append(values.get("href") or tag)

        resource = None
        if tag == "script":
            resource = values.get("src")
        elif tag == "link":
            rel = set((values.get("rel") or "").lower().split())
            resource_relations = {
                "stylesheet",
                "preload",
                "modulepreload",
                "preconnect",
            }
            if rel.intersection(resource_relations):
                resource = values.get("href")
        elif tag in {"audio", "iframe", "img", "source", "video"}:
            resource = values.get("src")
        if resource:
            parsed = urlsplit(resource)
            if parsed.scheme in {"http", "https"} or resource.startswith("//"):
                self.external_subresources.append(resource)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._json_ld_buffer is not None:
            self.json_ld.append("".join(self._json_ld_buffer))
            self._json_ld_buffer = None

    def handle_data(self, data: str) -> None:
        if self._json_ld_buffer is not None:
            self._json_ld_buffer.append(data)


def public_html_files() -> list[Path]:
    return sorted(path for path in ROOT.rglob("*.html") if ".git" not in path.parts)


def local_target(source: Path, value: str) -> tuple[Path | None, str]:
    parsed = urlsplit(value)
    if parsed.scheme or value.startswith(("//", "mailto:", "tel:", "javascript:")):
        return None, ""
    path_part = unquote(parsed.path)
    if path_part.startswith("/"):
        target = ROOT / path_part.lstrip("/")
    elif path_part:
        target = source.parent / path_part
    else:
        target = source
    target = target.resolve()
    if target.is_dir() or (not target.exists() and not target.suffix):
        target /= "index.html"
    return target, unquote(parsed.fragment)


def check_html(errors: list[str]) -> dict[Path, PageParser]:
    pages: dict[Path, PageParser] = {}
    for path in public_html_files():
        parser = PageParser()
        source = path.read_text(encoding="utf-8")
        parser.feed(source)
        pages[path.resolve()] = parser
        label = path.relative_to(ROOT)

        duplicates = [item for item, count in Counter(parser.ids).items() if count > 1]
        if duplicates:
            errors.append(f"{label}: duplicate IDs: {', '.join(duplicates)}")
        if parser.tags["h1"] != 1:
            errors.append(f"{label}: expected one h1, found {parser.tags['h1']}")
        if parser.tags["main"] != 1:
            errors.append(f"{label}: expected one main element, found {parser.tags['main']}")
        if not parser.canonical:
            errors.append(f"{label}: missing canonical URL")
        if not parser.og_image:
            errors.append(f"{label}: missing og:image")
        expected_policy = policy_for(source)
        if parser.csp != [expected_policy]:
            errors.append(f"{label}: missing, duplicated, or stale CSP")
        if parser.referrer != ["no-referrer"]:
            errors.append(f"{label}: referrer policy must be no-referrer")
        if parser.inline_handlers:
            errors.append(
                f"{label}: inline event handlers: {', '.join(parser.inline_handlers)}"
            )
        if parser.inline_styles:
            errors.append(f"{label}: inline style attributes are not allowed")
        if parser.inline_scripts:
            errors.append(f"{label}: executable inline scripts are not allowed")
        if parser.external_subresources:
            errors.append(
                f"{label}: external browser resources: "
                f"{', '.join(parser.external_subresources)}"
            )
        if parser.unsafe_blank_targets:
            errors.append(
                f"{label}: target=_blank missing noopener/noreferrer: "
                f"{', '.join(parser.unsafe_blank_targets)}"
            )
        if EMAIL_PATTERN.search(source) or re.search(
            r"\b(?:mailto|tel):", source, re.I
        ):
            errors.append(f"{label}: public contact detail detected")

        linked_assets = {value for _, value in parser.links}
        if not any(
            urlsplit(value).path.endswith("css/fonts.css") for value in linked_assets
        ):
            errors.append(f"{label}: missing local Inter stylesheet")
        if label in MATH_PAGES:
            missing_math = sorted(MATH_ASSETS - linked_assets)
            if missing_math:
                errors.append(
                    f"{label}: missing local math assets: {', '.join(missing_math)}"
                )
        for image in parser.images:
            missing = [name for name in ("alt", "width", "height") if not image.get(name)]
            if missing:
                errors.append(f"{label}: image {image.get('src')} missing {', '.join(missing)}")
        for payload in parser.json_ld:
            try:
                json.loads(payload)
            except json.JSONDecodeError as exc:
                errors.append(f"{label}: invalid JSON-LD: {exc}")
        for name, pattern in CONVERSION_RESIDUE.items():
            if pattern.search(source):
                errors.append(f"{label}: contains {name}")
    return pages


def check_links(pages: dict[Path, PageParser], errors: list[str]) -> None:
    for source, parser in pages.items():
        label = source.relative_to(ROOT)
        for _, value in parser.links:
            target, fragment = local_target(source, value)
            if target is None:
                continue
            try:
                target.relative_to(ROOT)
            except ValueError:
                errors.append(f"{label}: local reference escapes site root: {value}")
                continue
            if not target.exists():
                errors.append(f"{label}: broken local reference: {value}")
                continue
            if fragment and target.suffix.lower() == ".html":
                target_parser = pages.get(target.resolve())
                if target_parser is None or fragment not in target_parser.ids:
                    errors.append(f"{label}: missing anchor target: {value}")


def check_post_structure(pages: dict[Path, PageParser], errors: list[str]) -> None:
    for slug, expected in EXPECTED_POST_STRUCTURE.items():
        path = (ROOT / "blog" / slug / "index.html").resolve()
        parser = pages.get(path)
        if parser is None:
            errors.append(f"blog/{slug}: post is missing")
            continue
        actual = {
            "h2": parser.tags["h2"],
            "h3": parser.tags["h3"],
            "table": parser.tags["table"],
            "refs": sum(item.startswith("ref-") for item in parser.ids),
        }
        if actual != expected:
            errors.append(f"blog/{slug}: structure changed: expected {expected}, found {actual}")


def check_disclaimers(errors: list[str]) -> None:
    """Keep personal projects apart from employers, and warn next to the boards."""
    for path in public_html_files():
        label = path.relative_to(ROOT)
        source = path.read_text(encoding="utf-8")
        if source.count('class="site-footer__note"') != 1:
            errors.append(f"{label}: missing the personal-website note in the footer")
        if source.count('privacy/index.html">Privacy</a>') != 1:
            errors.append(f"{label}: missing the privacy link in the footer")
        if label in HARDWARE_PAGES and 'class="disclaimer"' not in source:
            errors.append(f"{label}: missing the hardware disclaimer")
        # On the homepage, employers belong in "About me" and the CV only.
        checked = source
        if label == Path("index.html"):
            checked = source.split('id="about"', 1)[0]
        if EMPLOYER_PATTERN.search(checked):
            errors.append(f"{label}: employer named outside About me and the CV")


def dotted_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def check_python_and_zip(errors: list[str]) -> None:
    for path in sorted((ROOT / "Codes").rglob("*.py")):
        label = path.relative_to(ROOT)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"{label}: Python parse failure: {exc}")
            continue

        for node in ast.walk(tree):
            imported = None
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_name = alias.name.split(".", 1)[0]
                    if root_name in FORBIDDEN_PYTHON_IMPORTS:
                        imported = root_name
            elif isinstance(node, ast.ImportFrom) and node.module:
                root_name = node.module.split(".", 1)[0]
                if root_name in FORBIDDEN_PYTHON_IMPORTS:
                    imported = root_name
            if imported:
                errors.append(f"{label}: forbidden network/process import: {imported}")

            if isinstance(node, ast.Call):
                call_name = dotted_name(node.func)
                if call_name in FORBIDDEN_PYTHON_CALLS:
                    errors.append(f"{label}: forbidden dynamic/process call: {call_name}")
                for keyword in node.keywords:
                    if (
                        keyword.arg == "shell"
                        and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value is True
                    ):
                        errors.append(f"{label}: shell=True is not allowed")

    requirement_files = sorted((ROOT / "Codes").rglob("*requirements*.txt"))
    requirement_pattern = re.compile(
        r"^[A-Za-z0-9_.-]+>=[^,]+,<[^,;\s]+(?:,!=[^,;\s]+)*$"
    )
    for path in requirement_files:
        for line_number, raw_line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            line = raw_line.strip()
            if (
                line
                and not line.startswith("#")
                and not requirement_pattern.fullmatch(line)
            ):
                errors.append(
                    f"{path.relative_to(ROOT)}:{line_number}: dependency must have "
                    "bounded minimum and maximum versions"
                )

    source_root = ROOT / "Codes" / "eis-fit-gui"
    zip_path = ROOT / "Codes" / "eis-fit-gui-source.zip"
    source = {
        path.relative_to(source_root).as_posix(): path.read_bytes()
        for path in source_root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    try:
        with ZipFile(zip_path) as archive:
            zipped = {}
            for info in archive.infolist():
                member = PurePosixPath(info.filename)
                mode = info.external_attr >> 16
                if member.is_absolute() or ".." in member.parts:
                    errors.append(f"{zip_path.relative_to(ROOT)}: unsafe archive path")
                if stat.S_ISLNK(mode):
                    errors.append(f"{zip_path.relative_to(ROOT)}: symlink in archive")
                if not info.is_dir():
                    name = info.filename.removeprefix("eis-fit-gui/")
                    zipped[name] = archive.read(info)
    except (BadZipFile, OSError) as exc:
        errors.append(f"{zip_path.relative_to(ROOT)}: invalid ZIP: {exc}")
        return
    if source != zipped:
        errors.append(
            "Codes/eis-fit-gui-source.zip does not exactly match Codes/eis-fit-gui; "
            "rebuild it as described in README.md"
        )


def repository_files() -> list[Path]:
    """Return tracked and unignored candidate files, excluding local-only files."""
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return [
        ROOT / value.decode("utf-8")
        for value in result.stdout.split(b"\0")
        if value and (ROOT / value.decode("utf-8")).is_file()
    ]


def check_public_files(errors: list[str]) -> None:
    private_name = re.compile(r"(?:cv|resume|lebenslauf).*\.pdf$", re.I)
    for path in repository_files():
        relative = path.relative_to(ROOT)
        if private_name.search(path.name):
            errors.append(f"private CV/resume file present: {relative}")
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            errors.append(f"Python cache present in public tree: {relative}")
        if path.suffix.lower() in FORBIDDEN_PUBLIC_SUFFIXES:
            errors.append(f"private document, source, or dataset present: {relative}")
        if FORBIDDEN_PUBLIC_DIRECTORIES.intersection(relative.parts):
            errors.append(f"local or generated directory present: {relative}")
        if path.name in FORBIDDEN_PUBLIC_NAMES or path.name.startswith(".env."):
            errors.append(f"local or credential file present: {relative}")
        if path.name.startswith(("id_rsa", "id_ed25519")):
            errors.append(f"local or credential file present: {relative}")
        if path.suffix.lower() in {".7z", ".gz", ".rar", ".tar", ".zip"}:
            if relative not in ALLOWED_PUBLIC_ARCHIVES:
                errors.append(f"unapproved archive present: {relative}")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Images can carry paths in their metadata.
            text = path.read_bytes().decode("latin-1")
            if LOCAL_PATH_PATTERN.search(text):
                errors.append(f"local filesystem path in file metadata: {relative}")
            continue
        except OSError:
            continue
        if EMAIL_PATTERN.search(text):
            errors.append(f"email address present: {relative}")
        if LOCAL_PATH_PATTERN.search(text):
            errors.append(f"hard-coded local filesystem path present: {relative}")
        for credential_name, pattern in CREDENTIAL_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"possible {credential_name} present: {relative}")
    for name in ("sitemap.xml", "feed.xml"):
        try:
            ET.parse(ROOT / name)
        except (ET.ParseError, OSError) as exc:
            errors.append(f"{name}: invalid XML: {exc}")


def check_vendor_integrity(errors: list[str]) -> None:
    for relative, expected in VENDOR_HASHES.items():
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"missing vendored asset: {relative}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            errors.append(f"vendored asset checksum changed: {relative}")

    required_licenses = {
        Path("assets/fonts/inter/LICENSE.txt"),
        Path("assets/vendor/katex/LICENSE"),
        Path("assets/THIRD_PARTY.md"),
    }
    for relative in required_licenses:
        if not (ROOT / relative).is_file():
            errors.append(f"missing third-party license record: {relative}")


def check_repository_security_config(errors: list[str]) -> None:
    workflow_path = ROOT / ".github" / "workflows" / "site-checks.yml"
    try:
        workflow = workflow_path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"missing site-check workflow: {exc}")
        return

    action_refs = re.findall(r"^\s*-?\s*uses:\s*[^@\s]+@([^\s#]+)", workflow, re.M)
    for reference in action_refs:
        if not re.fullmatch(r"[0-9a-f]{40}", reference):
            errors.append(f"GitHub Action is not pinned to a full SHA: {reference}")
    if "permissions:\n  contents: read" not in workflow:
        errors.append("GitHub Actions permissions must be contents: read")
    if "persist-credentials: false" not in workflow:
        errors.append("checkout credentials must not persist")
    if not re.search(r"timeout-minutes:\s*[1-9]", workflow):
        errors.append("GitHub Actions job must have a timeout")

    for relative in (Path(".github/dependabot.yml"), Path("SECURITY.md")):
        if not (ROOT / relative).is_file():
            errors.append(f"missing repository security configuration: {relative}")


def main() -> int:
    errors: list[str] = []
    pages = check_html(errors)
    check_links(pages, errors)
    check_post_structure(pages, errors)
    check_disclaimers(errors)
    check_python_and_zip(errors)
    check_public_files(errors)
    check_vendor_integrity(errors)
    check_repository_security_config(errors)
    if errors:
        print("Site checks failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(f"Site checks passed for {len(pages)} HTML pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
