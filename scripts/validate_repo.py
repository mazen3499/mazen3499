#!/usr/bin/env python3
"""Stdlib-only validator for mazen3499/mazen3499 profile repository."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent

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

BALANCED_TAGS = {"table", "tr", "td", "th", "p", "picture", "details", "summary", "a", "div"}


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
        if self.stack[-1] != t:
            self.errors.append(f"Mismatched closing tag </{t}> (expected </{self.stack[-1]}>)")
            if t in self.stack:
                while self.stack and self.stack[-1] != t:
                    self.stack.pop()
                if self.stack:
                    self.stack.pop()
            return
        self.stack.pop()


def check_svgs(errors: list[str]) -> int:
    svgs = sorted((ROOT / "assets").rglob("*.svg"))
    if not svgs:
        errors.append("No SVG files found under assets/")
        return 0
    for svg_path in svgs:
        text = svg_path.read_text(encoding="utf-8")
        try:
            root = ET.fromstring(text)
            if not root.tag.endswith("svg"):
                errors.append(f"{svg_path.relative_to(ROOT)}: root tag is not <svg>")
        except ET.ParseError as exc:
            errors.append(f"{svg_path.relative_to(ROOT)}: XML parse error: {exc}")
        lower = text.lower()
        for banned in CAMO_BANNED:
            if banned in lower:
                errors.append(f"{svg_path.relative_to(ROOT)}: Camo-unsafe token '{banned}'")
        for attr in ("viewBox", "width", "height"):
            if f'{attr}="' not in text:
                errors.append(f"{svg_path.relative_to(ROOT)}: missing explicit {attr} attribute")
    return len(svgs)


def check_forbidden_content(errors: list[str]) -> int:
    scanned = 0
    skip_dirs = {".git", "__pycache__"}
    skip_files = {Path("scripts/validate_repo.py")}
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in skip_dirs for part in rel.parts) or rel in skip_files:
            continue
        if path.suffix.lower() not in {".md", ".svg", ".py", ".yml", ".yaml", ".txt", ""}:
            continue
        text = path.read_text(encoding="utf-8")
        scanned += 1
        for token in FORBIDDEN_LITERAL:
            if token.lower() in text.lower():
                errors.append(f"{rel}: forbidden legacy token '{token}'")
        for pat in FORBIDDEN_REGEX:
            if pat.search(text):
                errors.append(f"{rel}: forbidden web-dev token matching /{pat.pattern}/")
    return scanned


def check_readme(errors: list[str]) -> tuple[int, int]:
    readme = ROOT / "README.md"
    if not readme.exists():
        errors.append("README.md is missing")
        return 0, 0
    text = readme.read_text(encoding="utf-8")
    auditor = ReadmeHTMLAuditor()
    auditor.feed(text)
    auditor.close()
    errors.extend(f"README.md: {e}" for e in auditor.errors)
    if auditor.stack:
        errors.append(f"README.md: unclosed HTML tags: {auditor.stack}")

    # Verify every local assets/ reference exists
    for ref in sorted(set(auditor.asset_refs)):
        if not (ROOT / ref).exists():
            errors.append(f"README.md: missing referenced asset '{ref}'")

    # Verify spacing between adjacent inline </a><a or </a> <a badge links
    for m in re.finditer(r"</a>[ \t]*<a\b", text):
        line_no = text.count("\n", 0, m.start()) + 1
        errors.append(f"README.md:{line_no}: adjacent </a><a without &nbsp;&nbsp; spacing")

    # Verify no paired unescaped '$' currency signs on the same line (MathJax hazard)
    for line_no, line in enumerate(text.splitlines(), start=1):
        if line.count("$") >= 2:
            errors.append(f"README.md:{line_no}: multiple literal '$' characters (use &#36; to prevent MathJax rendering)")

    return auditor.img_count, len(set(auditor.asset_refs))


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
        text = wf.read_text(encoding="utf-8")
        rel = wf.relative_to(ROOT)
        if "\t" in text:
            errors.append(f"{rel}: contains tab characters (use spaces in YAML)")
        for req in ("name:", "on:", "permissions:", "jobs:"):
            if req not in text:
                errors.append(f"{rel}: missing required top-level key '{req}'")
        if yaml is not None:
            try:
                parsed = yaml.safe_load(text)
                if not isinstance(parsed, dict):
                    errors.append(f"{rel}: YAML root is not a mapping")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{rel}: YAML parse error: {exc}")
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
