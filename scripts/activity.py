"""Render the public GitHub calendar as self-contained SVGs. Python 3.10+."""
import json
import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "Sabnish776"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "activity"
COLORS = ("#122b20", "#0e6f4a", "#12aa6c", "#2fe598", "#b4f8d8")
EMERALD = "#34d399"
MINT = "#6ee7b7"
WHITE = "#ecfdf5"
MUTED = "#87b09c"
PANEL_BG = "#05120d"
PANEL_BORDER = "#164331"
GRID_LINE = "#143829"


@dataclass(frozen=True)
class Day:
    date: date
    count: int
    level: int


class Calendar(HTMLParser):
    """Join date cells with GitHub's accessible tooltips via their IDs."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.labels = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.cells[attrs["id"]] = (date.fromisoformat(attrs["data-date"]), int(attrs["data-level"]))
        if tag == "tool-tip":
            self.current = attrs.get("for")

    def handle_data(self, data):
        if self.current:
            self.labels[self.current] = self.labels.get(self.current, "") + data

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.current = None


def parse_days(html):
    grid = Calendar()
    grid.feed(html)
    grid.close()
    days = []
    for key, (day, level) in grid.cells.items():
        match = re.match(r"(No|[\d,]+) contributions? on ", grid.labels.get(key, "").strip())
        if not match:
            raise ValueError(f"Missing contribution count for {day}")
        count = 0 if match[1] == "No" else int(match[1].replace(",", ""))
        if not 0 <= level <= 4 or bool(count) != bool(level):
            raise ValueError(f"Unexpected activity level for {day}")
        days.append(Day(day, count, level))
    days.sort(key=lambda day: day.date)
    if not 365 <= len(days) <= 372 or days[0].date.weekday() != 6:
        raise ValueError("Expected an annual GitHub grid starting on Sunday")
    if any(d.date != days[0].date + timedelta(days=i) for i, d in enumerate(days)):
        raise ValueError("Missing or duplicate calendar date")
    heading = re.search(r">\s*([\d,]+)\s+contributions?\s+in the last year", html)
    if not heading or int(heading[1].replace(",", "")) != sum(d.count for d in days):
        raise ValueError("Calendar totals disagree with the public profile")
    return days


def label(x, y, text, size=16, color=MUTED, anchor="start", weight=400):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{text}</text>')


def panel(title, description, height, elements):
    return '\n'.join([
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="1040" height="{height}" viewBox="0 0 1040 {height}" role="img" '
        'aria-labelledby="title desc" font-family="Arial, Liberation Sans, sans-serif">',
        f'<title id="title">{title}</title><desc id="desc">{description}</desc>',
        f'<rect x="1" y="1" width="1038" height="{height-2}" rx="18" fill="{PANEL_BG}" stroke="{PANEL_BORDER}" stroke-width="2"/>',
        *elements, '</svg>', ''
    ])


def period(days):
    return f'{days[0].date:%d %b %Y} – {days[-1].date:%d %b %Y}'


def longest_streak(days):
    best = run = 0
    for d in days:
        run = run + 1 if d.count else 0
        best = max(best, run)
    return best


def stats(days, repos):
    total = sum(d.count for d in days)
    active = sum(d.count > 0 for d in days)
    streak = longest_streak(days)
    items = [
        '<defs>'
        '<linearGradient id="bar" x2="0" y2="1"><stop stop-color="#6ee7b7"/><stop offset="1" stop-color="#047857"/></linearGradient>'
        '<linearGradient id="topGlow" x2="1" y2="0"><stop stop-color="#10b981" stop-opacity=".1"/><stop offset=".5" stop-color="#34d399" stop-opacity=".85"/><stop offset="1" stop-color="#10b981" stop-opacity=".1"/></linearGradient>'
        '</defs>',
        '<rect x="40" y="1" width="960" height="2" fill="url(#topGlow)"/>',
    ]
    metrics = [
        (40, repos, 'Public repositories'),
        (294, total, 'Contributions'),
        (554, active, 'Active days'),
        (814, streak, 'Longest streak (days)'),
    ]
    for x, amount, title in metrics:
        items += [label(x, 66, f'{amount:,}', 42, WHITE, weight=700), label(x, 96, title, 18)]
    items += [
        '<path d="M260 30v70M520 30v70M780 30v70M40 123H1000" stroke="#1b4635" stroke-width="1.5"/>',
        label(42, 162, 'Weekly contributions', 22, EMERALD, weight=700),
        label(1000, 162, period(days), 17, MUTED, 'end'),
    ]
    weeks = [days[i:i+7] for i in range(0, len(days), 7)]
    values = [sum(d.count for d in week) for week in weeks]
    top = max(2, math.ceil(max(values) / 2) * 2)
    for tick in (0, top // 2, top):
        y = 303 - tick * 108 / top
        items += [label(55, y + 5, tick, 15, MUTED, 'end'),
                  f'<path d="M70 {y}H1000" stroke="{GRID_LINE}"/>']
    for i, (week, value) in enumerate(zip(weeks, values)):
        x = round(70 + (i + .5) * 930 / len(weeks))
        height = round(108 * value / top, 1)
        if value:
            items.append(f'<rect x="{x-6}" y="{303-height}" width="12" height="{height}" rx="2.5" fill="url(#bar)"/>')
        else:
            items.append(f'<path d="M{x-5} 302h10" stroke="#1f5940" stroke-width="2"/>')
        if i % 8 == 0:
            items.append(label(x, 332, f'{week[0].date:%b %d}', 15, MUTED, 'middle'))
    return panel("GitHub activity", f"{repos} public repositories. {total} contributions on {active} days, longest streak {streak} days, {period(days)}.", 355, items)


def calendar_3d(days):
    """Project week and weekday axes into the page and draw back to front."""
    items = [label(38, 44, "Contribution calendar", 22, EMERALD, weight=700),
             label(1001, 44, period(days), 17, MUTED, "end")]
    columns = (len(days) + 6) // 7
    step = 850 / columns
    peak = max(d.count for d in days)
    # Each column's front-left and front-right faces, then its top.
    for i in sorted(range(len(days)), key=lambda i: (i % 7) * 5 - i // 7):
        week, weekday = divmod(i, 7)
        d = days[i]
        x = round(152 + week * step, 2) - weekday * 15
        y = 240 - week * 2 + weekday * 10
        height = round(78 * math.sqrt(d.count / peak)) if d.count else 0
        color = COLORS[d.level]
        items.append(f'<g transform="translate({x} {y-height})" fill="{color}">')
        if height:
            items += [
                f'<path d="M-13 9l14 -2v{height}l-14 2Z" fill-opacity=".76"/>',
                f'<path d="M1 7l13 -9v{height}l-13 9Z" fill-opacity=".42"/>',
                f'<path d="M1 7v{height}" stroke="{color}" stroke-opacity=".9"/>',
            ]
        items.append('<path d="M0 0l14 -2 -13 9 -14 2Z"/></g>')
    for i in range(0, columns, 8):
        items.append(label(round(59 + i * step), 331-i*2, f'{days[7*i].date:%b}', 16, MUTED, "middle"))
    items.append(label(1000, 332, f"Peak · {peak} in one day", 17, WHITE, "end"))
    return panel("3D contribution calendar", f"One column per day. Taller columns show more contributions. {period(days)}.", 355, items)


def route(days):
    """Traverse occupied columns left to right, entering each at the nearer end."""
    row = 3
    points = [(-2, 3)]
    for week in range((len(days) + 6) // 7):
        rows = [r for r, d in enumerate(days[7*week:7*week+7]) if d.count]
        if not rows:
            continue
        if abs(row - rows[-1]) < abs(row - rows[0]):
            rows.reverse()
        # Turn in the gap before approaching the first occupied row.
        if week - points[-1][0] > 1 and row != rows[0]:
            points.extend([(week - 1, row), (week - 1, rows[0])])
            row = rows[0]
        points.append((week, row))
        for r in rows:
            if r != row:
                points.append((week, r))
                row = r
    points.append((65, row))
    return points


def snake(days):
    points = route(days)
    # Move at constant speed. Record the first crossing of each cell.
    hits = {}
    length = 0
    for (x, y), (a, b) in zip(points, points[1:]):
        for offset in range(1, abs(a-x) + abs(b-y) + 1):
            length += 1
            row = y + (offset if b > y else -offset) if y != b else y
            col = x + offset if a != x else x
            hits.setdefault((col, row), length)
    pitch = 18
    left = (1040 - ((len(days)-1)//7) * pitch) // 2
    path = 'M' + ' '.join(f'{left+pitch*x},{76+pitch*y}' for x, y in points)
    seconds = round(length * .14, 2)
    items = [label(38, 44, "Contribution snake", 22, EMERALD, weight=700),
             label(846, 42, 'Less', 16, MUTED, 'end'), label(966, 42, 'More', 16)]
    for i, color in enumerate(COLORS):
        items.append(f'<rect x="{860+i*20}" y="29" width="14" height="14" rx="3" fill="{color}"/>')
    for i, d in enumerate(days):
        col, row = divmod(i, 7)
        x, y = left + pitch*col - 7, 69 + pitch*row
        box = f'<rect x="{x}" y="{y}" width="14" height="14" rx="3"'
        items.append(f'{box} fill="{COLORS[0]}"/>')
        if d.count:
            t = hits[col, row] / length
            items.append(f'{box} fill="{COLORS[d.level]}"><animate attributeName="opacity" '
                         f'values="1;1;0;0;1" keyTimes="0;{t-.001:.5f};{t:.5f};.97;1" '
                         f'calcMode="linear" dur="{seconds}s" repeatCount="indefinite"/></rect>')
    items.append(f'<defs><path id="route" d="{path}"/></defs>')
    for i in range(9, -1, -1):
        size = 17 - i * .8
        items.append(f'<g visibility="hidden"><set attributeName="visibility" to="visible" begin="{i*.14:.2f}s"/>'
                     f'<animateMotion begin="{i*.14:.2f}s" dur="{seconds}s" '
                     'rotate="auto" repeatCount="indefinite"><mpath xlink:href="#route"/></animateMotion>'
                     f'<rect x="{-size/2}" y="{-size/2}" width="{size}" height="{size}" rx="4" '
                     f'fill="{WHITE if not i else (MINT if i < 3 else EMERALD)}" opacity="{1-i*.085:.2f}"/>')
        if i == 0:
            items.append('<path d="M4 -5v3M4 2v3" stroke="#031a12" stroke-width="3"/>')
        items.append('</g>')
    return panel("Animated contribution snake", f"Following days with contributions, {period(days)}.", 219, items)


def render(html, profile):
    days = parse_days(html)
    if profile['login'] != USER or not isinstance(profile['public_repos'], int):
        raise ValueError("Unexpected GitHub account data")
    files = {'stats.svg': stats(days, profile['public_repos']),
             'calendar.svg': calendar_3d(days), 'snake.svg': snake(days)}
    for svg in files.values():
        ElementTree.fromstring(svg)
    OUTPUT.mkdir(exist_ok=True, parents=True)
    for filename, svg in files.items():
        (OUTPUT / filename).write_text(svg, encoding='utf-8')


def fetch(url):
    request = Request(url, headers={'User-Agent': f'{USER}-profile', 'Accept-Language': 'en-US'})
    with urlopen(request, timeout=30) as response:
        return response.read().decode('utf-8')


if __name__ == "__main__":
    render(fetch(f'https://github.com/users/{USER}/contributions'),
           json.loads(fetch(f'https://api.github.com/users/{USER}')))
