#!/usr/bin/env python3
"""Pixel Studio - a self-hosted GitHub profile README generator.

Renders crisp pixel-art SVG cards from live GitHub + Open-Meteo data and
rebuilds README.md. Standard library plus `requests` and `Pillow` only.

Usage:
    python scripts/generate_studio.py            # live data, falls back offline
    python scripts/generate_studio.py --dry-run  # render, do not touch README
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_font as pf  # noqa: E402

USER = "godly-raam"
DISPLAY_NAME = "Banshōman"
PLAQUE_NAME = "BANSHOMAN"
TZ = "Asia/Kolkata"
IST = timezone(timedelta(hours=5, minutes=30))
LAT, LON = 18.5204, 73.8567

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

API = "https://api.github.com"
GRAPHQL = "https://api.github.com/graphql"
WEATHER_URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={LAT}&longitude={LON}&current=weather_code,is_day"
)
AVATAR_URL = f"https://avatars.githubusercontent.com/{USER}"
WEATHER_OPEN_METEO = "https://open-meteo.com/"

# Palette
CANVAS = "#0d1117"
CARD = "#161b22"
BORDER = "#30363d"
GREEN = "#3fb950"
WHITE = "#ffffff"
TEXT = "#c9d1d9"
MUTED = "#8b949e"
DIM = "#21262d"

PROJECTS = ["Quantum_QRC", "FERAL", "Latch", "LedgerProbe"]
PROJECT_FALLBACK = {
    "Quantum_QRC": {
        "description": "First Quantum Reservoir Computing system for optimization "
                       "problems, with a reproducible hybrid quantum-classical "
                       "pipeline.",
        "stars": 2,
        "language": "Python",
    },
    "FERAL": {
        "description": "AI-orchestrated pentesting harness in Rust with multi-agent "
                       "vulnerability research and structured evidence capture.",
        "stars": 1,
        "language": "Rust",
    },
    "Latch": {
        "description": "Deterministic security verifier for Model Context Protocol "
                       "servers: policy fuzzing, replayable findings, CI-ready "
                       "reports.",
        "stars": 1,
        "language": "Python",
    },
    "LedgerProbe": {
        "description": "API authorization and business-logic testing engine for "
                       "BOLA and broken function-level access control bugs.",
        "stars": 1,
        "language": "Python",
    },
}
FALLBACK_BIO = (
    "Always doing Something Godly. Destroying elegant and efficient solutions to "
    "complex problems better than Almighty."
)
LANG_COLORS = {
    "Python": "#3b78a8",
    "Rust": "#d98a3c",
    "C": "#4a8cc7",
    "C++": "#4a8cc7",
    "Go": "#c94a4a",
    "TypeScript": "#8a4baf",
    "JavaScript": "#c9b93a",
    "HTML": "#c94a4a",
    "Shell": "#3da34d",
    "Java": "#a87458",
}
SPRITE_PALETTES = {
    "Rust": ("#3d2b24", "#a87458"),
    "Python": ("#1c2d42", "#3b78a8"),
}
DEFAULT_SPRITE = ("#1c2d42", "#3b78a8")

HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "pixel-studio"}

_PUNCT_MAP = {"—": "-", "–": "-", "“": '"', "”": '"', "’": "'", "‘": "'",
              "…": "...", "ō": "Ō"}


def clean(text: str) -> str:
    """Drop characters the bitmap font cannot draw (emoji, symbols)."""
    out = []
    for ch in text:
        if ch in _PUNCT_MAP:
            out.append(_PUNCT_MAP[ch])
        elif ch.upper() in pf.GLYPHS or ch == "\n":
            out.append(ch)
        elif ord(ch) > 127:
            continue
        else:
            out.append(ch)
    return " ".join("".join(out).split())


# --------------------------------------------------------------------------- #
# SVG helpers
# --------------------------------------------------------------------------- #
class SVG:
    def __init__(self, width: int, height: int, radius: int = 12,
                 fill: str = CARD, stroke: str | None = BORDER):
        self.width = width
        self.height = height
        radius = radius
        self.parts: list[str] = []
        self.open = (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}" '
            f'shape-rendering="crispEdges">'
        )
        self.parts.append(
            f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
            f'rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="1"/>'
            if stroke
            else f'<rect width="{width}" height="{height}" rx="{radius}" fill="{fill}"/>'
        )

    def rect(self, x, y, w, h, fill, rx=0, stroke=None, sw=1, opacity=None):
        attrs = [
            f'x="{x:g}"', f'y="{y:g}"', f'width="{w:g}"', f'height="{h:g}"',
            f'fill="{fill}"',
        ]
        if rx:
            attrs.append(f'rx="{rx:g}"')
        if stroke:
            attrs.extend([f'stroke="{stroke}"', f'stroke-width="{sw:g}"'])
        if opacity is not None:
            attrs.append(f'opacity="{opacity:g}"')
        self.parts.append(f"<rect {' '.join(attrs)}/>")

    def poly(self, points, fill, opacity=None):
        pts = " ".join(f"{x:g},{y:g}" for x, y in points)
        extra = f' opacity="{opacity:g}"' if opacity is not None else ""
        self.parts.append(f'<polygon points="{pts}" fill="{fill}"{extra}/>')

    def line(self, x1, y1, x2, y2, stroke, sw=1, dash=None, cap="butt"):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" '
            f'stroke="{stroke}" stroke-width="{sw:g}" stroke-linecap="{cap}"{extra}/>'
        )

    def circle(self, cx, cy, r, fill, stroke=None, sw=1):
        extra = f' stroke="{stroke}" stroke-width="{sw:g}"' if stroke else ""
        self.parts.append(
            f'<circle cx="{cx:g}" cy="{cy:g}" r="{r:g}" fill="{fill}"{extra}/>'
        )

    def text(self, value, x, y, scale=1, fill=WHITE, anchor="start", opacity=None,
             line_gap=None):
        element = pf.path(value, x, y, scale=scale, fill=fill, anchor=anchor,
                          opacity=opacity, line_gap=line_gap)
        if element:
            self.parts.append(element)
        return pf.text_width(value, scale)

    def image(self, x, y, w, h, data_uri):
        self.parts.append(
            f'<image x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" '
            f'preserveAspectRatio="none" xlink:href="{data_uri}" '
            f'href="{data_uri}"/>'
        )

    def raw(self, markup: str):
        self.parts.append(markup)

    def render(self) -> str:
        return self.open + "".join(self.parts) + "</svg>"


# --------------------------------------------------------------------------- #
# Live data
# --------------------------------------------------------------------------- #
def session() -> requests.Session:
    s = requests.Session()
    token = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN")
    s.headers.update(HEADERS)
    if token:
        s.headers["Authorization"] = f"Bearer {token}"
    s.timeout = 25
    return s


def get_json(s: requests.Session, url: str) -> dict | list | None:
    try:
        resp = s.get(url, timeout=25)
        if resp.status_code != 200:
            print(f"  ! {resp.status_code} {url}")
            return None
        return resp.json()
    except Exception as exc:  # network problems must never break the build
        print(f"  ! request failed {url}: {exc}")
        return None


def fetch_profile(s: requests.Session) -> dict:
    data = get_json(s, f"{API}/users/{USER}") or {}
    return {
        "login": data.get("login", USER),
        "name": data.get("name") or DISPLAY_NAME,
        "bio": data.get("bio") or FALLBACK_BIO,
        "location": data.get("location") or "Earth",
        "followers": data.get("followers", 0),
        "public_repos": data.get("public_repos", 0),
        "avatar_url": data.get("avatar_url", AVATAR_URL),
    }


def fetch_repos(s: requests.Session) -> list[dict]:
    repos = get_json(s, f"{API}/users/{USER}/repos?per_page=100&sort=updated") or []
    if not isinstance(repos, list):
        return []
    return [r for r in repos if not r.get("fork")]


def fetch_weather() -> dict:
    # No auth header: this request goes to a third party, never leak the token.
    try:
        resp = requests.get(WEATHER_URL, timeout=25)
        data = resp.json() if resp.status_code == 200 else {}
    except Exception as exc:
        print(f"  ! weather failed: {exc}")
        data = {}
    current = data.get("current") or {}
    return {
        "code": int(current.get("weather_code", 0) or 0),
        "is_day": int(current.get("is_day", 1) or 0),
    }


def weather_kind(code: int, is_day: int) -> str:
    if is_day == 0:
        return "night"
    if code in (0, 1):
        return "clear"
    if code in (2, 3, 45, 48, 71, 73, 75, 77, 85, 86, 56, 57, 66, 67):
        return "cloudy"
    return "rain"


def calendar_from_graphql(s: requests.Session) -> dict | None:
    if "Authorization" not in s.headers:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }
    """
    try:
        resp = s.post(GRAPHQL, json={"query": query, "variables": {"login": USER}},
                      timeout=25)
        if resp.status_code != 200:
            print(f"  ! graphql {resp.status_code}: {resp.text[:120]}")
            return None
        payload = resp.json()
        if "errors" in payload:
            print(f"  ! graphql errors: {str(payload['errors'])[:160]}")
            return None
        calendar = payload["data"]["user"]["contributionsCollection"][
            "contributionCalendar"]
        days = {}
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                days[day["date"]] = day["contributionCount"]
        return {"days": days, "total": calendar["totalContributions"]}
    except Exception as exc:
        print(f"  ! graphql failed: {exc}")
        return None


def calendar_from_html(s: requests.Session) -> dict | None:
    """Public contributions page, used when no token is available."""
    try:
        resp = s.get(f"https://github.com/users/{USER}/contributions", timeout=25)
        if resp.status_code != 200:
            print(f"  ! contributions html {resp.status_code}")
            return None
        import re
        html = resp.text
        levels = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"',
                            html)
        if not levels:
            return None
        counts = {0: 0, 1: 1, 2: 3, 3: 6, 4: 10}
        days = {day: counts.get(int(level), 0) for day, level in levels}
        return {"days": days, "total": sum(days.values())}
    except Exception as exc:
        print(f"  ! contributions html failed: {exc}")
        return None


def fetch_calendar(s: requests.Session) -> dict:
    data = calendar_from_graphql(s) or calendar_from_html(s) or {"days": {}, "total": 0}
    # Make sure the window always has entries even with partial data.
    today = datetime.now(IST).date()
    for offset in range(26 * 7 + 7):
        key = (today - timedelta(days=offset)).isoformat()
        data["days"].setdefault(key, 0)
    return data


def fetch_commit_messages(s: requests.Session) -> list[tuple[str, str]]:
    headers = {"Accept": "application/vnd.github.cloak-preview+json"}
    try:
        resp = s.get(
            f"{API}/search/commits?q=author:{USER}&sort=committer-date&per_page=12",
            headers=headers, timeout=25)
        if resp.status_code == 200:
            items = resp.json().get("items", [])
            out = []
            for item in items:
                repo = item["repository"]["full_name"].split("/")[-1]
                message = item["commit"]["message"].split("\n")[0].strip()
                if message:
                    out.append((repo, message))
            if out:
                return out[:7]
        else:
            print(f"  ! search commits {resp.status_code}")
    except Exception as exc:
        print(f"  ! search commits failed: {exc}")

    events = get_json(s, f"{API}/users/{USER}/events/public?per_page=100") or []
    out = []
    for event in events if isinstance(events, list) else []:
        if event.get("type") != "PushEvent":
            continue
        repo = event["repo"]["name"].split("/")[-1]
        for commit in (event.get("payload", {}).get("commits") or []):
            message = commit.get("message", "").split("\n")[0].strip()
            if message:
                out.append((repo, message))
    if out:
        return out[:7]

    return [
        ("FERAL", "feat(core,cli): add multi-agent scoring engine"),
        ("Latch", "fix(field-study): harden MCP policy verifier"),
        ("Quantum_QRC", "feat(pipeline): reproducible reservoir sweeps"),
        ("LedgerProbe", "feat(bola): add authorization diff engine"),
        ("FERAL", "chore(release): bump evidence schema version"),
        ("Latch", "test(replay): cover session token drift"),
        ("LedgerProbe", "docs: document business-logic probes"),
    ]


def fetch_totals(s: requests.Session, calendar: dict) -> dict:
    commits = prs = 0
    try:
        r = s.get(f"{API}/search/commits?q=author:{USER}&per_page=1", timeout=25)
        if r.status_code == 200:
            commits = r.json().get("total_count", 0)
    except Exception:
        pass
    try:
        r = s.get(f"{API}/search/issues?q=author:{USER}+type:pr&per_page=1",
                  timeout=25)
        if r.status_code == 200:
            prs = r.json().get("total_count", 0)
    except Exception:
        pass
    return {"commits": commits, "prs": prs, "yearly": calendar["total"]}


def streaks(days: dict[str, int]) -> tuple[int, int]:
    today = datetime.now(IST).date()
    current = 0
    cursor = today
    if days.get(cursor.isoformat(), 0) == 0:
        cursor -= timedelta(days=1)  # a streak may still be alive until today ends
    while days.get(cursor.isoformat(), 0) > 0:
        current += 1
        cursor -= timedelta(days=1)

    best = run = 0
    for key in sorted(days):
        if days[key] > 0:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return current, best


def language_books(repos: list[dict]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for repo in repos:
        lang = repo.get("language")
        if lang:
            counts[lang] = counts.get(lang, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return ranked or [("Python", 4), ("Rust", 3), ("C", 2), ("Go", 2),
                      ("TypeScript", 1)]


def avatar_png(url: str) -> str:
    try:
        resp = requests.get(url, timeout=25)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
        small = img.resize((20, 20), Image.NEAREST)
        crisp = small.resize((92, 92), Image.NEAREST)
        buf = io.BytesIO()
        crisp.save(buf, format="PNG", optimize=True)
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as exc:
        print(f"  ! avatar failed: {exc}")
        return ""


# --------------------------------------------------------------------------- #
# Hero: pixel art developer room
# --------------------------------------------------------------------------- #
def draw_window(svg: SVG, kind: str) -> None:
    sky = {"clear": "#6bb6ff", "cloudy": "#5c7694", "rain": "#3b4d63",
           "night": "#121926"}[kind]
    svg.rect(48, 36, 184, 136, "#11151c")
    svg.rect(52, 40, 176, 128, sky)

    if kind == "clear":
        # pixel sun, top-left pane
        svg.rect(80, 56, 12, 4, "#f5c242")
        svg.rect(74, 60, 24, 4, "#f5c242")
        svg.rect(72, 64, 28, 8, "#f5c242")
        svg.rect(74, 72, 24, 4, "#f5c242")
        svg.rect(80, 76, 12, 4, "#f5c242")
        svg.rect(64, 52, 4, 4, "#f5c242")
        svg.rect(104, 56, 4, 4, "#f5c242")
        svg.rect(68, 82, 4, 4, "#f5c242")
        # Drift the cloud layers together so their pixel shapes stay intact.
        svg.raw('<g><animateTransform attributeName="transform" type="translate" values="0 0; 6 0; 0 0" dur="12s" repeatCount="indefinite"/>')
        svg.rect(148, 58, 44, 10, "#ffffff")
        svg.rect(156, 52, 24, 8, "#ffffff")
        svg.rect(166, 48, 12, 6, "#ffffff")
        svg.rect(64, 124, 36, 8, "#ffffff")
        svg.rect(72, 118, 20, 8, "#ffffff")
        svg.raw("</g>")
    elif kind == "cloudy":
        svg.raw('<g><animateTransform attributeName="transform" type="translate" values="0 0; 6 0; 0 0" dur="12s" repeatCount="indefinite"/>')
        svg.rect(62, 72, 56, 16, "#d5dde8")
        svg.rect(72, 64, 30, 10, "#ffffff")
        svg.rect(94, 68, 18, 8, "#e8eef6")
        svg.rect(146, 58, 50, 14, "#c3ccd8")
        svg.rect(156, 50, 28, 10, "#e8eef6")
        svg.rect(178, 56, 14, 8, "#ffffff")
        svg.rect(64, 116, 52, 12, "#c3ccd8")
        svg.rect(76, 108, 26, 10, "#ffffff")
        svg.rect(148, 126, 48, 10, "#d5dde8")
        svg.rect(160, 118, 24, 8, "#e8eef6")
        svg.raw("</g>")
    elif kind == "rain":
        svg.raw('<g><animateTransform attributeName="transform" type="translate" values="0 0; 4 0; 0 0" dur="10s" repeatCount="indefinite"/>')
        svg.rect(62, 66, 56, 16, "#6c7f95")
        svg.rect(72, 58, 30, 10, "#7c8ea3")
        svg.rect(144, 70, 52, 14, "#6c7f95")
        svg.rect(154, 62, 28, 10, "#7c8ea3")
        svg.raw("</g>")
        for i in range(10):
            rx = 62 + i * 14
            ry = 110 if i % 2 == 0 else 128
            svg.rect(rx, ry, 3, 8, "#58a6ff")
            svg.rect(rx - 3, ry + 8, 3, 5, "#58a6ff")
    else:
        # crescent moon, top-left pane
        svg.rect(74, 52, 16, 4, "#f5e6a3")
        svg.rect(70, 56, 24, 4, "#f5e6a3")
        svg.rect(68, 60, 28, 8, "#f5e6a3")
        svg.rect(70, 68, 24, 4, "#f5e6a3")
        svg.rect(74, 72, 16, 4, "#f5e6a3")
        svg.rect(82, 52, 20, 4, sky)
        svg.rect(84, 56, 22, 4, sky)
        svg.rect(86, 60, 22, 8, sky)
        svg.rect(84, 68, 20, 4, sky)
        svg.rect(80, 72, 14, 4, sky)
        for sx, sy in ((108, 60), (120, 76), (104, 86), (152, 54), (168, 68),
                       (190, 58), (156, 88), (66, 116), (88, 132), (106, 118),
                       (152, 116), (174, 134), (196, 120), (124, 60)):
            svg.rect(sx, sy, 3, 3, "#ffffff")

    svg.rect(132, 40, 8, 128, "#11151c")
    svg.rect(52, 100, 176, 8, "#11151c")
    svg.rect(44, 168, 192, 10, "#6e4e37")
    svg.rect(44, 178, 192, 4, "#5a3f2c")


def draw_plaque(svg: SVG) -> None:
    svg.rect(352, 40, 144, 62, "#141820")
    svg.rect(355, 43, 138, 56, "#e8dec8")
    svg.text(PLAQUE_NAME, 424, 57, scale=2, fill="#141820", anchor="middle")
    svg.rect(384, 82, 80, 3, "#141820")


def draw_clock(svg: SVG, now: datetime) -> None:
    cx, cy, r = 744, 82, 40
    svg.circle(cx, cy, r, "#141820")
    svg.circle(cx, cy, r - 5, "#e8dec8")
    for angle in range(0, 360, 90):
        rad = math.radians(angle)
        svg.rect(int(cx + (r - 11) * math.sin(rad)) - 2,
                 int(cy - (r - 11) * math.cos(rad)) - 2, 4, 4, "#141820")
    minute = now.minute
    hour = now.hour % 12
    minute_angle = math.radians(minute * 6)
    hour_angle = math.radians(hour * 30 + minute * 0.5)
    mx = cx + (r - 15) * math.sin(minute_angle)
    my = cy - (r - 15) * math.cos(minute_angle)
    hx = cx + (r - 22) * math.sin(hour_angle)
    hy = cy - (r - 22) * math.cos(hour_angle)
    svg.line(cx, cy, mx, my, "#141820", sw=3)
    svg.line(cx, cy, hx, hy, "#141820", sw=5)
    svg.rect(cx - 3, cy - 3, 6, 6, "#141820")


def draw_plant(svg: SVG) -> None:
    svg.poly([(84, 372), (132, 372), (124, 414), (92, 414)], "#8c5230")
    svg.rect(80, 366, 56, 8, "#a06442")
    leaves = [
        (98, 352, 18, 14), (78, 340, 16, 12), (112, 338, 18, 12),
        (92, 324, 20, 12), (64, 330, 14, 10), (126, 326, 14, 10),
        (104, 312, 16, 10), (80, 316, 12, 8),
    ]
    for lx, ly, lw, lh in leaves:
        svg.rect(lx, ly, lw, lh, "#3da34d")
    for lx, ly in ((100, 336), (86, 328), (118, 330), (92, 356), (110, 358)):
        svg.rect(lx, ly, 4, 6, "#2f7f3c")
    svg.rect(102, 348, 6, 20, "#2f7f3c")


def draw_shelves(svg: SVG, books: list[tuple[str, int]]) -> None:
    svg.rect(676, 136, 132, 7, "#6e4e37")
    svg.rect(676, 143, 132, 3, "#5a3f2c")
    svg.rect(688, 146, 6, 8, "#5a3f2c")
    svg.rect(790, 146, 6, 8, "#5a3f2c")
    svg.rect(676, 196, 132, 7, "#6e4e37")
    svg.rect(676, 203, 132, 3, "#5a3f2c")

    x = 686
    for index, (lang, weight) in enumerate(books):
        height = 22 + min(weight, 5) * 3
        width = 9 + (index % 3) * 2
        color = LANG_COLORS.get(lang, "#8a4baf")
        svg.rect(x, 136 - height, width, height, color)
        svg.rect(x + 2, 136 - height + 5, width - 4, 2, "#e8dec8", opacity=0.55)
        svg.rect(x + 2, 136 - height + 11, width - 4, 2, "#e8dec8", opacity=0.35)
        x += width + 3

    # two books lying flat on the lower shelf
    svg.rect(692, 184, 40, 6, "#3b78a8")
    svg.rect(696, 178, 34, 6, "#8a4baf")
    svg.rect(756, 180, 30, 5, "#c94a4a")


def draw_cat(svg: SVG) -> None:
    orange, dark = "#d98a3c", "#a8622c"
    svg.raw('<g><animateTransform attributeName="transform" type="translate" values="0 0; 0 -2; 0 0" dur="3s" repeatCount="indefinite"/>')
    svg.rect(700, 366, 92, 22, orange)
    svg.rect(700, 362, 18, 12, orange)
    svg.rect(704, 356, 8, 8, orange)
    svg.rect(714, 356, 8, 8, orange)
    svg.rect(706, 372, 4, 3, dark)
    svg.rect(714, 376, 4, 3, dark)
    svg.rect(792, 372, 12, 6, orange)
    svg.rect(802, 360, 6, 14, orange)
    svg.rect(702, 386, 8, 4, orange)
    svg.rect(726, 386, 8, 4, orange)
    svg.rect(760, 386, 8, 4, orange)
    svg.rect(782, 386, 8, 4, orange)
    svg.raw("</g><g fill=\"#c9d1d9\"><animateTransform attributeName=\"transform\" type=\"translate\" values=\"0 0; 0 -8; 0 0\" dur=\"3.6s\" repeatCount=\"indefinite\"/><animate attributeName=\"opacity\" values=\"0.45;1;0.45\" dur=\"3.6s\" repeatCount=\"indefinite\"/>")
    for tx, ty in ((728, 344), (744, 330), (760, 316)):
        svg.rect(tx, ty, 9, 3, "#c9d1d9")
        svg.rect(tx + 6, ty + 3, 3, 3, "#c9d1d9")
        svg.rect(tx, ty + 6, 9, 3, "#c9d1d9")
    svg.raw("</g>")


def draw_desk(svg: SVG) -> None:
    svg.rect(146, 282, 548, 16, "#7a5438")
    svg.rect(146, 298, 548, 4, "#63422b")
    svg.rect(166, 302, 16, 104, "#63422b")
    svg.rect(656, 302, 16, 104, "#63422b")
    svg.rect(560, 302, 104, 54, "#7a5438")
    svg.rect(560, 302, 104, 3, "#63422b")
    svg.rect(590, 320, 44, 5, "#e8dec8", opacity=0.7)
    svg.rect(590, 336, 44, 5, "#e8dec8", opacity=0.4)


def draw_monitor(svg: SVG, commits: list[tuple[str, str]]) -> None:
    svg.rect(286, 150, 268, 126, "#2d3442", rx=6)
    svg.rect(294, 158, 252, 100, "#161b24")
    svg.rect(412, 276, 16, 6, "#2d3442")
    svg.rect(396, 280, 48, 4, "#2d3442")

    svg.text("$ git log --oneline", 302, 168, scale=1, fill="#58d668")
    svg.rect(302, 178, 236, 1, "#2d3442")

    y = 185
    for repo, message in commits[:7]:
        label = f"{repo}: {message}"
        svg.text(pf.fit(label, 234, 1), 302, y, scale=1, fill="#58d668")
        y += 10
    svg.raw('<rect x="302" y="253" width="4" height="4" fill="#58d668"><animate attributeName="opacity" values="1;0;1" dur="1s" repeatCount="indefinite"/></rect>')


def draw_lamp(svg: SVG) -> None:
    svg.rect(200, 274, 44, 8, "#3e4552")
    svg.rect(218, 220, 8, 54, "#3e4552")
    svg.poly([(198, 220), (246, 220), (236, 192), (208, 192)], "#3e4552")
    svg.rect(214, 216, 16, 4, "#f5c242")
    svg.poly([(208, 222), (246, 222), (268, 262), (186, 262)], "#f5c242",
             opacity=0.08)


def draw_mug(svg: SVG) -> None:
    svg.rect(600, 252, 38, 30, "#e6e6e6")
    svg.rect(600, 252, 38, 4, "#c9c9c9")
    svg.rect(638, 258, 6, 16, "#e6e6e6")
    svg.rect(640, 262, 6, 10, "#161b22")
    svg.rect(606, 256, 26, 3, "#4b3525")
    svg.raw('<g fill="#c9d1d9" opacity="0.75"><animateTransform attributeName="transform" type="translate" values="0 0; 0 -7; 0 -14" dur="2.8s" repeatCount="indefinite"/><animate attributeName="opacity" values="0;0.8;0" dur="2.8s" repeatCount="indefinite"/>')
    svg.rect(606, 240, 4, 4, "#c9d1d9")
    svg.rect(616, 232, 4, 4, "#c9d1d9")
    svg.rect(626, 242, 4, 4, "#c9d1d9")
    svg.raw("</g>")


def draw_chair(svg: SVG) -> None:
    svg.rect(386, 302, 76, 62, "#4a5260", rx=8)
    svg.rect(396, 316, 56, 8, "#3e4552", rx=3)
    svg.rect(396, 334, 56, 8, "#3e4552", rx=3)
    svg.rect(376, 362, 96, 14, "#4a5260", rx=5)
    svg.rect(416, 376, 16, 26, "#3e4552")
    svg.rect(392, 402, 64, 8, "#4a5260", rx=4)
    for wx in (390, 420, 450):
        svg.rect(wx, 410, 8, 8, "#3e4552", rx=3)


def hero_svg(weather: dict, books, commits, now: datetime) -> str:
    svg = SVG(840, 430, radius=14, fill=CANVAS, stroke=BORDER)
    kind = weather_kind(weather["code"], weather["is_day"])

    # wallpaper + floor
    for x in range(0, 840, 28):
        svg.rect(x, 0, 14, 306, "#1c222e")
        svg.rect(x + 14, 0, 14, 306, "#202734")
    svg.rect(0, 306, 840, 10, "#6e4e37")
    svg.rect(0, 316, 840, 114, "#4a3525")
    for y in (316, 344, 372, 400):
        svg.line(0, y, 840, y, "#362519", sw=2)
    svg.line(0, 428, 840, 428, "#362519", sw=2)
    for index, x in enumerate(range(0, 840, 84)):
        start = (index % 2) * 42
        for y in (316, 344, 372, 400):
            svg.line(start, y, start, y + 28, "#362519", sw=2)

    draw_window(svg, kind)
    draw_plaque(svg)
    draw_clock(svg, now)
    draw_shelves(svg, books)
    draw_plant(svg)
    draw_desk(svg)
    draw_monitor(svg, commits)
    draw_lamp(svg)
    draw_mug(svg)
    draw_chair(svg)
    draw_cat(svg)
    return svg.render()


# --------------------------------------------------------------------------- #
# Cards
# --------------------------------------------------------------------------- #
def about_svg(profile: dict, stars: int, avatar: str) -> str:
    svg = SVG(840, 175)
    svg.text("> ABOUT", 26, 24, scale=2, fill=GREEN)
    svg.text("Banshōman", 26, 56, scale=3, fill=WHITE)

    bio_lines = pf.wrap(clean(profile["bio"]), 640, 1, max_lines=2)
    y = 94
    for line in bio_lines:
        svg.text(line, 26, y, scale=1, fill=TEXT)
        y += 12

    meta = (
        f"{clean(profile['location'])} · {profile['followers']} followers · "
        f"{profile['public_repos']} repositories · ★ {stars} stars"
    )
    svg.text(pf.fit(meta, 660, 1), 26, 144, scale=1, fill=MUTED)

    svg.rect(712, 40, 96, 96, "#0d1117", rx=8, stroke=BORDER)
    if avatar:
        svg.image(714, 42, 92, 92, avatar)
    else:
        svg.text("?", 746, 76, scale=4, fill=MUTED, anchor="middle")
    svg.rect(713, 41, 94, 94, "none", rx=7, stroke=WHITE, sw=2)
    return svg.render()


def stats_svg(stats: dict) -> str:
    svg = SVG(840, 105)
    cells = [
        (str(stats["commits"]), "COMMITS"),
        (str(stats["prs"]), "PULL REQS"),
        (str(stats["stars"]), "STARS"),
        (f"{stats['best_streak']}D", "BEST STREAK"),
    ]
    for index, (value, label) in enumerate(cells):
        cx = index * 210 + 105
        svg.text(value, cx, 28, scale=3, fill=WHITE, anchor="middle")
        svg.text(label, cx, 72, scale=1, fill=MUTED, anchor="middle")
        if index:
            svg.rect(index * 210, 28, 1, 49, DIM)
    return svg.render()


def projects_header_svg() -> str:
    svg = SVG(840, 40, radius=0, fill=CANVAS, stroke=None)
    svg.text("> PROJECTS", 26, 12, scale=2, fill=GREEN)
    svg.line(160, 20, 814, 20, DIM, sw=2, dash="6 6")
    return svg.render()


def sprite_rows(repo: str) -> list[int]:
    digest = hashlib.sha256(repo.encode()).digest()
    rows = []
    for r in range(8):
        half = digest[r] & 0x0F
        bits = 0
        for c in range(4):
            if half & (1 << c):
                bits |= 1 << c
                bits |= 1 << (7 - c)
        rows.append(bits)
    if not any(rows):
        rows[0] = 0b00111100
        rows[7] = 0b00011000
    return rows


def project_svg(repo: str, meta: dict) -> str:
    svg = SVG(412, 135)
    language = meta.get("language") or "Python"
    bg, sprite = SPRITE_PALETTES.get(language, DEFAULT_SPRITE)

    svg.rect(16, 27, 80, 80, bg, rx=8)
    rows = sprite_rows(repo)
    for r, bits in enumerate(rows):
        for c in range(8):
            if bits & (1 << (7 - c)):
                svg.rect(16 + c * 10, 27 + r * 10, 10, 10, sprite)
    svg.rect(16, 27, 80, 80, "none", rx=8, stroke="#30363d")

    svg.text(pf.fit(repo, 280, 2), 112, 22, scale=2, fill=WHITE)

    description = clean(meta.get("description") or "No description yet.")
    lines = pf.wrap(description, 284, 1, max_lines=3)
    y = 50
    for line in lines:
        svg.text(line, 112, y, scale=1, fill=MUTED)
        y += 12

    svg.text(f"★ {meta.get('stars', 0)}", 112, 104, scale=1, fill=GREEN)
    label = pf.fit(language, 100, 1)
    width = svg.text(label, 396, 104, scale=1, fill=MUTED, anchor="end")
    color = LANG_COLORS.get(language, "#8a4baf")
    svg.circle(396 - width - 8, 107, 4, color)
    return svg.render()


def level_color(count: int) -> str:
    if count <= 0:
        return "#1e242e"
    if count < 3:
        return "#194d2e"
    if count < 6:
        return "#267342"
    if count < 10:
        return "#339957"
    return "#4ce680"


def activity_svg(calendar: dict, current_streak: int, best_streak: int) -> str:
    svg = SVG(840, 210)
    svg.text("> ACTIVITY", 26, 22, scale=2, fill=GREEN)

    days = calendar["days"]
    today = datetime.now(IST).date()
    end = today + timedelta(days=(6 - today.weekday() + 1) % 7)  # Sunday
    start = end - timedelta(days=26 * 7 - 1)
    size, gap = 14, 4
    left, top = 26, 58
    for week in range(26):
        for weekday in range(7):
            day = start + timedelta(days=week * 7 + weekday)
            count = days.get(day.isoformat(), 0)
            svg.rect(left + week * (size + gap), top + weekday * (size + gap),
                     size, size, level_color(count), rx=2)

    svg.rect(520, 40, 1, 132, DIM)
    metrics = [
        ("CURRENT STREAK", f"{current_streak} day(s)"),
        ("BEST STREAK", f"{best_streak} days"),
        ("THIS YEAR", f"{calendar['total']}"),
    ]
    y = 56
    for label, value in metrics:
        svg.text(label, 552, y, scale=1, fill=MUTED)
        svg.text(value, 552, y + 14, scale=2, fill=WHITE)
        y += 44
        if y < 150:
            svg.rect(552, y - 12, 262, 1, DIM)
    return svg.render()


# --------------------------------------------------------------------------- #
# README
# --------------------------------------------------------------------------- #
def build_readme(project_urls: dict[str, str]) -> str:
    rows = []
    for pair in ((1, 2), (3, 4)):
        cells = []
        for index in pair:
            repo = PROJECTS[index - 1]
            cells.append(
                f'    <td align="center">\n'
                f'      <a href="{project_urls[repo]}">'
                f'<img src="assets/project-{index}.svg" alt="{repo}" width="412">'
                f'</a>\n'
                f'    </td>'
            )
        rows.append("  <tr>\n" + "\n".join(cells) + "\n  </tr>")
    table = (
        '<table border="0" cellspacing="0" cellpadding="0">\n'
        + "\n".join(rows)
        + "\n</table>"
    )

    return f"""<div align="center">

<img src="assets/studio-hero.svg" alt="Pixel art studio of {DISPLAY_NAME}: weather window, commit monitor, language shelf and a sleeping cat" width="840">

[GitHub](https://github.com/{USER}) · [TryHackMe](https://tryhackme.com/p/Banshoman) · [Website](https://banshoman.nekoweb.org/)

<img src="assets/about-card.svg" alt="About {DISPLAY_NAME}" width="840">

<img src="assets/stats-bar.svg" alt="Profile metrics" width="840">

<img src="assets/projects-header.svg" alt="Projects" width="840">

{table}

<img src="assets/activity-card.svg" alt="Contribution activity" width="840">

<sub>Pixel Studio · automated via GitHub Actions</sub>

</div>
"""


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"  + {path.relative_to(ROOT)} ({len(content)} bytes)")


def validate(paths: list[Path]) -> None:
    for path in paths:
        try:
            ET.parse(path)
        except ET.ParseError as exc:
            raise SystemExit(f"invalid XML in {path}: {exc}")
    print(f"  ✓ {len(paths)} SVGs parsed as valid XML")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Pixel Studio profile")
    parser.add_argument("--dry-run", action="store_true",
                        help="render assets but leave README.md untouched")
    args = parser.parse_args()

    s = session()
    print("fetching live data")
    now = datetime.now(IST)
    profile = fetch_profile(s)
    repos = fetch_repos(s)
    weather = fetch_weather()
    calendar = fetch_calendar(s)
    commits = fetch_commit_messages(s)
    totals = fetch_totals(s, calendar)
    current_streak, best_streak = streaks(calendar["days"])

    stars = sum(r.get("stargazers_count", 0) for r in repos)
    if not stars:
        stars = sum(m["stars"] for m in PROJECT_FALLBACK.values())

    stats = {
        "commits": totals["commits"],
        "prs": totals["prs"],
        "stars": stars,
        "best_streak": best_streak,
    }
    print(f"  weather={weather} streak={current_streak}/{best_streak} "
          f"stats={stats}")

    by_name = {r["name"]: r for r in repos}
    project_meta = {}
    project_urls = {}
    for name in PROJECTS:
        live = by_name.get(name, {})
        fallback = PROJECT_FALLBACK[name]
        project_meta[name] = {
            "description": live.get("description") or fallback["description"],
            "stars": live.get("stargazers_count", fallback["stars"]),
            "language": live.get("language") or fallback["language"],
        }
        project_urls[name] = live.get("html_url", f"https://github.com/{USER}/{name}")

    avatar = avatar_png(profile["avatar_url"])
    books = language_books(repos)

    ASSETS.mkdir(exist_ok=True)
    written = []
    outputs = {
        "studio-hero.svg": hero_svg(weather, books, commits, now),
        "about-card.svg": about_svg(profile, stars, avatar),
        "stats-bar.svg": stats_svg(stats),
        "projects-header.svg": projects_header_svg(),
        "activity-card.svg": activity_svg(calendar, current_streak, best_streak),
    }
    for index, name in enumerate(PROJECTS, start=1):
        outputs[f"project-{index}.svg"] = project_svg(name, project_meta[name])

    for name, markup in outputs.items():
        path = ASSETS / name
        write(path, markup)
        written.append(path)

    validate(written)

    if not args.dry_run:
        write(ROOT / "README.md", build_readme(project_urls))


if __name__ == "__main__":
    main()
