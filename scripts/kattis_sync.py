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

def outputs(data):
    summary, problems = data["summary"], data["problems"]
    def esc(s): return html.escape(str(s), quote=True)
    def svg(dark):
        bg,fg,muted,accent = ("#0B0D0F","#F5F5F7","#A1A1A6","#30D158") if dark else ("#FFFFFF","#1D1D1F","#6E6E73","#16794B")
        counts=summary["difficulty_counts"]; total=max(1,sum(counts.values())); x=40; bars=[]
        for n,c,color in (("Easy",counts["Easy"],"#5FAE7C" if dark else "#3E8A60"),("Medium",counts["Medium"],"#C2A063" if dark else "#96783F"),("Hard",counts["Hard"],"#C9706A" if dark else "#A8564F")):
            w=700*c/total; bars.append(f'<rect x="{x}" y="151" width="{w}" height="6" fill="{color}"/><text x="{x}" y="184" fill="{muted}" font-size="13">{n} {c}</text>'); x+=w
        stats=[("Java",summary["language_counts"].get("Java",0)),("Python",summary["language_counts"].get("Python",0)),("Backlog",summary["backlog_count"]),("Lines of code",f'{summary["lines_of_code"]:,}')]
        labels=''.join(f'<text x="{40+i*180}" y="120" fill="{muted}" font-size="12">{k}</text><text x="{40+i*180}" y="142" fill="{fg}" font-size="17">{v}</text>' for i,(k,v) in enumerate(stats))
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="780" height="200" viewBox="0 0 780 200"><rect width="780" height="200" fill="{bg}"/><text x="40" y="75" fill="{fg}" font-family="Arial,sans-serif" font-size="48" font-weight="600">{summary["solved_count"]} Solved</text>{labels}{"".join(bars)}</svg>\n'
    def markdown_cell(value): return str(value).replace("|", "\\|")
    def table(rows, solution_prefix="../"):
        return '| Problem | Difficulty | Language | Solution |\n| --- | ---: | --- | --- |\n'+''.join(f'| [{markdown_cell(p.get("title",p["slug"]))}](https://open.kattis.com/problems/{p["slug"]}) | {p.get("difficulty","-")} | {next(iter(p["language_file_counts"]), "-")} | [{markdown_cell(p["files"][0])}]({solution_prefix}{p["files"][0]}) |\n' for p in rows)
    solved=sorted((p for p in problems if p["solved"]),key=lambda p:(-float(p.get("difficulty",-1)),p["slug"]))
    hard=sorted(solved,key=lambda p:-float(p.get("difficulty",-1)))
    easy=sorted(solved,key=lambda p:float(p.get("difficulty",999)))
    langs={l:[p for p in solved if l in p["language_file_counts"]] for l in sorted({l for p in solved for l in p["language_file_counts"]})}
    readme='# Kattis Problems\n\n<picture>\n<source media="(prefers-color-scheme: dark)" srcset="assets/telemetry-calm-dark.svg">\n<img alt="Kattis problem solving telemetry" src="assets/telemetry-calm-light.svg">\n</picture>\n\n[Open Interactive Dashboard](https://kalebcole.github.io/Kattis-Problems/) · [Hardest First](docs/by-difficulty-hard.md) · [Easiest First](docs/by-difficulty-easy.md) · [By Language](docs/by-language.md) · [Backlog](docs/backlog.md)\n\n## Hardest Solved\n\n'+table(hard[:5], "")+'\n## All Solutions\n\n'
    for lang in ("Java","Python"):
        ps=[p for p in solved if lang in p["language_file_counts"]]; readme+=f'<details>\n<summary>{lang} Solutions ({len(ps)})</summary>\n\n'+table(ps, "")+'</details>\n\n'
    result={"data/problems.json":json.dumps(data,indent=2,sort_keys=True)+"\n","README.md":readme,"assets/telemetry-calm-light.svg":svg(False),"assets/telemetry-calm-dark.svg":svg(True),"docs/by-difficulty-hard.md":"# Hardest First\n\n"+table(hard),"docs/by-difficulty-easy.md":"# Easiest First\n\n"+table(easy),"docs/by-language.md":"# By Language\n\n"+''.join(f'## {l}\n\n{table(ps)}\n' for l,ps in langs.items()),"docs/backlog.md":"# Backlog\n\n"+table([p for p in problems if not p["solved"]])}
    result["README.md"] = result["README.md"].rstrip() + "\n"
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    generated=outputs(generate(args.offline)); bad=False
    for name,content in generated.items():
        path=ROOT/name
        if args.check:
            if not path.exists() or path.read_text()!=content: print(f"{name} is out of date",file=sys.stderr); bad=True
        else:
            path.parent.mkdir(parents=True,exist_ok=True); path.write_text(content)
    if args.check: return int(bad)
    print("Generated all outputs")
    return 0

if __name__ == "__main__": raise SystemExit(main())
