#!/usr/bin/env python3
"""Refresh profile SVGs, stable release links, and optional RSS/Atom posts."""
import datetime as dt
import html
import json
import os
from pathlib import Path
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OWNER = "ngominhtrungcmag"
PROJECTS = {
    "macbook-dev-setup-2026": "MacBook Dev Setup 2026",
    "mac-remote-workspace": "Mac Remote Workspace",
}
OUT = ROOT / "assets" / "generated"
README = ROOT / "README.md"
PALETTES = {
    "light": ("#ffffff", "#d0d7de", "#172b42", "#52667d", "#087c8b", ["#ebedf0", "#b8e9db", "#78cfc0", "#279c94", "#08776e"]),
    "dark": ("#0d1728", "#30465d", "#eff6ff", "#9bb1ca", "#63dec7", ["#1d2d40", "#164d50", "#206f6b", "#31a899", "#64dfb9"]),
}


def valid_https(url):
    try:
        p = urllib.parse.urlsplit(url)
        return (p.scheme == "https" and bool(p.hostname) and not p.username
                and not p.password and not any(c.isspace() for c in url))
    except ValueError:
        return False


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not valid_https(newurl):
            raise ValueError("Only HTTPS redirects are allowed")
        if req.has_header("Authorization") and urllib.parse.urlsplit(newurl).hostname != "api.github.com":
            raise ValueError("Refusing cross-host redirect with GitHub credentials")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, *, payload=None, github=False):
    if not valid_https(url):
        raise ValueError("Only HTTPS URLs are supported")
    headers = {"User-Agent": "GitHub-Profile-Refresh/1.0"}
    if github:
        if urllib.parse.urlsplit(url).hostname != "api.github.com":
            raise ValueError("GitHub token must only be sent to api.github.com")
        headers.update({"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                        "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"})
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, headers=headers,
                                 data=json.dumps(payload).encode() if payload is not None else None)
    with urllib.request.build_opener(SafeRedirect()).open(req, timeout=30) as resp:
        body = resp.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("Response exceeds 2 MB")
    return body


def api(path):
    return json.loads(request("https://api.github.com" + path, github=True))


def contribution_calendar():
    query = """query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }"""
    data = json.loads(request("https://api.github.com/graphql", github=True,
                              payload={"query": query, "variables": {"login": OWNER}}))
    if data.get("errors") or not data.get("data", {}).get("user"):
        raise RuntimeError("GitHub GraphQL contribution calendar unavailable")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def public_stats():
    user = api("/users/" + OWNER)
    repos = []
    for page in range(1, 101):
        batch = api(f"/users/{OWNER}/repos?type=owner&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError("Unexpected repository response")
        repos.extend(x for x in batch if not x["private"] and not x["fork"])
        if len(batch) < 100:
            break
    else:
        raise RuntimeError("Public repository pagination limit exceeded")
    return len(repos), sum(x["stargazers_count"] for x in repos), user["followers"]


def esc(s):
    return html.escape(str(s), quote=True)


def svg_start(w, h, bg, border, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img"><title>{esc(title)}</title>'
            f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="13" '
            f'fill="{bg}" stroke="{border}"/>'
            '<g font-family="system-ui, -apple-system, Segoe UI, sans-serif">')


def txt(x, y, s, color, size=14, bold=False, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{600 if bold else 400}" text-anchor="{anchor}">{esc(s)}</text>')


def stats_svg(stats, calendar, palette):
    bg, border, fg, muted, accent, _ = palette
    w, h = 840, 150
    metrics = [("Original public repos", stats[0]), ("Stars earned", stats[1]),
               ("Followers", stats[2]), ("Profile contributions", calendar["totalContributions"])]
    parts = [svg_start(w, h, bg, border, "GitHub activity overview"),
             txt(24, 32, "GitHub overview", fg, 19, True),
             txt(816, 32, "Public repo stats · trailing-year profile activity", muted, 11, anchor="end")]
    for i, (label, value) in enumerate(metrics):
        x = 24 + i * 204
        if i:
            parts.append(f'<path d="M{x-10} 53 V125" stroke="{border}"/>')
        parts += [txt(x, 88, f"{value:,}", accent, 29, True),
                  txt(x, 115, label, muted, 12)]
    return "".join(parts) + "</g></svg>\n"


def activity_svg(calendar, palette):
    bg, border, fg, muted, accent, colors = palette
    weeks = calendar["weeks"]
    if not weeks or len(weeks) > 55:
        raise ValueError("Unexpected contribution calendar")
    days = [d for week in weeks for d in week["contributionDays"]]
    peak = max((d["contributionCount"] for d in days), default=0)
    totals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    weekly_peak = max(totals) or 1
    parts = [svg_start(840, 254, bg, border, "GitHub contribution calendar and weekly activity"),
             txt(24, 30, "Contribution activity", fg, 19, True),
             txt(816, 30, f'{calendar["totalContributions"]:,} contributions · trailing year', muted, 12, anchor="end")]
    step, left, chart_y = 13.7, 45, 111
    for i, total in enumerate(totals):
        height = 60 * total / weekly_peak
        if total:
            parts.append(f'<rect x="{left+i*step:.2f}" y="{chart_y-height:.2f}" width="9.5" height="{height:.2f}" rx="2" fill="{accent}" opacity=".9"><title>{total} contributions that week</title></rect>')
    parts.append(f'<path d="M{left} {chart_y} H{left+len(weeks)*step:.2f}" stroke="{border}"/>')
    for i, week in enumerate(weeks):
        month_label = next((dt.date.fromisoformat(d["date"]).strftime("%b") for d in week["contributionDays"] if dt.date.fromisoformat(d["date"]).day == 1), None)
        if month_label:
            parts.append(txt(left+i*step, 132, month_label, muted, 10))
        for d in week["contributionDays"]:
            date = dt.date.fromisoformat(d["date"])
            n = int(d["contributionCount"])
            row = (date.weekday() + 1) % 7
            level = 0 if n == 0 else min(4, 1 + int((n-1)*4/max(peak, 1)))
            parts.append(f'<rect x="{left+i*step:.2f}" y="{140+row*13:.2f}" width="11" height="11" rx="2" fill="{colors[level]}"><title>{date.isoformat()}: {n} contributions</title></rect>')
    for label, row in (("Mon", 1), ("Wed", 3), ("Fri", 5)):
        parts.append(txt(12, 149+row*13, label, muted, 9))
    parts.append(txt(24, 242, "Weekly totals above · daily contributions below", muted, 10))
    parts.append(txt(674, 242, "Less", muted, 10))
    for i, c in enumerate(colors):
        parts.append(f'<rect x="{704+i*13}" y="233" width="10" height="10" rx="2" fill="{c}"/>')
    parts.append(txt(773, 242, "More", muted, 10))
    return "".join(parts) + "</g></svg>\n"


def link(label, url):
    if not valid_https(url):
        raise ValueError("Invalid link")
    safe_label = esc(" ".join(str(label).split())).replace("|", "&#124;")
    safe_label = safe_label.replace("[", "&#91;").replace("]", "&#93;").replace(chr(96), "&#96;")
    safe_url = esc(url).replace("|", "%7C")
    return f'<a href="{safe_url}">{safe_label}</a>'


def releases():
    rows = ["| Project | Latest release | Published |", "| :--- | :--- | :--- |"]
    for project, title in PROJECTS.items():
        data = api(f"/repos/{OWNER}/{project}/releases/latest")
        date = data["published_at"][:10]
        dt.date.fromisoformat(date)
        rows.append(f'| {title} | {link(data["tag_name"], data["html_url"])} | {date} |')
    return "\n".join(rows)


def blog_posts(feed):
    if not valid_https(feed):
        raise ValueError("BLOG_FEED_URL must be a public HTTPS RSS/Atom URL")
    data = request(feed)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("DTD and entity declarations are not permitted")
    root = ET.fromstring(data)
    items = root.findall("./channel/item") or root.findall("./{*}entry")
    seen, rows = set(), []
    for item in items:
        title = item.findtext("title") or item.findtext("{*}title") or ""
        url = ""
        for node in item.findall("{*}link"):
            if node.get("rel", "alternate") == "alternate":
                url = node.get("href") or (node.text or "").strip()
                if url:
                    break
        url = urllib.parse.urljoin(feed, url) if url else ""
        if not title.strip() or not valid_https(url) or url in seen:
            continue
        seen.add(url)
        rows.append("- " + link(title[:200], url))
        if len(rows) == 5:
            break
    if not rows:
        raise ValueError("Feed contains no usable public posts; previous list retained")
    return "\n".join(rows)


def replace_block(text, name, value):
    begin, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) >= text.index(end):
        raise ValueError(f"Missing or duplicated {name} markers")
    start, stop = text.index(begin)+len(begin), text.index(end)
    return text[:start] + "\n" + value.strip() + "\n" + text[stop:]


def self_test():
    cal = {"totalContributions": 3, "weeks": [{"contributionDays": [
        {"date": "2026-11-01", "contributionCount": 0},
        {"date": "2026-11-02", "contributionCount": 3}]}]}
    for palette in PALETTES.values():
        ET.fromstring(stats_svg((2, 5, 7), cal, palette))
        ET.fromstring(activity_svg(cal, palette))
    assert replace_block("a\n<!-- BLOG:START -->\nold\n<!-- BLOG:END -->\nb", "BLOG", "new") == "a\n<!-- BLOG:START -->\nnew\n<!-- BLOG:END -->\nb"
    assert not valid_https("javascript:alert(1)")
    assert not valid_https("https://user:pass@example.com")
    assert "&lt;" in link("<bad>", "https://example.com")
    print("Self-test passed")


def main():
    if "--self-test" in sys.argv:
        self_test()
        return 0
    self_test()
    OUT.mkdir(parents=True, exist_ok=True)
    readme = README.read_text(encoding="utf-8")
    errors = []
    try:
        stats = public_stats()
        cal = contribution_calendar()
        files = {}
        for theme, palette in PALETTES.items():
            files[f"stats-{theme}.svg"] = stats_svg(stats, cal, palette)
            files[f"activity-{theme}.svg"] = activity_svg(cal, palette)
        for filename, svg in files.items():
            ET.fromstring(svg)
            (OUT / filename).write_text(svg, encoding="utf-8")
    except Exception as exc:
        errors.append("GitHub activity: " + type(exc).__name__)
    try:
        readme = replace_block(readme, "RELEASES", releases())
    except Exception as exc:
        errors.append("Releases: " + type(exc).__name__)
    feed = os.environ.get("BLOG_FEED_URL", "").strip()
    if feed:
        try:
            readme = replace_block(readme, "BLOG", blog_posts(feed))
        except Exception as exc:
            errors.append("Blog feed: " + type(exc).__name__)
    else:
        print("BLOG_FEED_URL is not configured; retaining the existing blog block.")
    README.write_text(readme, encoding="utf-8")
    for error in errors:
        print(f"::warning::{error}; existing content retained where possible")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
