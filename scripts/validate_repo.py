#!/usr/bin/env python3
"""Stdlib-only validator for mazen3499/mazen3499 profile repository."""

from __future__ import annotations

import base64
import binascii
from html.parser import HTMLParser
from pathlib import Path
import re
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
ASSETS_ROOT = (ROOT / "assets").resolve()
README_FILENAME = "README.md"
UTF8 = "utf-8"

FORBIDDEN_LITERAL = (
    "A-Hemeda",
    "a-hemeda",
    "mazenwalid937",
    "wa.me",
    "201115413807",
    "platane/snk",
    "demolab.com",
    "github-profile-trophy",
    "skillicons.dev",
    "canva.com",
    "iconscout.com",
    "icons8.com",
    "rahuldkjain",
)

FORBIDDEN_REGEX = (
    re.compile(r"\breact\b", re.IGNORECASE),
    re.compile(r"\bnextjs\b", re.IGNORECASE),
    re.compile(r"\bnext\.js\b", re.IGNORECASE),
    re.compile(r"\bbootstrap\b", re.IGNORECASE),
    re.compile(r"\bdotnet\b", re.IGNORECASE),
    re.compile(r"\btailwind\b", re.IGNORECASE),
    re.compile(r"\btensorflow\b", re.IGNORECASE),
)

CAMO_BANNED = (
    "<script",
    "<foreignobject",
    "@import",
    "javascript:",
    'href="http',
    'xlink:href="http',
)

REMOVED_SIMPLE_ICON_SLUGS = {
    "linkedin",
    "powerbi",
    "tableau",
    "microsoftsqlserver",
    "microsoftexcel",
}

BALANCED_TAGS = {"table", "tr", "td", "th", "p", "picture", "details", "summary", "a", "div"}
PINNED_USES_RE = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)@([0-9a-f]{40})\b")
ANY_USES_RE = re.compile(r"^\s*-?\s*uses:\s*(\S+)")
SHIELDS_URL_RE = re.compile(r'https://img\.shields\.io/badge/[^"\s]+')
SKIP_DIRS = {".git", "__pycache__"}
SKIP_FILES = {Path("scripts/validate_repo.py")}
SCAN_SUFFIXES = {".md", ".svg", ".py", ".yml", ".yaml", ".txt", ""}


class ReadmeHTMLAuditor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.img_count = 0
        self.asset_refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if t in BALANCED_TAGS:
            self.stack.append(t)
        if t == "img":
            self.img_count += 1
            if not attr_map.get("alt", "").strip():
                self.errors.append(f"<img> missing non-empty alt attribute: src={attr_map.get('src', '')}")
            src = attr_map.get("src", "")
            if src.startswith("assets/"):
                self.asset_refs.append(src)
        if t == "source":
            srcset = attr_map.get("srcset", "")
            if srcset.startswith("assets/"):
                self.asset_refs.append(srcset)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        t = tag.lower()
        if t in BALANCED_TAGS and self.stack and self.stack[-1] == t:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t not in BALANCED_TAGS:
            return
        if not self.stack:
            self.errors.append(f"Orphan closing tag </{t}>")
            return
        if self.stack[-1] == t:
            self.stack.pop()
            return
        self.errors.append(f"Mismatched closing tag </{t}> (expected </{self.stack[-1]}>)")
        if t in self.stack:
            while self.stack and self.stack[-1] != t:
                self.stack.pop()
            if self.stack:
                self.stack.pop()


def _check_camo_safe_svg_text(text: str, label: str, errors: list[str]) -> None:
    try:
        root = ET.fromstring(text)
        if not root.tag.endswith("svg"):
            errors.append(f"{label}: root tag is not <svg>")
    except ET.ParseError as exc:
        errors.append(f"{label}: XML parse error: {exc}")
    lower = text.lower()
    for banned in CAMO_BANNED:
        if banned in lower:
            errors.append(f"{label}: Camo-unsafe token '{banned}'")


def _validate_svg_file(svg_path: Path, errors: list[str]) -> None:
    rel = str(svg_path.relative_to(ROOT))
    text = svg_path.read_text(encoding=UTF8)
    _check_camo_safe_svg_text(text, rel, errors)
    for attr in ("viewBox", "width", "height"):
        if f'{attr}="' not in text:
            errors.append(f"{rel}: missing explicit {attr} attribute")


def check_svgs(errors: list[str]) -> int:
    svgs = sorted(ASSETS_ROOT.rglob("*.svg"))
    if not svgs:
        errors.append("No SVG files found under assets/")
        return 0
    for svg_path in svgs:
        _validate_svg_file(svg_path, errors)
    return len(svgs)


def _scan_file_for_forbidden(path: Path, rel: Path, errors: list[str]) -> None:
    text = path.read_text(encoding=UTF8)
    lower = text.lower()
    for token in FORBIDDEN_LITERAL:
        if token.lower() in lower:
            errors.append(f"{rel}: forbidden legacy token '{token}'")
    for pat in FORBIDDEN_REGEX:
        if pat.search(text):
            errors.append(f"{rel}: forbidden web-dev token matching /{pat.pattern}/")


def check_forbidden_content(errors: list[str]) -> int:
    scanned = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts) or rel in SKIP_FILES:
            continue
        if path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        _scan_file_for_forbidden(path, rel, errors)
        scanned += 1
    return scanned


def _verify_asset_ref(ref: str, errors: list[str]) -> None:
    candidate = Path(ref)
    if candidate.is_absolute() or ".." in candidate.parts:
        errors.append(f"{README_FILENAME}: unsafe asset reference '{ref}'")
        return
    resolved = (ROOT / candidate).resolve()
    if not resolved.is_relative_to(ASSETS_ROOT) or not resolved.exists():
        errors.append(f"{README_FILENAME}: missing or out-of-scope asset '{ref}'")


def _validate_inline_svg_logo(logo_value: str, errors: list[str]) -> None:
    prefix = "data:image/svg+xml;base64,"
    b64_payload = urllib.parse.unquote(logo_value[len(prefix):])
    try:
        svg_text = base64.b64decode(b64_payload, validate=True).decode(UTF8)
    except (binascii.Error, UnicodeDecodeError) as exc:
        errors.append(f"{README_FILENAME}: invalid base64 SVG logo: {exc}")
        return
    _check_camo_safe_svg_text(svg_text, f"{README_FILENAME} inline Shields logo", errors)


def _validate_shields_logos(text: str, errors: list[str]) -> None:
    for url in SHIELDS_URL_RE.findall(text):
        normalized = url.replace("&amp;", "&")
        params = urllib.parse.parse_qs(urllib.parse.urlsplit(normalized).query, keep_blank_values=True)
        for logo in params.get("logo", []):
            if logo in REMOVED_SIMPLE_ICON_SLUGS:
                errors.append(f"{README_FILENAME}: removed Simple Icons slug 'logo={logo}' (use inline data SVG)")
            elif logo.startswith("data:image/svg+xml;base64,"):
                _validate_inline_svg_logo(logo, errors)


def check_readme(errors: list[str]) -> tuple[int, int]:
    readme = ROOT / README_FILENAME
    if not readme.exists():
        errors.append(f"{README_FILENAME} is missing")
        return 0, 0
    text = readme.read_text(encoding=UTF8)
    auditor = ReadmeHTMLAuditor()
    auditor.feed(text)
    auditor.close()
    errors.extend(f"{README_FILENAME}: {e}" for e in auditor.errors)
    if auditor.stack:
        errors.append(f"{README_FILENAME}: unclosed HTML tags: {auditor.stack}")

    unique_refs = sorted(set(auditor.asset_refs))
    for ref in unique_refs:
        _verify_asset_ref(ref, errors)

    _validate_shields_logos(text, errors)

    for m in re.finditer(r"</a>[ \t]*<a\b", text):
        line_no = text.count("\n", 0, m.start()) + 1
        errors.append(f"{README_FILENAME}:{line_no}: adjacent </a><a without &nbsp;&nbsp; spacing")

    for line_no, line in enumerate(text.splitlines(), start=1):
        if line.count("$") >= 2:
            errors.append(
                f"{README_FILENAME}:{line_no}: multiple literal '$' characters (use &#36; to prevent MathJax rendering)"
            )

    return auditor.img_count, len(unique_refs)


def _validate_workflow_file(wf: Path, yaml_mod: object | None, errors: list[str]) -> None:
    text = wf.read_text(encoding=UTF8)
    rel = wf.relative_to(ROOT)
    if "\t" in text:
        errors.append(f"{rel}: contains tab characters (use spaces in YAML)")
    for req in ("name:", "on:", "permissions:", "jobs:"):
        if req not in text:
            errors.append(f"{rel}: missing required top-level key '{req}'")

    for line_no, line in enumerate(text.splitlines(), start=1):
        match = ANY_USES_RE.match(line)
        if match and not PINNED_USES_RE.match(line):
            errors.append(f"{rel}:{line_no}: unpinned action reference '{match.group(1)}' (pin to 40-char SHA)")

    if yaml_mod is not None:
        try:
            parsed = yaml_mod.safe_load(text)  # type: ignore[attr-defined]
            if not isinstance(parsed, dict):
                errors.append(f"{rel}: YAML root is not a mapping")
        except (yaml_mod.YAMLError, OSError) as exc:  # type: ignore[attr-defined]
            errors.append(f"{rel}: YAML parse error: {exc}")


def check_workflows(errors: list[str]) -> int:
    wf_dir = ROOT / ".github" / "workflows"
    workflows = sorted(wf_dir.glob("*.yml"))
    if not workflows:
        errors.append("No workflow files found under .github/workflows/")
        return 0
    try:
        import yaml  # type: ignore
    except ImportError:
        yaml = None

    for wf in workflows:
        _validate_workflow_file(wf, yaml, errors)
    return len(workflows)


def main() -> int:
    errors: list[str] = []
    svg_count = check_svgs(errors)
    scanned_files = check_forbidden_content(errors)
    img_count, asset_ref_count = check_readme(errors)
    wf_count = check_workflows(errors)

    print(
        f"Validated: {svg_count} SVGs | {scanned_files} text files scanned | "
        f"README {img_count} <img> tags & {asset_ref_count} unique local assets | "
        f"{wf_count} workflows"
    )
    if errors:
        print("\nVALIDATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("VALIDATION PASSED: 0 errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
