#!/usr/bin/env python3
"""Check the research repo: entries, references, private data, forbidden files, web page.

    python3 -I scripts/check_research.py [--exe path/to/Avengers.exe]

Reads only; exits 1 if anything fails. It checks form, not whether a claim is true.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
COMPENDIUM = "AVENGERS_COMPLETE_RESEARCH.md"
LABELS = {"FACT", "FACT (offline)", "LIVE TRACE", "PLAYER CONFIRMED", "HYPOTHESIS", "OPEN", "RETIRED"}
FIELDS = ["Where", "Finding", "Label", "Evidence", "Build", "Date", "Disproved by"]
QUOTE = "Compendium says"
# Only documents, web files and small helpers belong here: anything else is refused.
ALLOWED = {".md", ".py", ".html", ".css", ".js", ".json", ".csv", ".txt", ".svg", ".yml", ".yaml"}
ALLOWED_NAMES = {".nojekyll", ".gitignore", ".gitattributes", "LICENSE"}
MAX_BYTES = 2_000_000
# The one exception: our own small renders of the swatch sets (CLAUDE.md, Safety).
PREVIEW = re.compile(r"swatches/previews/(S\d{4})\.jpg")
PREVIEW_MAX_BYTES, PREVIEW_MAX_SIDE = 40_000, 256
PRIVATE = [
    ("personal path", re.compile(r"/(?:home|Users)/(?!<|user\b|username\b)[A-Za-z0-9._-]+")),
    ("personal path", re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!<|steamuser\b|user\b|username\b)[A-Za-z0-9._-]+", re.I)),
    ("Steam ID", re.compile(r"(?<!\d)7656119\d{10}(?!\d)")),
    ("email address", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
]


def repo_files(root: Path) -> list[Path]:
    """Tracked and new files, without git-ignored ones."""
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "-co", "--exclude-standard"],
                         check=True, capture_output=True).stdout.decode()
    return sorted({root / n for n in out.split("\0") if n and (root / n).is_file()})


def sections(text: str) -> set[str]:
    return set(re.findall(r"^#{2,3} (\d+(?:\.\d+)?)[. ]", text, re.M))


def check_entries(name: str, text: str, prefix: str, compendium: str, seen: dict[str, str]) -> list[str]:
    bad = []
    text = re.sub(r"^```.*?^```", lambda m: "\n" * m.group().count("\n"), text, flags=re.M | re.S)
    heads = list(re.finditer(r"^###.*$", text, re.M))
    if not heads:
        bad.append(f"{name}: no entries found")
    for i, h in enumerate(heads):
        where = f"{name}:{text.count(chr(10), 0, h.start()) + 1}"
        m = re.fullmatch(rf"### ({prefix}-\d{{3}}): \S.*", h.group())
        if not m:
            bad.append(f"{where}: heading must look like '### {prefix}-001: claim'")
            continue
        eid = m.group(1)
        if eid in seen:
            bad.append(f"{where}: id {eid} already used in {seen[eid]}")
        seen[eid] = where
        body = text[h.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        got: dict[str, list[str]] = {}
        for k, v in re.findall(r"^- ([A-Z][A-Za-z ]+):[ \t]*(.*)$", body, re.M):
            got.setdefault(k, []).append(v.strip())
        for f in FIELDS:
            if not got.get(f, [""])[0]:
                bad.append(f"{where}: {eid} has no '{f}'")
            elif len(got[f]) > 1:
                bad.append(f"{where}: {eid} has '{f}' more than once")
        for k in got.keys() - set(FIELDS) - {QUOTE}:
            bad.append(f"{where}: {eid} has unknown field '{k}'")
        label = got.get("Label", [""])[0]
        if label and label not in LABELS:
            bad.append(f"{where}: {eid} has unknown label '{label}'")
        date = got.get("Date", [""])[0]
        if date and not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
            bad.append(f"{where}: {eid} date must be YYYY-MM-DD")
        if prefix == "C" and not got.get(QUOTE):
            bad.append(f"{where}: {eid} has no '{QUOTE}'")
        for q in got.get(QUOTE, []):
            if not q or q not in compendium:
                bad.append(f"{where}: {eid} quote is no longer in the compendium (fixed upstream?): {q[:70]}")
    return bad


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """Width and height of a JPEG, or None if it is not one."""
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 <= len(data) and data[i] == 0xFF:
        if 0xC0 <= data[i + 1] <= 0xCF and data[i + 1] not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def check_preview(rel: str, path: Path) -> list[str]:
    data = path.read_bytes()
    size = jpeg_size(data)
    if size is None:
        return [f"{rel}: not a JPEG"]
    if max(size) > PREVIEW_MAX_SIDE or len(data) > PREVIEW_MAX_BYTES:
        return [f"{rel}: swatch previews may be at most {PREVIEW_MAX_SIDE} px and {PREVIEW_MAX_BYTES:,} bytes"]
    return []


def check_swatches(text: str, previews: set[str]) -> list[str]:
    """Every set in swatches.json has exactly one preview and the other way round."""
    try:
        names = [s["set"] for s in json.loads(text)]
    except (ValueError, KeyError, TypeError) as e:
        return [f"swatches/swatches.json: cannot be read ({e!r})"]
    bad = [f"swatches/swatches.json: {n} is listed twice" for n in sorted({n for n in names if names.count(n) > 1})]
    bad += [f"swatches/swatches.json: {n} has no preview" for n in sorted(set(names) - previews)]
    return bad + [f"swatches/previews/{n}.jpg: not in swatches.json" for n in sorted(previews - set(names))]


def check_page(root: Path, script: str, page: str) -> list[str]:
    """Rebuild a page in memory and compare it with the file."""
    class Capture:
        text = None

        def write_text(self, s, encoding=None):
            self.text = s

    spec = importlib.util.spec_from_file_location(script, root / "scripts" / f"{script}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.OUT_PATH = cap = Capture()
    mod.print = lambda *a, **k: None
    mod.main()
    if cap.text != (root / page).read_text(encoding="utf-8"):
        return [f"{page}: out of date, run python3 scripts/{script}.py"]
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", type=Path, help="also check that this Avengers.exe is the documented one")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    a = ap.parse_args()
    root = a.root.resolve()
    bad: list[str] = []
    texts: dict[str, str] = {}
    previews: set[str] = set()

    for p in repo_files(root):
        rel = p.relative_to(root).as_posix()
        if m := PREVIEW.fullmatch(rel):
            previews.add(m.group(1))
            bad += check_preview(rel, p)
            continue
        if p.suffix.lower() not in ALLOWED and p.name not in ALLOWED_NAMES:
            bad.append(f"{rel}: file type not allowed in this repo")
            continue
        if p.stat().st_size > MAX_BYTES:
            bad.append(f"{rel}: larger than {MAX_BYTES:,} bytes")
            continue
        try:
            texts[rel] = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            bad.append(f"{rel}: not a text file")
            continue
        for n, line in enumerate(texts[rel].split("\n"), 1):
            for what, rx in PRIVATE:
                if rx.search(line):
                    bad.append(f"{rel}:{n}: contains a {what}")

    for need in (COMPENDIUM, "corrections.md", "CLAUDE.md", "AGENTS.md", "index.html"):
        if need not in texts:
            bad.append(f"{need}: missing")
    comp = texts.get(COMPENDIUM, "")
    known = sections(comp)
    entry_files = [r for r in texts if r.startswith("findings/") and r.endswith(".md")]
    seen: dict[str, str] = {}
    if "corrections.md" in texts:
        bad += check_entries("corrections.md", texts["corrections.md"], "C", comp, seen)
    for r in entry_files:
        bad += check_entries(r, texts[r], "F", comp, seen)
    for r in [COMPENDIUM, "corrections.md", "CLAUDE.md", *entry_files]:
        for n, line in enumerate(texts.get(r, "").split("\n"), 1):
            for ref in re.findall(r"§(\d+(?:\.\d+)?)", line):
                if ref not in known:
                    bad.append(f"{r}:{n}: section §{ref} does not exist")
    if comp and "index.html" in texts:
        bad += check_page(root, "build_site", "index.html")
    if "swatches/swatches.json" in texts:
        bad += check_swatches(texts["swatches/swatches.json"], previews)
        if "swatches/index.html" in texts:
            bad += check_page(root, "build_swatches", "swatches/index.html")
        else:
            bad.append("swatches/index.html: missing")
    elif previews:
        bad.append("swatches/swatches.json: missing")

    if a.exe:
        want = re.search(r"\b[0-9a-f]{64}\b", texts.get("CLAUDE.md", ""))
        with a.exe.open("rb") as f:
            have = hashlib.file_digest(f, "sha256").hexdigest()
        if not want:
            bad.append("CLAUDE.md: no exe SHA-256 found")
        elif want.group() != have:
            bad.append("exe: not the documented build, so no address here can be trusted for it")

    for b in bad:
        print("FAIL", b)
    print(f"{len(bad)} problem(s); {len(texts)} files, {len(previews)} swatch previews, {len(seen)} entries checked" +
          ("" if a.exe else "; exe not checked"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
