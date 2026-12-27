"""Draws the contribution landscape used in README.md.

Each week of the calendar becomes a hill. A hill is one block tall for every
activity level its seven days add up to, so the skyline is real data. The day
by day calendar sits underneath, and the mascot walks along the top.

Usage:
    GITHUB_TOKEN=... python scripts/contribution_scene.py <login> [--force]
    python scripts/contribution_scene.py --input calendar.json

Standard library only. Writes assets/profile/contributions.svg.
With a login, the file is left alone unless there is new activity or the
drawing is a week old. --force redraws regardless.
"""

import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.request

OUT = pathlib.Path(__file__).resolve().parent.parent / "assets" / "profile"

FILE = "contributions.svg"
W, H = 880, 292
PITCH, CELL = 15, 12
LEFT = (W - 53 * PITCH + (PITCH - CELL)) / 2
GROUND = 152          # y of the soil line
GRID_TOP = 176        # y of the first calendar row
PX = 3                # size of one mascot pixel
STEP_TIME = 0.42      # seconds the mascot spends on one week
MAX_AGE = 7           # days before a quiet calendar is redrawn anyway
REST = 7              # seconds the mascot sits down at each end

COLOURS = dict(sky="#24D1FC", cloud="#F8F8FB", cloud2="#DAE4F8", hill="#55434D", hilltop="#838284",
               soil="#F8F8FB", label="#55434D",
               levels=["#E4E2EC", "#A5E8FB", "#4CCBEE", "#1690BA", "#0A5372"])

# The mascot: a cat with sunglasses and headphones, drawn one character per pixel.
SPRITE = dict(o="#32242C", f="#EDB08F", l="#FBE3D3", k="#C07E62", r="#D98C8C",
              g="#1F141B", w="#8FE6FB", c="#C24F5C", n="#FFFFFF")
HEAD = [
    "...o..ccccc..o...",
    "..ofoc.....cofo..",
    "..ofrooooooorfo..",
    "..offffkfkffffo..",
    ".cofffffffffffoc.",
    "ccoggwggggwgggocc",
    "ccogwgggfgwgggocc",
    "ccofgggfffgggfocc",
    ".cofffllrllfffoc.",
    "..offlklklklffo..",
    "...ofllklkllfo...",
    "....ooooooooo....",
]
BODY = [
    "..ooooooooo..",
    ".offkffkffffo",
    "offfkffkffffo",
    "offfffffffffo",
    "offflllllfffo",
]
LEGS_WIDE = ["ofloooooofloo", "olo......olo.", "ooo......ooo."]
LEGS_CLOSE = [".oflooooflo..", "..olo..olo...", "..ooo..ooo..."]
TAIL_UP = [".oo..", "ofo..", "ofo..", "ofo..", ".ofo.", "..ofo"]
TAIL_BACK = ["oo...", "ofo..", ".ofo.", ".ofo.", ".offo", "..ooo"]
CHEST = [
    "..offlllffo..",
    "..offlllffo..",
    ".oflolllolfo.",
    ".ooooooooooo.",
]
CURL = ["..oo", ".ofo", "ofo.", "oo.."]
CURL_OUT = ["....", ".ooo", "offo", "ooo."]
NOTE = ["..nnn", "..n.n", "..n.n", "nnn..", "nnn.."]


def layer(width, height, *parts):
    """Stack small drawings on one canvas, later ones on top."""
    grid = [["."] * width for _ in range(height)]
    for rows, x, y in parts:
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch != ".":
                    grid[y + j][x + i] = ch
    return ["".join(row) for row in grid]


STRIDE = layer(25, 18, (TAIL_UP, 0, 4), (BODY, 2, 10), (LEGS_WIDE, 2, 15), (HEAD, 8, 1))
PASS = layer(25, 18, (TAIL_BACK, 0, 5), (BODY, 2, 10), (LEGS_CLOSE, 2, 15), (HEAD, 8, 0))
SIT = layer(25, 16, (CURL, 17, 11), (CHEST, 6, 12), (HEAD, 4, 0))
NOD = layer(25, 16, (CURL_OUT, 17, 12), (CHEST, 6, 12), (HEAD, 4, 1), (NOTE, 20, 0))
FEET = 12.5 * PX      # horizontal middle of the sprite

CLOUDS = [
    ["......####......", "...########.....", ".############...", "##############.#", "..############.."],
    ["....###.....", "..#######...", "###########.", ".##########."],
]
FONT = {
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "J": "001001001101010",
    "L": "100100100100111", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "R": "110101110101101", "S": "011100010001110", "T": "111010010010010", "U": "101101101101011",
    "V": "101101101101010", "Y": "101101010010010",
    "M": "1000111011101011000110001",
}


def fetch(login, token):
    query = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date weekday contributionCount contributionLevel}}}}}}"""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme"})
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors") or not body.get("data", {}).get("user"):
        sys.exit(f"GitHub API error: {body.get('errors') or 'user not found'}")
    cal = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    names = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    days = [dict(date=d["date"], level=names.index(d["contributionLevel"]))
            for w in cal["weeks"] for d in w["contributionDays"]]
    return dict(total=cal["totalContributions"], days=days)


def active(days):
    return {d["date"]: d["level"] for d in days if d["level"]}


def up_to_date(cal, today):
    """True when the saved drawing already shows everything worth showing."""
    path = OUT / FILE
    match = path.exists() and re.search(r'data-through="([^"]*)" data-active="([^"]*)"', path.read_text(encoding="utf-8"))
    if not match:
        return False
    through, packed = match.groups()
    if (today - dt.date.fromisoformat(through)).days >= MAX_AGE:
        return False
    start = min(d["date"] for d in cal["days"])
    drawn = {k: int(v) for k, v in (e.split(":") for e in packed.split())}
    # Old days sliding out of the one year window are not news.
    return {k: v for k, v in drawn.items() if k >= start} == active(cal["days"])


def n(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def pixels(rows, colours, px):
    """Turn rows of characters into one path per colour, merging runs."""
    paths = {}
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            c, start = row[x], x
            while x < len(row) and row[x] == c:
                x += 1
            if c in colours:
                paths.setdefault(c, []).append(f"M{n(start*px)} {n(y*px)}h{n((x-start)*px)}v{n(px)}h-{n((x-start)*px)}z")
    return "".join(f'<path fill="{colours[c]}" d="{"".join(p)}"/>' for c, p in paths.items())


def pixel_text(text, x, y, px, fill):
    d = []
    for ch in text:
        bits = FONT[ch]
        width = len(bits) // 5
        for i, b in enumerate(bits):
            if b == "1":
                d.append(f"M{n(x + i % width * px)} {n(y + i // width * px)}h{n(px)}v{n(px)}h-{n(px)}z")
        x += (width + 1) * px
    return f'<path fill="{fill}" d="{"".join(d)}"/>'


def walk(tops):
    """Keyframes for the mascot: there and back again, with a rest at each end."""
    last = len(tops) - 1
    # The mascot is a few weeks wide, so it stands on the tallest one under it.
    stand = [min(tops[max(0, i - 1):i + 2]) for i in range(last + 1)]
    lo, hi = 1, last - 1

    def at(i):
        return LEFT + i * PITCH + CELL / 2, stand[i]

    total = 2 * REST + 2 * (hi - lo) * STEP_TIME
    move = []

    def leg(order, t):
        for a, b in zip(order, order[1:]):
            (xa, ya), (xb, yb) = at(a), at(b)
            move.append((t, xa, ya))
            if ya != yb:
                hop = min(ya, yb) - 5
                move.append((t + STEP_TIME * 0.5, (xa + xb) / 2, hop))
            t += STEP_TIME
        return t

    move.append((0, *at(hi)))
    t = leg(list(range(hi, lo - 1, -1)), REST)
    move.append((t, *at(lo)))
    t += REST
    leg(list(range(lo, hi + 1)), t)
    move.append((total, *at(hi)))

    kept = []
    for i, k in enumerate(move):      # drop points in the middle of a flat stretch
        if 0 < i < len(move) - 1 and move[i-1][2] == k[2] == move[i+1][2] \
                and abs((move[i+1][1] - k[1]) * (k[0] - move[i-1][0]) - (k[1] - move[i-1][1]) * (move[i+1][0] - k[0])) < 1e-6:
            continue
        kept.append(k)
    frames = "".join(f"{100*t/total:.3f}%{{transform:translate({n(x)}px,{n(y)}px)}}" for t, x, y in kept)
    a, b = 100 * REST / total, 50.0
    c = 50 + a
    return total, frames, at(hi), (a, b, c)


def scene(cal):
    t = COLOURS
    days = cal["days"]
    first = dt.date.fromisoformat(days[0]["date"])
    first -= dt.timedelta(days=(first.weekday() + 1) % 7)       # weeks start on Sunday
    weeks = {}
    for d in days:
        date = dt.date.fromisoformat(d["date"])
        weeks.setdefault((date - first).days // 7, []).append(((date - first).days % 7, d["level"], date))
    count = max(weeks) + 1
    sums = [sum(l for _, l, _ in weeks.get(w, [])) for w in range(count)]
    block = min(6, 78 / max(1, max(sums)))
    tops = [GROUND - 6 - s * block for s in sums]
    total, frames, (hx, hy), (a, b, c) = walk(tops)

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t" '
         f'data-through="{days[-1]["date"]}" data-active="{" ".join(f"{k}:{v}" for k, v in sorted(active(days).items()))}">']
    label = "GitHub contributions over the last year, drawn as a row of hills with a pixel cat in sunglasses and headphones walking on top"
    if cal.get("total"):
        label += f". {cal['total']} contributions in total"
    o.append(f'<title id="t">{label}</title>')
    o.append(f"""<style>
.m{{transform:translate({n(hx)}px,{n(hy)}px);animation:walk {n(total)}s linear infinite}}
.f{{animation:face {n(total)}s step-end infinite}}
.go{{opacity:0;animation:go {n(total)}s step-end infinite}}
.sit{{animation:sit {n(total)}s step-end infinite}}
.s1{{animation:s1 .42s step-end infinite}}.s2{{opacity:0;animation:s2 .42s step-end infinite}}
.w1{{animation:s1 .9s step-end infinite}}.w2{{opacity:0;animation:s2 .9s step-end infinite}}
.c{{animation:drift 26s ease-in-out infinite alternate}}
@keyframes walk{{{frames}}}
@keyframes face{{0%{{transform:none}}{a:.3f}%{{transform:scaleX(-1)}}{b:.3f}%{{transform:none}}}}
@keyframes go{{0%{{opacity:0}}{a:.3f}%{{opacity:1}}{b:.3f}%{{opacity:0}}{c:.3f}%{{opacity:1}}}}
@keyframes sit{{0%{{opacity:1}}{a:.3f}%{{opacity:0}}{b:.3f}%{{opacity:1}}{c:.3f}%{{opacity:0}}}}
@keyframes s1{{0%{{opacity:1}}50%{{opacity:0}}}}
@keyframes s2{{0%{{opacity:0}}50%{{opacity:1}}}}
@keyframes drift{{to{{transform:translateX(28px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>""")
    o.append(f'<clipPath id="r"><rect width="{W}" height="{H}" rx="10"/></clipPath><g clip-path="url(#r)">')
    o.append(f'<path fill="{t["sky"]}" d="M0 0h{W}v{GROUND}H0z"/>')
    for i, (x, y, k, px) in enumerate([(96, 26, 0, 5), (398, 18, 1, 4), (640, 40, 0, 4)]):
        under = pixels(CLOUDS[k], {"#": t["cloud2"]}, px)
        top = pixels(CLOUDS[k][:-1], {"#": t["cloud"]}, px)
        o.append(f'<g transform="translate({x} {y})"><g class="c" style="animation-delay:-{i*9}s">{under}{top}</g></g>')

    # hills, one column per week
    end = LEFT + count * PITCH - (PITCH - CELL)
    d, top = [f"M0 {GROUND}V{GROUND-6}H{n(LEFT)}"], []
    for w, y in enumerate(tops):
        x = LEFT + w * PITCH
        d.append(f"V{n(y)}H{n(x + PITCH if w < count - 1 else end)}")
        top.append(f"M{n(x)} {n(y)}h{PITCH if w < count - 1 else CELL}v3H{n(x)}z")
    d.append(f"V{GROUND-6}H{W}V{GROUND}z")
    o.append(f'<path fill="{t["hill"]}" d="{"".join(d)}"/>')
    o.append(f'<path fill="{t["hilltop"]}" d="M0 {GROUND-6}h{n(LEFT)}v3H0zM{n(end)} {GROUND-6}H{W}v3H{n(end)}z{"".join(top)}"/>')
    o.append(f'<path fill="{t["soil"]}" d="M0 {GROUND}h{W}v{H-GROUND}H0z"/>')

    # calendar
    by_level = {}
    for w, items in weeks.items():
        for wd, lvl, _ in items:
            by_level.setdefault(lvl, []).append(f"M{n(LEFT + w*PITCH)} {GRID_TOP + wd*PITCH}h{CELL}v{CELL}h-{CELL}z")
    for lvl, p in sorted(by_level.items()):
        o.append(f'<path fill="{t["levels"][lvl]}" d="{"".join(p)}"/>')
    starts = [w for w in range(count) if w == 0 or
              (first + dt.timedelta(days=7 * w)).month != (first + dt.timedelta(days=7 * (w - 1))).month]
    for w, after in zip(starts, starts[1:] + [count + 1]):
        if after - w >= 3:            # skip a month that has no room for its label
            name = (first + dt.timedelta(days=7 * w)).strftime("%b").upper()
            o.append(pixel_text(name, LEFT + w * PITCH, GROUND + 8, 2, t["label"]))

    def frame(rows, cls):
        return f'<g class="{cls}" transform="translate({n(-FEET)} {-len(rows)*PX})">{pixels(rows, SPRITE, PX)}</g>'
    o.append('<g class="m"><g class="f">'
             f'<g class="sit">{frame(SIT, "w1")}{frame(NOD, "w2")}</g>'
             f'<g class="go">{frame(STRIDE, "s1")}{frame(PASS, "s2")}</g>'
             '</g></g></g></svg>')
    return "".join(o)


def main():
    args = [a for a in sys.argv[1:] if a != "--force"]
    if len(args) == 2 and args[0] == "--input":
        cal = json.loads(pathlib.Path(args[1]).read_text())
    elif len(args) == 1 and os.environ.get("GITHUB_TOKEN"):
        cal = fetch(args[0], os.environ["GITHUB_TOKEN"])
        last = dt.date.fromisoformat(cal["days"][-1]["date"])
        if "--force" not in sys.argv and up_to_date(cal, last):
            print("No new activity, nothing to redraw.")
            return
    else:
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / FILE).write_text(scene(cal), encoding="utf-8")


if __name__ == "__main__":
    main()
