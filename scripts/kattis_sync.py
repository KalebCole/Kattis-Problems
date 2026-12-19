#!/usr/bin/env python3
"""Generate the README-only Kattis showcase and cached metadata."""

import argparse
import base64
import difflib
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
DATA = ROOT / "data" / "problems.json"
SLUG_OVERRIDES_FILE = ROOT / "kattis-slugs.json"
HERO_LIGHT = ROOT / "assets" / "kattis-hero-light.svg"
HERO_DARK = ROOT / "assets" / "kattis-hero-dark.svg"
RANKINGS_LIGHT = ROOT / "assets" / "kattis-rankings-light.svg"
RANKINGS_DARK = ROOT / "assets" / "kattis-rankings-dark.svg"
LOGO_PATH = ROOT / "assets" / "kattis-logo-128.png"

KATTIS_PROFILE_URL = "https://open.kattis.com/users/kaleb-cole"
KATTIS_WV_URL = "https://open.kattis.com/countries/USA/WV"
KATTIS_AFFILIATION_URL = "https://open.kattis.com/affiliations/wvutech.edu"
KATTIS_USA_URL = "https://open.kattis.com/countries/USA"

README_START = "<!-- KATTIS:START -->"
README_END = "<!-- KATTIS:END -->"

DEFAULT_SLUG_OVERRIDES = {
    "homework": "heimavinna",
    "monopoly": "monopol",
    "fourthought": "4thought",
    "assigningworkstations": "workstations",
    "happyhappyprimeprime": "happyprime",
    "bobbysbet": "bobby",
    "solvingforcarrots": "carrots",
    "attendence": "attendance2",
    "helpmewiththegame": "helpme",
    "minimumscalarproduct": "minimumscalar",
    "goldbachsconjecture": "goldbach2",
    "biasedstandings": "biased",
    "hissingmicrphone": "hissingmicrophone",
    "coldputerscience": "cold",
    "quadrantselection": "quadrant",
    "rating": "ratingproblems",
    "socks": "color",
    "woes": "wertyu",
}

EXTENSIONS = {
    ".java": "Java",
    ".py": "Python",
    ".cpp": "C++",
    ".cc": "C++",
    ".c": "C",
    ".js": "JavaScript",
    ".kt": "Kotlin",
    ".rs": "Rust",
    ".go": "Go",
}


def sanitize_text(value):
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text.replace("\u2014", "-").replace("\u2013", "-")


def format_number(value):
    if value is None:
        return "n/a"
    return f"{int(value):,}"


def format_decimal(value):
    if value is None:
        return "n/a"
    text = f"{float(value):.1f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def format_date_pacific():
    if ZoneInfo is not None:
        now = datetime.now(ZoneInfo("America/Los_Angeles"))
    else:  # pragma: no cover
        now = datetime.now()
    return f"{now:%b} {now.day}, {now:%Y}"


def load_slug_overrides(path=SLUG_OVERRIDES_FILE):
    if path.exists():
        loaded = json.loads(path.read_text())
        merged = dict(DEFAULT_SLUG_OVERRIDES)
        merged.update({str(k): str(v) for k, v in loaded.items()})
        return merged
    return dict(DEFAULT_SLUG_OVERRIDES)


def slugify(stem, overrides=None):
    overrides = overrides or DEFAULT_SLUG_OVERRIDES
    key = re.sub(r"[^a-z0-9]", "", stem.lower())
    return overrides.get(
        key,
        re.sub(
            r"[^a-z0-9]+",
            "",
            re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", stem).lower(),
        ),
    )


def tier_for_difficulty(score):
    if score < 2.8:
        return "Easy"
    if score < 5.5:
        return "Medium"
    return "Hard"


def parse_info_label_value(source, label):
    pattern = (
        rf'<span[^>]*class=["\'][^"\']*info_label[^"\']*["\'][^>]*>\s*{re.escape(label)}\s*</span>'
        r'\s*<span[^>]*class=["\'][^"\']*important_text[^"\']*["\'][^>]*>(.*?)</span>'
    )
    match = re.search(pattern, source, re.I | re.S)
    if not match:
        return None
    clean = re.sub(r"<[^>]+>", "", html.unescape(match.group(1)))
    return sanitize_text(clean)


def parse_problem_html(source):
    heading = re.search(
        r'<h1\b[^>]*class=["\'][^"\']*book-page-heading[^"\']*["\'][^>]*>(.*?)</h1>',
        source,
        re.I | re.S,
    )
    difficulty = re.search(
        r'<span\b[^>]*class=["\'][^"\']*difficulty_number[^"\']*["\'][^>]*>(.*?)</span>',
        source,
        re.I | re.S,
    )
    if not heading or not difficulty:
        raise ValueError("Kattis title or difficulty not found")

    title = sanitize_text(html.unescape(re.sub(r"<[^>]+>", "", heading.group(1))))
    raw_difficulty = sanitize_text(
        html.unescape(re.sub(r"<[^>]+>", "", difficulty.group(1)))
    )
    numbers = re.findall(r"[0-9]+(?:\.[0-9]+)?", raw_difficulty)
    if not numbers:
        raise ValueError("Kattis difficulty score not found")

    if len(numbers) >= 2 and "-" in raw_difficulty:
        difficulty_display = f"{numbers[0]} - {numbers[-1]}"
    else:
        difficulty_display = numbers[-1]

    return {
        "title": title,
        "difficulty": float(numbers[-1]),
        "difficulty_display": difficulty_display,
    }


def parse_profile_html(source):
    rank = parse_info_label_value(source, "Rank")
    score = parse_info_label_value(source, "Score")
    if rank is None or score is None:
        raise ValueError("Profile rank or score not found")
    return {
        "global_rank": int(rank.replace(",", "")),
        "score": float(score.replace(",", "")),
    }


def parse_users_total(source):
    value = parse_info_label_value(source, "Users")
    if value is None:
        raise ValueError("Users total not found")
    return int(value.replace(",", ""))


def parse_user_rank_from_table(source, user_slug="kaleb-cole"):
    for row in re.finditer(r"<tr\b[^>]*>(.*?)</tr>", source, re.I | re.S):
        row_html = row.group(1)
        if f'/users/{user_slug}' not in row_html:
            continue
        rank_match = re.search(r"<td\b[^>]*>\s*([0-9,]+)\s*</td>", row_html, re.I | re.S)
        if rank_match:
            return int(rank_match.group(1).replace(",", ""))
    raise ValueError(f"Rank row for {user_slug} not found")


def fetch_html(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (Kattis README Sync)"})
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def fetch_problem_metadata(slug):
    source = fetch_html(f"https://open.kattis.com/problems/{slug}")
    return parse_problem_html(source)


def fetch_live_profile():
    profile_source = fetch_html(KATTIS_PROFILE_URL)
    wv_source = fetch_html(KATTIS_WV_URL)
    affiliation_source = fetch_html(KATTIS_AFFILIATION_URL)
    usa_source = fetch_html(KATTIS_USA_URL)

    parsed_profile = parse_profile_html(profile_source)
    return {
        "global_rank": parsed_profile["global_rank"],
        "score": parsed_profile["score"],
        "west_virginia_rank": parse_user_rank_from_table(wv_source),
        "west_virginia_total": parse_users_total(wv_source),
        "wvu_tech_rank": parse_user_rank_from_table(affiliation_source),
        "wvu_tech_total": parse_users_total(affiliation_source),
        "usa_ranked_users": parse_users_total(usa_source),
        "last_updated": format_date_pacific(),
    }


def scan(root=ROOT, overrides=None):
    overrides = overrides or DEFAULT_SLUG_OVERRIDES
    problems = {}
    for folder, solved in (("Solved", True), ("Not_Solved_Backlog", False)):
        for path in sorted((root / folder).rglob("*")):
            if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
                continue

            slug = slugify(path.stem, overrides)
            language = EXTENSIONS[path.suffix.lower()]
            relative = f"{folder}/{path.relative_to(root / folder)}"
            loc = len(path.read_text(errors="replace").splitlines()) if solved else 0

            row = problems.setdefault(
                slug,
                {
                    "slug": slug,
                    "solved": False,
                    "files": [],
                    "file_entries": [],
                    "language_file_counts": {},
                    "lines_of_code": 0,
                },
            )
            row["solved"] = row["solved"] or solved
            row["files"].append(relative)
            row["file_entries"].append(
                {
                    "path": relative,
                    "language": language,
                    "loc": loc,
                    "solved": solved,
                }
            )
            row["language_file_counts"][language] = row["language_file_counts"].get(language, 0) + 1
            if solved:
                row["lines_of_code"] += loc

    for row in problems.values():
        row["files"].sort()
        row["file_entries"].sort(key=lambda entry: entry["path"])

    return problems


def load_cached_data(path=DATA):
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def enrich_problem(item, cached_problem, offline):
    metadata = {}
    for key in ("title", "difficulty", "difficulty_display", "tier"):
        if key in cached_problem:
            metadata[key] = cached_problem[key]

    needs_fetch = "title" not in metadata or "difficulty" not in metadata
    if not offline and needs_fetch:
        try:
            metadata.update(fetch_problem_metadata(item["slug"]))
        except HTTPError as error:
            if error.code == 404:
                print(f"Problem slug not found: {item['slug']}", file=sys.stderr)
            else:
                print(f"Metadata unavailable for {item['slug']}: {error}", file=sys.stderr)
        except Exception as error:  # pragma: no cover
            print(f"Metadata unavailable for {item['slug']}: {error}", file=sys.stderr)

    item.update(metadata)
    if "title" in item:
        item["title"] = sanitize_text(item["title"])
    if "difficulty" in item:
        item["difficulty"] = float(item["difficulty"])
        item["tier"] = tier_for_difficulty(item["difficulty"])
    return item


def compute_summary(problems):
    solved_problems = [problem for problem in problems if problem["solved"]]
    solved_file_entries = [
        entry
        for problem in solved_problems
        for entry in problem["file_entries"]
        if entry["solved"]
    ]

    language_counts = {}
    for entry in solved_file_entries:
        language_counts[entry["language"]] = language_counts.get(entry["language"], 0) + 1

    total_solved_files = len(solved_file_entries)
    language_percentages = {}
    for language, count in sorted(language_counts.items()):
        language_percentages[language] = round((count / total_solved_files) * 100, 1) if total_solved_files else 0.0

    difficulty_counts = {"Easy": 0, "Medium": 0, "Hard": 0, "Unrated": 0}
    for problem in solved_problems:
        if "difficulty" in problem:
            difficulty_counts[problem["tier"]] += 1
        else:
            difficulty_counts["Unrated"] += 1

    dual_language_count = 0
    for problem in solved_problems:
        languages = {entry["language"] for entry in problem["file_entries"] if entry["solved"]}
        if len(languages) > 1:
            dual_language_count += 1

    return {
        "solved_count": len(solved_problems),
        "total_solved_files": total_solved_files,
        "backlog_count": sum(1 for problem in problems if not problem["solved"]),
        "lines_of_code": sum(entry["loc"] for entry in solved_file_entries),
        "language_counts": dict(sorted(language_counts.items())),
        "language_percentages": language_percentages,
        "dual_language_count": dual_language_count,
        "verified_solved_count": sum(1 for problem in solved_problems if "difficulty" in problem),
        "difficulty_counts": difficulty_counts,
    }


def generate(offline=False):
    cached_data = load_cached_data()
    cached_problems = {
        problem["slug"]: problem
        for problem in cached_data.get("problems", [])
        if "slug" in problem
    }

    profile = cached_data.get("profile", {})
    last_updated = cached_data.get("last_updated", "Unknown")
    if not offline:
        try:
            profile = fetch_live_profile()
            last_updated = profile["last_updated"]
        except Exception as error:  # pragma: no cover
            print(f"Profile sync unavailable: {error}", file=sys.stderr)

    overrides = load_slug_overrides()
    scanned = scan(ROOT, overrides)
    problems = []
    for row in scanned.values():
        enriched = enrich_problem(row, cached_problems.get(row["slug"], {}), offline)
        problems.append(enriched)

    problems.sort(key=lambda problem: problem["slug"])
    summary = compute_summary(problems)

    return {
        "difficulty_tiers": {
            "Easy": "< 2.8",
            "Medium": "2.8 to 5.4",
            "Hard": "5.5+",
        },
        "last_updated": last_updated,
        "profile": profile,
        "summary": summary,
        "problems": problems,
    }


def escape_xml(value):
    return html.escape(str(value), quote=True)


def load_logo_data_uri(path=LOGO_PATH):
    payload = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{payload}"


def create_hero_svg(data, dark):
    profile = data.get("profile", {})
    summary = data["summary"]
    date_text = sanitize_text(data.get("last_updated", "Unknown"))
    logo_data_uri = load_logo_data_uri()

    colors = {
        "accent": "#E3AD00" if dark else "#FFBE00",
        "surface": "#161B22" if dark else "#FFFFFF",
        "stroke": "#30363D" if dark else "#D0D7DE",
        "primary": "#F0F6FC" if dark else "#1F2328",
        "secondary": "#8B949E" if dark else "#59636E",
        "muted": "#6E7681" if dark else "#6E7781",
        "divider": "#21262D" if dark else "#EAEEF2",
        "badge_surface": "#21262D" if dark else "#FFF8E1",
        "badge_stroke": "#3B3520" if dark else "#F3DC8B",
        "green": "#3FB950" if dark else "#39A137",
        "java": "#87ABEE" if dark else "#355591",
        "python": "#87ABEE" if dark else "#355591",
    }

    java_count = summary["language_counts"].get("Java", 0)
    python_count = summary["language_counts"].get("Python", 0)
    java_percent = summary["language_percentages"].get("Java", 0.0)
    python_percent = summary["language_percentages"].get("Python", 0.0)
    language_total = java_count + python_count

    bar_x = 32
    bar_y = 178
    bar_w = 776
    bar_h = 6
    java_w = (bar_w * java_count / language_total) if language_total else 0
    python_w = (bar_w * python_count / language_total) if language_total else 0

    global_rank = f"#{format_number(profile.get('global_rank'))}"
    wv_rank = f"#{format_number(profile.get('west_virginia_rank'))} of {format_number(profile.get('west_virginia_total'))}"
    wvu_rank = f"#{format_number(profile.get('wvu_tech_rank'))} of {format_number(profile.get('wvu_tech_total'))}"
    solved_metric = f"{summary['solved_count']} solved / {summary['total_solved_files']} files in repo"
    score_metric = format_decimal(profile.get("score"))
    footer_metric = f"{summary['lines_of_code']:,} LOC  &#x00B7;  {summary['dual_language_count']} Dual-Language Solutions"

    pill_text = f"Auto-updated {date_text}"
    pill_width = 210
    pill_x = 840 - 32 - pill_width

    return f"""<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"840\" height=\"224\" viewBox=\"0 0 840 224\">\n  <defs>\n    <clipPath id=\"card\">\n      <rect x=\"0\" y=\"0\" width=\"840\" height=\"224\" rx=\"14\" />\n    </clipPath>\n  </defs>\n  <g clip-path=\"url(#card)\">\n    <rect x=\"0\" y=\"0\" width=\"840\" height=\"224\" fill=\"{colors['surface']}\" stroke=\"{colors['stroke']}\" />\n    <rect x=\"0\" y=\"0\" width=\"840\" height=\"3.5\" fill=\"{colors['accent']}\" />\n  </g>\n\n  <rect x=\"32\" y=\"20\" width=\"46\" height=\"46\" rx=\"10\" fill=\"{colors['badge_surface']}\" stroke=\"{colors['badge_stroke']}\" />\n  <image href=\"{logo_data_uri}\" x=\"39\" y=\"27\" width=\"32\" height=\"32\" />\n\n  <text x=\"90\" y=\"42\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"22\" font-weight=\"700\">Kattis Problems</text>\n  <text x=\"90\" y=\"62\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"13\">Kaleb Cole  &#x00B7;  open.kattis.com/users/kaleb-cole</text>\n\n  <rect x=\"{pill_x}\" y=\"26\" width=\"{pill_width}\" height=\"28\" rx=\"14\" fill=\"none\" stroke=\"{colors['divider']}\" />\n  <circle cx=\"{pill_x + 16}\" cy=\"40\" r=\"4.5\" fill=\"{colors['green']}\" />\n  <text x=\"{pill_x + 28}\" y=\"44\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">{escape_xml(pill_text)}</text>\n\n  <text x=\"32\" y=\"122\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"40\" font-weight=\"700\">{escape_xml(score_metric)}</text>\n  <text x=\"32\" y=\"142\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">Kattis Score</text>\n  <line x1=\"238\" y1=\"88\" x2=\"238\" y2=\"158\" stroke=\"{colors['divider']}\" />\n\n  <text x=\"266\" y=\"98\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">Global Rank</text>\n  <text x=\"266\" y=\"122\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"20\" font-weight=\"600\">{escape_xml(global_rank)}</text>\n\n  <text x=\"402\" y=\"98\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">West Virginia</text>\n  <text x=\"402\" y=\"122\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"16\" font-weight=\"600\">{escape_xml(wv_rank)}</text>\n\n  <text x=\"548\" y=\"98\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">WVU Tech</text>\n  <text x=\"548\" y=\"122\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"16\" font-weight=\"600\">{escape_xml(wvu_rank)}</text>\n\n  <text x=\"680\" y=\"98\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">Solved Count</text>\n  <text x=\"680\" y=\"122\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"15\" font-weight=\"600\">{escape_xml(solved_metric)}</text>\n\n  <rect x=\"{bar_x}\" y=\"{bar_y}\" width=\"{bar_w}\" height=\"{bar_h}\" rx=\"3\" fill=\"{colors['divider']}\" />\n  <rect x=\"{bar_x}\" y=\"{bar_y}\" width=\"{java_w:.3f}\" height=\"{bar_h}\" rx=\"3\" fill=\"#E47F43\" />\n  <rect x=\"{bar_x + java_w:.3f}\" y=\"{bar_y}\" width=\"{python_w:.3f}\" height=\"{bar_h}\" rx=\"3\" fill=\"{colors['python']}\" />\n\n  <circle cx=\"32\" cy=\"198\" r=\"4\" fill=\"#E47F43\" />\n  <text x=\"42\" y=\"202\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">Java {java_count} ({java_percent:.1f}%)</text>\n\n  <circle cx=\"198\" cy=\"198\" r=\"4\" fill=\"{colors['python']}\" />\n  <text x=\"208\" y=\"202\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">Python {python_count} ({python_percent:.1f}%)</text>\n\n  <text x=\"808\" y=\"202\" text-anchor=\"end\" fill=\"{colors['muted']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">{footer_metric}</text>\n</svg>\n"""


def create_rankings_svg(data, dark):
    profile = data.get("profile", {})
    summary = data["summary"]
    difficulty_counts = summary["difficulty_counts"]
    verified = summary["verified_solved_count"]

    colors = {
        "accent": "#E3AD00" if dark else "#FFBE00",
        "surface": "#161B22" if dark else "#FFFFFF",
        "stroke": "#30363D" if dark else "#D0D7DE",
        "primary": "#F0F6FC" if dark else "#1F2328",
        "secondary": "#8B949E" if dark else "#59636E",
        "muted": "#6E7681" if dark else "#6E7781",
        "divider": "#21262D" if dark else "#EAEEF2",
        "easy": "#3FB950" if dark else "#39A137",
        "medium": "#E3AD00" if dark else "#FFBE00",
        "hard": "#FF5E42" if dark else "#FF411A",
        "wv": "#E3AD00" if dark else "#FFBE00",
        "wvu": "#9DA7B3" if dark else "#8C959F",
        "global": "#87ABEE" if dark else "#355591",
    }

    solved_with_difficulty = [
        problem
        for problem in data["problems"]
        if problem["solved"] and "difficulty" in problem
    ]
    solved_with_difficulty.sort(key=lambda problem: (-problem["difficulty"], problem.get("title", problem["slug"])))
    if solved_with_difficulty:
        peak_problem = solved_with_difficulty[0]
        peak = peak_problem.get("difficulty_display", format_decimal(peak_problem["difficulty"]))
        top_titles = ", ".join(
            sanitize_text(problem.get("title", problem["slug"]))
            for problem in solved_with_difficulty[:2]
        )
        footer = f"Peak verified difficulty: {peak} ({top_titles})"
    else:
        footer = "Peak verified difficulty: n/a"

    left_rows = [
        (
            "West Virginia",
            "open.kattis.com/countries/USA/WV",
            f"#{format_number(profile.get('west_virginia_rank'))} / {format_number(profile.get('west_virginia_total'))}",
            colors["wv"],
        ),
        (
            "WVU Tech",
            "affiliations/wvutech.edu",
            f"#{format_number(profile.get('wvu_tech_rank'))} / {format_number(profile.get('wvu_tech_total'))}",
            colors["wvu"],
        ),
        (
            "Global Leaderboard",
            f"United States: {format_number(profile.get('usa_ranked_users'))} ranked users",
            f"#{format_number(profile.get('global_rank'))}",
            colors["global"],
        ),
    ]

    difficulty_rows = [
        ("Easy", "< 2.8", difficulty_counts["Easy"], colors["easy"]),
        ("Medium", "2.8 to 5.4", difficulty_counts["Medium"], colors["medium"]),
        ("Hard", "5.5+", difficulty_counts["Hard"], colors["hard"]),
    ]

    right_x = 452
    bar_x = right_x + 115
    bar_w = 210
    bar_h = 10
    y_positions = [86, 118, 150]

    rows_svg = []
    for index, (name, subtitle, value, dot) in enumerate(left_rows):
        y = 72 + index * 42
        rows_svg.append(
            f'<circle cx="40" cy="{y - 4}" r="5" fill="{dot}" />'
            f'<text x="52" y="{y - 1}" fill="{colors["primary"]}" font-family="Arial, sans-serif" font-size="14" font-weight="600">{escape_xml(name)}</text>'
            f'<text x="52" y="{y + 15}" fill="{colors["secondary"]}" font-family="Arial, sans-serif" font-size="12">{escape_xml(subtitle)}</text>'
            f'<text x="392" y="{y + 4}" text-anchor="end" fill="{colors["primary"]}" font-family="Arial, sans-serif" font-size="15" font-weight="600">{escape_xml(value)}</text>'
        )

    bars_svg = []
    for row, y in zip(difficulty_rows, y_positions):
        label, range_text, count, color = row
        fill_width = bar_w * (count / verified) if verified else 0
        percentage = (count / verified * 100) if verified else 0.0
        bars_svg.append(
            f'<text x="{right_x}" y="{y + 2}" fill="{colors["secondary"]}" font-family="Arial, sans-serif" font-size="12">{escape_xml(label)} ({escape_xml(range_text)})</text>'
            f'<rect x="{bar_x}" y="{y - 8}" width="{bar_w}" height="{bar_h}" rx="5" fill="{colors["divider"]}" />'
            f'<rect x="{bar_x}" y="{y - 8}" width="{fill_width:.3f}" height="{bar_h}" rx="5" fill="{color}" />'
            f'<text x="{bar_x + bar_w + 112}" y="{y + 2}" text-anchor="end" fill="{colors["primary"]}" font-family="Arial, sans-serif" font-size="12" font-weight="600">{count} ({percentage:.1f}%)</text>'
        )

    return f"""<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"840\" height=\"202\" viewBox=\"0 0 840 202\">\n  <rect x=\"0\" y=\"0\" width=\"840\" height=\"202\" rx=\"14\" fill=\"{colors['surface']}\" stroke=\"{colors['stroke']}\" />\n  <line x1=\"420\" y1=\"16\" x2=\"420\" y2=\"186\" stroke=\"{colors['divider']}\" />\n\n  <text x=\"32\" y=\"36\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"13\" font-weight=\"700\">LIVE KATTIS STANDINGS</text>\n  {''.join(rows_svg)}\n\n  <text x=\"{right_x}\" y=\"36\" fill=\"{colors['primary']}\" font-family=\"Arial, sans-serif\" font-size=\"13\" font-weight=\"700\">DIFFICULTY PROFILE</text>\n  <text x=\"{right_x + 168}\" y=\"36\" fill=\"{colors['secondary']}\" font-family=\"Arial, sans-serif\" font-size=\"12\">{summary['verified_solved_count']} verified of {summary['solved_count']}</text>\n  {''.join(bars_svg)}\n\n  <line x1=\"{right_x}\" y1=\"170\" x2=\"808\" y2=\"170\" stroke=\"{colors['divider']}\" />\n  <text x=\"{right_x}\" y=\"188\" fill=\"{colors['muted']}\" font-family=\"Arial, sans-serif\" font-size=\"11\">{escape_xml(footer)}</text>\n</svg>\n"""


def markdown_cell(value):
    return str(value).replace("|", "\\|")


def format_problem_difficulty(problem):
    if "difficulty_display" in problem:
        return problem["difficulty_display"]
    if "difficulty" in problem:
        return format_decimal(problem["difficulty"])
    return "Queued"


def language_label(problem):
    languages = sorted({entry["language"] for entry in problem["file_entries"] if entry["solved"]})
    return ", ".join(languages) if languages else "n/a"


def solution_link(problem):
    solved_paths = sorted(
        entry["path"] for entry in problem["file_entries"] if entry["solved"]
    )
    if not solved_paths:
        return "n/a"
    path = solved_paths[0]
    return f"[{markdown_cell(path)}]({path})"


def build_problem_table(rows, include_tier=True):
    header = "| Problem | Difficulty | Tier | Language | Solution |\n| --- | ---: | --- | --- | --- |\n" if include_tier else "| Problem | Difficulty | Language | Solution |\n| --- | ---: | --- | --- |\n"
    lines = [header]
    for problem in rows:
        title = markdown_cell(problem.get("title", problem["slug"]))
        problem_link = f"[{title}](https://open.kattis.com/problems/{problem['slug']})"
        difficulty = markdown_cell(format_problem_difficulty(problem))
        language = markdown_cell(language_label(problem))
        link = solution_link(problem)
        if include_tier:
            lines.append(
                f"| {problem_link} | {difficulty} | {problem.get('tier', 'Queued')} | {language} | {link} |\n"
            )
        else:
            lines.append(f"| {problem_link} | {difficulty} | {language} | {link} |\n")
    return "".join(lines)


def build_language_file_table(rows):
    header = "| Problem | Difficulty | File | LOC |\n| --- | ---: | --- | ---: |\n"
    lines = [header]
    for problem, entry in rows:
        title = markdown_cell(problem.get("title", problem["slug"]))
        problem_link = f"[{title}](https://open.kattis.com/problems/{problem['slug']})"
        difficulty = markdown_cell(format_problem_difficulty(problem))
        file_link = f"[{markdown_cell(entry['path'])}]({entry['path']})"
        lines.append(f"| {problem_link} | {difficulty} | {file_link} | {entry['loc']} |\n")
    return "".join(lines)


def render_readme_block(data):
    summary = data["summary"]
    problems = data["problems"]

    solved = [problem for problem in problems if problem["solved"]]
    solved_verified = [problem for problem in solved if "difficulty" in problem]
    solved_verified.sort(
        key=lambda problem: (-problem["difficulty"], problem.get("title", problem["slug"]))
    )

    hard_verified = [problem for problem in solved_verified if problem["tier"] == "Hard"]
    medium_verified = [problem for problem in solved_verified if problem["tier"] == "Medium"]

    java_files = []
    python_files = []
    for problem in solved:
        for entry in sorted(problem["file_entries"], key=lambda value: value["path"]):
            if not entry["solved"]:
                continue
            payload = (problem, entry)
            if entry["language"] == "Java":
                java_files.append(payload)
            elif entry["language"] == "Python":
                python_files.append(payload)

    def file_sort_key(payload):
        problem, entry = payload
        difficulty = problem.get("difficulty", -1)
        title = problem.get("title", problem["slug"])
        return (-difficulty, title, entry["path"])

    java_files.sort(key=file_sort_key)
    python_files.sort(key=file_sort_key)

    lines = []
    lines.append("<p align=\"center\">")
    lines.append('<a href="https://open.kattis.com/users/kaleb-cole">')
    lines.append("<picture>")
    lines.append('<source media="(prefers-color-scheme: dark)" srcset="assets/kattis-hero-dark.svg">')
    lines.append('<img src="assets/kattis-hero-light.svg" width="840" alt="Kattis hero summary">')
    lines.append("</picture>")
    lines.append("</a>")
    lines.append("</p>")
    lines.append("")
    lines.append("<p align=\"center\">")
    lines.append('<a href="https://open.kattis.com/users/kaleb-cole">')
    lines.append("<picture>")
    lines.append('<source media="(prefers-color-scheme: dark)" srcset="assets/kattis-rankings-dark.svg">')
    lines.append('<img src="assets/kattis-rankings-light.svg" width="840" alt="Kattis standings and difficulty profile">')
    lines.append("</picture>")
    lines.append("</a>")
    lines.append("</p>")
    lines.append("")
    lines.append("## Hardest Solved")
    lines.append("")
    lines.append(build_problem_table(solved_verified[:10], include_tier=True).rstrip())
    lines.append("")
    lines.append("## Full Archive")
    lines.append("")
    lines.append(
        f"{summary['solved_count']} unique solved problems, {summary['total_solved_files']} solved files, {summary['lines_of_code']:,} LOC."
    )
    lines.append("")

    if hard_verified:
        lines.append("<details>")
        lines.append("<summary>Hard Tier Highlights</summary>")
        lines.append("")
        lines.append(build_problem_table(hard_verified, include_tier=True).rstrip())
        lines.append("</details>")
        lines.append("")

    lines.append("<details>")
    lines.append(f"<summary>Medium Tier Highlights ({len(medium_verified)} verified)</summary>")
    lines.append("")
    lines.append(build_problem_table(medium_verified, include_tier=False).rstrip())
    lines.append("</details>")
    lines.append("")

    lines.append("<details>")
    lines.append(f"<summary>All Java Solutions ({len(java_files)} files)</summary>")
    lines.append("")
    lines.append(build_language_file_table(java_files).rstrip())
    lines.append("</details>")
    lines.append("")

    lines.append("<details>")
    lines.append(f"<summary>All Python Solutions ({len(python_files)} files)</summary>")
    lines.append("")
    lines.append(build_language_file_table(python_files).rstrip())
    lines.append("</details>")
    lines.append("")

    lines.append("---")
    lines.append(
        f"<sub>Live standings synced from <a href=\"https://open.kattis.com/users/kaleb-cole\">open.kattis.com/users/kaleb-cole</a>. Repo inventory generated automatically from <code>Solved/</code> via GitHub Actions. Last verified: {escape_xml(data.get('last_updated', 'Unknown'))} (PST).</sub>"
    )

    return "\n".join(lines).strip() + "\n"


def apply_readme_block(block):
    replacement = f"{README_START}\n{block}{README_END}"
    return f"# Kattis Problems\n\n{replacement}\n"


def outputs(data):
    block = render_readme_block(data)
    readme_content = apply_readme_block(block)

    return {
        "data/problems.json": json.dumps(data, indent=2, sort_keys=True) + "\n",
        "assets/kattis-hero-light.svg": create_hero_svg(data, dark=False),
        "assets/kattis-hero-dark.svg": create_hero_svg(data, dark=True),
        "assets/kattis-rankings-light.svg": create_rankings_svg(data, dark=False),
        "assets/kattis-rankings-dark.svg": create_rankings_svg(data, dark=True),
        "README.md": readme_content,
    }


def ensure_no_em_dash(contents):
    for name, value in contents.items():
        if "\u2014" in value:
            raise ValueError(f"Em dash found in generated output: {name}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    data = generate(offline=args.offline)
    generated = outputs(data)
    ensure_no_em_dash(generated)

    has_diff = False
    for relative_path, content in generated.items():
        path = ROOT / relative_path
        if args.check:
            actual = path.read_text() if path.exists() else None
            if actual != content:
                has_diff = True
                print(f"{relative_path} is out of date", file=sys.stderr)
                if actual is not None:
                    diff = difflib.unified_diff(
                        actual.splitlines(),
                        content.splitlines(),
                        fromfile=f"current/{relative_path}",
                        tofile=f"generated/{relative_path}",
                        lineterm="",
                    )
                    for line in diff:
                        print(line, file=sys.stderr)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    if args.check:
        return 1 if has_diff else 0

    print("Generated README showcase outputs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
