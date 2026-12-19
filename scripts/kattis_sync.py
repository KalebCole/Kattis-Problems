#!/usr/bin/env python3
"""Build a deterministic inventory of Kattis solutions and cached problem metadata.

Difficulty tiers use Easy < 2.0, Medium 2.0 to < 3.0, and Hard >= 3.0.
"""
import argparse
import difflib
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "problems.json"
OVERRIDES = {
    "fourthought": "4thought", "assigningworkstations": "workstations",
    "solvingforcarrots": "carrots", "attendence": "attendance2",
    "helpmewiththegame": "helpme", "bobbysbet": "bobby",
    "happyhappyprimeprime": "happyprime", "minimumscalarproduct": "minimumscalar",
    "goldbachsconjecture": "goldbach2",
}
EXTENSIONS = {".java": "Java", ".py": "Python", ".cpp": "C++", ".cc": "C++", ".c": "C", ".js": "JavaScript", ".kt": "Kotlin", ".rs": "Rust", ".go": "Go"}

def slugify(stem):
    key = re.sub(r"[^a-z0-9]", "", stem.lower())
    return OVERRIDES.get(key, re.sub(r"[^a-z0-9]+", "", re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", stem).lower()))

def tier(score):
    return "Easy" if score < 2 else "Medium" if score < 3 else "Hard"

def parse_problem_html(source):
    heading = re.search(r'<h1\b[^>]*class=["\'][^"\']*book-page-heading[^"\']*["\'][^>]*>(.*?)</h1>', source, re.I | re.S)
    difficulty = re.search(r'<span\b[^>]*class=["\'][^"\']*difficulty_number[^"\']*["\'][^>]*>(.*?)</span>', source, re.I | re.S)
    if not heading or not difficulty:
        raise ValueError("Kattis title or difficulty not found")
    title = html.unescape(re.sub(r"<[^>]+>", "", heading.group(1))).strip()
    title = re.sub(r"\s+", " ", title).replace("\u2014", " - ")
    numbers = re.findall(r"[0-9]+(?:\.[0-9]+)?", html.unescape(re.sub(r"<[^>]+>", "", difficulty.group(1))))
    if not numbers:
        raise ValueError("Kattis difficulty score not found")
    return {"title": title, "difficulty": float(numbers[-1])}

def scan(root=ROOT):
    problems = {}
    for folder, solved in (("Solved", True), ("Not_Solved_Backlog", False)):
        for path in sorted((root / folder).rglob("*")):
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS: continue
            slug = slugify(path.stem)
            row = problems.setdefault(slug, {"slug": slug, "solved": False, "files": [], "language_file_counts": {}, "lines_of_code": 0})
            row["solved"] = row["solved"] or solved
            lang = EXTENSIONS[path.suffix.lower()]
            row["language_file_counts"][lang] = row["language_file_counts"].get(lang, 0) + 1
            row["files"].append(f"{folder}/{path.relative_to(root / folder)}")
            row["lines_of_code"] += sum(1 for line in path.read_text(errors="replace").splitlines() if line.strip()) if solved else 0
    return problems

def fetch(slug):
    req = Request(f"https://open.kattis.com/problems/{slug}", headers={"User-Agent": "Kattis-Problems-sync/1.0"})
    with urlopen(req, timeout=15) as response: html = response.read().decode("utf-8", "replace")
    return parse_problem_html(html)

def generate(offline=False):
    old = json.loads(DATA.read_text()) if DATA.exists() else {"problems": []}
    cached = {p["slug"]: p for p in old.get("problems", [])}
    rows = scan()
    def enrich(item):
        prev = cached.get(item["slug"], {})
        meta = {k: prev[k] for k in ("title", "difficulty") if k in prev}
        if not offline and ("title" not in meta or "difficulty" not in meta):
            try: meta.update(fetch(item["slug"]))
            except Exception as e: print(f"Metadata unavailable for {item['slug']}: {e}", file=sys.stderr)
        item.update(meta)
        if "difficulty" in item: item["tier"] = tier(float(item["difficulty"]))
        item["files"].sort()
        return item
    with ThreadPoolExecutor(max_workers=4) as pool: results = list(pool.map(enrich, rows.values()))
    results.sort(key=lambda x: x["slug"])
    solved = [p for p in results if p["solved"]]
    langs = {}
    difficulties = {name: 0 for name in ("Easy", "Medium", "Hard", "Unrated")}
    for p in solved:
        for lang, count in p["language_file_counts"].items(): langs[lang] = langs.get(lang, 0) + count
        difficulties[p.get("tier", "Unrated")] += 1
    summary = {"solved_count": len(solved), "backlog_count": sum(not p["solved"] for p in results), "language_counts": dict(sorted(langs.items())), "lines_of_code": sum(p["lines_of_code"] for p in solved), "difficulty_counts": difficulties}
    return {"difficulty_tiers": {"Easy": "< 2.0", "Medium": "2.0 to < 3.0", "Hard": ">= 3.0"}, "summary": summary, "problems": results}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = json.dumps(generate(args.offline), indent=2, sort_keys=True) + "\n"
    if args.check:
        actual = DATA.read_text() if DATA.exists() else ""
        if actual != content:
            sys.stderr.writelines(difflib.unified_diff(actual.splitlines(True), content.splitlines(True), fromfile=str(DATA), tofile="generated"))
            return 1
        print("data/problems.json is up to date")
        return 0
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(content)
    print(f"Wrote {len(json.loads(content)['problems'])} problems")
    return 0

if __name__ == "__main__": raise SystemExit(main())
