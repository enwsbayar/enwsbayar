"""Draws the README as a pixel apartment block in Ankara, one SVG per clickable room.

The weather, the sky and the TV are live. Everything else is a room about one project."""
import base64
import json
import os
import random
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html import escape
from urllib.request import Request, urlopen

USER = "enwsbayar"
BIO = "Junior Software Developer"  # the line under my name
TZ = timezone(timedelta(hours=3))  # Türkiye has no DST
TOOLS = [("godotengine", "#4a7fc1"), ("unity", "#4d443c"), ("blender", "#d98324"), ("aseprite", "#6d5a8c"),
         ("git", "#e2553b"), ("docker", "#4a7fc1"), ("claude", "#c96a4b"), ("ollama", "#4d443c")]
INK, PAPER, PAPER2, RED, BLUE, YELLOW = "#221a14", "#f6efdf", "#ede2c8", "#e2553b", "#4a7fc1", "#f2c14e"  # bayo.studio
# Six people from Kenney's RPG Urban Pack (CC0): columns left, front, back, right; three walk frames each
with open("people.png", "rb") as f:
    PEOPLE = base64.b64encode(f.read()).decode()
LEFT, FRONT, BACK, RIGHT = range(4)
QUERY = """query($u:String!){user(login:$u){
  contributionsCollection{contributionYears contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}
  pullRequests(first:30,orderBy:{field:CREATED_AT,direction:DESC}){nodes{title state createdAt repository{name isPrivate}}}
  repositories(first:10,privacy:PUBLIC,ownerAffiliations:OWNER,isFork:false,orderBy:{field:PUSHED_AT,direction:DESC}){nodes{...R}}
  repositoriesContributedTo(first:10,privacy:PUBLIC,contributionTypes:COMMIT,orderBy:{field:PUSHED_AT,direction:DESC}){nodes{...R}}
}} fragment R on Repository{name defaultBranchRef{target{... on Commit{history(first:100){nodes{messageHeadline committedDate author{user{login}}}}}}}}"""


def get(url, body=None, headers=None):
    with urlopen(Request(url, body, {"User-Agent": "readme-house", **(headers or {})}), timeout=30) as r:
        return r.read()


def graphql(query):
    res = json.loads(get("https://api.github.com/graphql", json.dumps({"query": query, "variables": {"u": USER}}).encode(),
                         {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}))
    if "errors" in res:
        raise SystemExit(res["errors"])
    return res["data"]["user"]


def streaks(counts):
    """(current, longest) run of days with a contribution. Today does not break a run before it is over."""
    run = longest = 0
    for i, n in enumerate(counts):
        run = run + 1 if n else run if i == len(counts) - 1 else 0
        longest = max(longest, run)
    return run, longest


assert streaks([1, 1, 1, 0, 1, 1, 0]) == (2, 3) and streaks([1, 0, 0]) == (0, 1)


def fetch():
    u = graphql(QUERY)
    commits = [(c["committedDate"], c["messageHeadline"], r["name"])
               for r in u["repositories"]["nodes"] + u["repositoriesContributedTo"]["nodes"]
               if r["defaultBranchRef"] and r["name"] != USER
               for c in r["defaultBranchRef"]["target"]["history"]["nodes"]
               if (c["author"]["user"] or {}).get("login") == USER and not c["messageHeadline"].startswith("Merge ")]
    cal = u["contributionsCollection"]["contributionCalendar"]
    # GitHub answers one year at a time, so all-time numbers need every year
    years = graphql("query($u:String!){user(login:$u){" + " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z"){{contributionCalendar{{weeks{{contributionDays{{date contributionCount}}}}}}}}'
        for y in u["contributionsCollection"]["contributionYears"]) + "}}")
    last = cal["weeks"][-1]["contributionDays"][-1]["date"]
    ever = {day["date"]: day["contributionCount"] for y in years.values() for wk in y["contributionCalendar"]["weeks"] for day in wk["contributionDays"] if day["date"] <= last}
    counts = [ever[k] for k in sorted(ever)]
    w = json.loads(get("https://api.open-meteo.com/v1/forecast?latitude=39.93&longitude=32.86"
                       "&current=temperature_2m,weather_code,wind_speed_10m&daily=sunrise,sunset"
                       "&timezone=Europe%2FIstanbul&forecast_days=1"))
    font = "https://cdn.jsdelivr.net/npm/@fontsource/%s-normal.woff2"
    return {
        "now": datetime.now(TZ),
        "commits": sorted(set(commits), reverse=True)[:3],
        "prs": [(p["createdAt"], p["title"], f'{p["repository"]["name"]} {p["state"].lower()}')
                for p in u["pullRequests"]["nodes"] if not p["repository"]["isPrivate"]][:3],
        "total": cal["totalContributions"], "weeks": [wk["contributionDays"] for wk in cal["weeks"]],
        "ever": sum(counts), "best": max(counts), "streak": streaks(counts),
        "days": [d["contributionCount"] for wk in cal["weeks"] for d in wk["contributionDays"]][-30:],
        "temp": round(w["current"]["temperature_2m"]), "code": w["current"]["weather_code"],
        "wind": round(w["current"]["wind_speed_10m"]),
        "sun": [datetime.fromisoformat(w["daily"][k][0]).replace(tzinfo=TZ) for k in ("sunrise", "sunset")],
        "fonts": [base64.b64encode(get(font % f)).decode() for f in ("pixelify-sans/files/pixelify-sans-latin-500", "pixelify-sans/files/pixelify-sans-latin-ext-500",
                                                                              "pixelify-sans/files/pixelify-sans-latin-600", "jersey-10/files/jersey-10-latin-400")],
        "icons": [re.search(r' d="([^"]+)"', get(f"https://cdn.simpleicons.org/{s}").decode())[1] for s, _ in TOOLS],
    }


def sky_kind(code):
    if code >= 95: return "storm"
    if code in (71, 73, 75, 77, 85, 86): return "snow"
    if code >= 51: return "rain"
    if code in (45, 48): return "fog"
    return "overcast" if code == 3 else "partly cloudy" if code in (1, 2) else "clear"


def ago(iso, now):
    h = int((now - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds() // 3600)
    return "just now" if h < 1 else f"{h}h ago" if h < 24 else f"{h // 24}d ago"


def cut(s, n):
    return escape(s if len(s) <= n else s[:n - 1].rstrip() + "…")


def r(x, y, w, h, c, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}" {extra}/>'


def t(x, y, s, cls="hi", size=16, extra=""):
    return f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" {extra}>{s}</text>'


def phase_of(d):
    if min(abs((d["now"] - s).total_seconds()) for s in d["sun"]) < 2700:
        return "dusk"
    return "day" if d["sun"][0] < d["now"] < d["sun"][1] else "night"


def is_grey(kind):
    return kind in ("overcast", "rain", "snow", "storm", "fog")


def sky(d, phase, kind, x0, y0, w, h, horizon, rnd):
    """Colour bands, then stars and moon or the sun, then clouds."""
    grey = is_grey(kind)
    bands = {("night", 0): ("#0a1029", "#121b40", "#1e2b59", "#33416f"), ("night", 1): ("#151a28", "#1d2433", "#283041", "#363f51"),
             ("dusk", 0): ("#46427c", "#94527f", "#de735f", "#f8b56c"), ("dusk", 1): ("#4a4a62", "#675d74", "#8b7480", "#ad908a"),
             ("day", 0): ("#4a9bd4", "#6db3e0", "#97cbe9", "#c4e3ef"), ("day", 1): ("#8796a3", "#9aa8b3", "#afbac3", "#c5cdd3")}[phase, grey]
    o = [r(x0, y0 + i * h // 4, w, h // 4 + 1, c) for i, c in enumerate(bands)]
    if phase == "night" and not grey:
        o += [r(rnd.randint(x0 + 2, x0 + w - 2), rnd.randint(y0 + 2, y0 + horizon), 1, 1, "#fff", f'class="star" style="animation-delay:-{i % 5}s"') for i in range(w // 5)]
        mx = x0 + w - 74
        o += [r(mx, y0 + 10, 12, 16, "#f4efd6"), r(mx - 2, y0 + 12, 16, 12, "#f4efd6"), r(mx + 2, y0 + 14, 3, 3, "#d8d0ae"), r(mx + 8, y0 + 19, 2, 2, "#d8d0ae")]
    elif not grey:
        rise, sset = d["sun"]
        p = min(max((d["now"] - rise) / (sset - rise), 0), 1)
        x, y = round(x0 + 6 + p * (w - 28)), round(y0 + horizon + 2 - 4 * horizon * .8 * p * (1 - p))
        o += [r(x + 2, y, 12, 16, "#fff3b8"), r(x, y + 2, 16, 12, "#fff3b8")]
    return "".join(o)


def clouds(phase, kind, x0, y0, w):
    if kind == "clear":
        return ""
    grey = is_grey(kind)
    c = {"night": "#3c4559", "dusk": "#7d6c7c", "day": "#74818d"}[phase] if grey else {"night": "#4a5570", "dusk": "#c98a8a", "day": "#f3f7f9"}[phase]
    n = (6 if grey else 3) * w // 160
    return "".join(f'<g class="cloud" style="--w:{x0 + w + 4}px;animation-duration:{(70 + i % 6 * 14) * w // 160}s;animation-delay:-{i * 23 + 9}s">'
                   f'<path d="M0 {y0 + 10 + i * 13 % 30}v-4h6v-4h8v-4h14v4h10v4h8v4z" fill="{c}" opacity=".9"/></g>' for i in range(n))


def falling(kind, x0, y0, w, h, rnd):
    """Rain or snow. Two stacked copies scroll by one height, so the loop has no seam."""
    if kind in ("rain", "storm"):
        layers = [(1, 6, .6, w * h // 250, "#b9d4e8")]
    elif kind == "snow":
        layers = [(1, 1, 11, w * h // 350, "#fff"), (2, 2, 7, w * h // 700, "#fff")]
    else:
        return ""
    o = ""
    for fw, fh, dur, n, c in layers:
        pts = [(rnd.randint(x0, x0 + w - fw), rnd.randint(0, h - 1)) for _ in range(n)]
        o += (f'<g class="fall" style="--h:{h}px;animation-duration:{dur * h / 108:.2f}s">'
              + "".join(r(x, y + dy, fw, fh, c, 'opacity=".8"') for x, y in pts for dy in (y0, y0 - h)) + "</g>")
    return o


def window(d, phase, kind):
    """The view: x 18-178, y 20-128. Atakule, Anıtkabir and Kocatepe over the rooftops."""
    rnd = random.Random(6)  # same city every time
    far, mid, near, lit = {"night": ("#1a2340", "#141b33", "#0c1122", "#ffce6b"), "dusk": ("#6b4a6e", "#4b3558", "#2e2340", "#ffd98a"),
                           "day": ("#8fa9b5", "#b08d79", "#7a5f58", "#5d4a4a")}[phase]
    o = [sky(d, phase, kind, 18, 20, 160, 108, 52, rnd)]
    # rooftops, then landmarks
    o.append(f'<path d="M18 98h20v-3h26v-3h34v4h30v-5h28v4h22v33h-160z" fill="{far}"/>')
    snow = kind == "snow"
    white = "#e9eef2" if phase == "day" else "#a9b4c9"
    def block(x, y, w, h, c):
        o.append(r(x, y, w, h, c))
        if snow: o.append(r(x, y, w, 2, white))
    block(52, 50, 6, 64, mid)  # Atakule
    for x, y, w, h in ((47, 48, 16, 3), (44, 42, 22, 6), (47, 38, 16, 4), (50, 34, 10, 4), (54, 23, 2, 11)):
        o.append(r(x, y, w, h, mid))
    o.append(r(45, 44, 20, 2, lit))
    if snow: o.append(r(50, 33, 10, 2, white))
    block(103, 82, 32, 4, mid)  # Anıtkabir
    o += [r(104 + i * 5, 86, 3, 12, mid) for i in range(6)] + [r(101, 98, 36, 8, mid)]
    for x in (141, 172):  # Kocatepe
        o += [r(x, 60, 2, 46, mid), r(x - 1, 72, 4, 2, mid), r(x - 1, 84, 4, 2, mid)]
    for x, y, w in ((156, 72, 3), (152, 75, 11), (149, 78, 17), (147, 82, 21), (145, 88, 25)):
        o.append(r(x, y, w, 106 - y, mid))
    if snow: o += [r(152, 75, 11, 2, white), r(149, 78, 3, 2, white), r(163, 78, 3, 2, white)]
    x = 18
    while x < 178:
        w, h = rnd.randint(13, 21), rnd.randint(14, 30)
        w = min(w, 178 - x)
        block(x, 128 - h, w, h, near)
        for wx in range(x + 3, x + w - 3, 4):
            for wy in range(128 - h + 5, 126, 5):
                if rnd.random() < .5:
                    o.append(r(wx, wy, 2, 2, lit, 'class="lamp" style="animation-delay:-%ds"' % rnd.randint(0, 40) if rnd.random() < .2 else ""))
        x += w
    o += [clouds(phase, kind, 18, 20, 160), falling(kind, 18, 20, 160, 108, rnd)]
    if kind == "fog":
        o += [r(-40, 56 + i * 12, 280, 9, "#d5dbe0" if phase == "day" else "#8b94a5", f'opacity=".45" class="fog" style="animation-delay:-{i * 3}s"') for i in range(6)]
    if kind == "storm":
        o.append('<g class="bolt">' + r(18, 20, 160, 108, "#dfe8ff", 'opacity=".5"') + '<path d="M84 20h6l-6 22h7l-15 30 5-23h-6z" fill="#fffbe0"/></g>')
    return "".join(o)


def channels(d, kind):
    def rows(title, items):
        o = t(226, 86, title, "head", 13)
        for i, (when, text, where) in enumerate(items):
            o += t(226, 103 + i * 25, cut(text, 23), "hi", 12) + t(226, 113 + i * 25, cut(where, 18) + ", " + ago(when, d["now"]), "lo", 10)
        return o
    top = max(max(d["days"]), 1)
    graph = t(226, 86, f'{d["total"]} in a year', "head", 13)
    for i, n in enumerate(d["days"]):
        h = max(round((n / top) ** .5 * 58), 1)  # square root, so one huge day does not flatten the rest
        graph += r(226 + i * 5, 154 - h, 4, h, RED if i == len(d["days"]) - 1 else PAPER)
    graph += t(226, 165, f"last 30 days, best {top}", "lo", 10)
    weather = t(226, 86, "Ankara", "head", 13) + t(225, 135, f'{d["temp"]}°', "hi", 52) + t(226, 160, f'{kind}, wind {d["wind"]} km/h', "lo", 12)
    out = [rows("Last commits", d["commits"]), graph, weather]
    if d["prs"]:
        out.insert(2, rows("Pull requests", d["prs"]))
    return out


def living_room(d):
    kind = sky_kind(d["code"])
    phase = phase_of(d)
    dark = phase != "day"
    wall, trim, floor, floor2 = (("#33474c", INK, "#5b3d31", "#4e332a") if dark
                                        else ("#a9bb98", PAPER, "#b07a4f", "#a06c44"))
    wood, wood2 = ("#8a5636", "#6b4029") if dark else ("#a3683f", "#855230")
    rnd = random.Random(3)
    o = [r(0, 0, 420, 184, wall)]
    o += [r(0, 178, 420, 6, trim), r(0, 184, 420, 56, floor)]
    o += [r(0, y, 420, 1, floor2) for y in (194, 206, 221)] + [r(rnd.randint(0, 418), y, 1, h, floor2) for y, h in ((184, 10), (194, 12), (206, 15), (221, 19)) for _ in range(6)]
    # window
    frame = "#d9cfb4" if dark else "#f4eedc"
    o += [r(12, 14, 172, 120, frame), f'<g clip-path="url(#win)">{window(d, phase, kind)}</g>', r(96, 20, 4, 108, frame),
          r(6, 134, 184, 6, frame), r(6, 140, 184, 2, "#0003")]
    for i, (a, b) in enumerate((("Ankara Uni.", "class of 2027"), ("HAVELSAN", "intern, 2026"), ("TEKNOFEST", "finalist, 2026"))):
        o += [r(12 + i * 60, 147, 56, 26, INK), r(14 + i * 60, 149, 52, 22, PAPER)] + [t(40 + i * 60, y, w, "title", q, f'text-anchor="middle" fill="{INK}"') for y, w, q in ((159, a, 9), (168, b, 7.5))]
    # shelf of tools
    o += [r(212, 48, 194, 4, wood), r(212, 52, 194, 2, wood2), r(222, 54, 4, 5, wood2), r(392, 54, 4, 5, wood2)]
    for i, ((_, c), path) in enumerate(zip(TOOLS, d["icons"])):
        x = 215 + i * 24
        o += [r(x, 20, 20, 28, "#23272b"), r(x + 2, 18, 16, 2, "#23272b"), r(x + 2, 22, 16, 18, c),
              f'<path transform="translate({x + 4} 25) scale(.5)" d="{path}" fill="#fff" shape-rendering="auto"/>'] + [r(x + 4 + j * 4, 43, 2, 5, "#4a5157") for j in range(3)]
    # lamp
    o += [r(196, 92, 3, 122, "#1d2022"), r(188, 214, 19, 4, "#1d2022"),
          f'<path d="M190 70h15v5h3v6h3v11h-27v-11h3v-6h3z" fill="{"#ffd98a" if dark else "#d8b777"}"/>']
    # TV on its cabinet
    o += [r(210, 184, 198, 30, wood), r(210, 184, 198, 3, "#fff2"), r(210, 210, 198, 4, wood2), r(216, 214, 6, 8, wood2), r(396, 214, 6, 8, wood2),
          r(217, 190, 88, 17, wood2), r(313, 190, 88, 17, wood2), r(256, 197, 10, 2, "#e0b26a"), r(352, 197, 10, 2, "#e0b26a"),
          r(236, 178, 8, 6, "#16181a"), r(374, 178, 8, 6, "#16181a"),
          r(210, 62, 198, 119, INK), r(212, 64, 194, 115, RED), r(212, 175, 194, 4, "#a83a26"), r(217, 69, 172, 105, INK),
          r(220, 72, 166, 99, "#2d2620"), r(393, 74, 9, 9, "#f0dcae"), r(397, 74, 1, 5, "#1b1210"), r(393, 88, 9, 9, "#f0dcae"), r(397, 92, 4, 1, "#1b1210")]
    o += [r(393, 126 + i * 5, 9, 2, "#a83a26") for i in range(8)]
    chans = channels(d, kind)
    n = len(chans)
    o.append('<g clip-path="url(#tv)">')
    o += [f'<g class="ch{" on" if i == 0 else ""}" style="animation-delay:-{(n - i) % n * 6}s">{c}{t(382, 86, i + 1, "lo", 13, END)}</g>' for i, c in enumerate(chans)]
    o.append('<g class="noise">' + r(220, 72, 166, 99, "#59605e") + "".join(
        r(rnd.randint(218, 384), rnd.randint(72, 170), rnd.randint(2, 12), 1, rnd.choice(("#dfe5e2", "#0b0f0e", "#9aa29f"))) for _ in range(260)) + "</g>")
    o.append("</g>")
    today = d["days"][-1]
    # rug, beanbag and the square from Spare the Square
    o += [r(136, 224, 268, 10, "#b5482f"), r(142, 226, 256, 1, "#f0c987"), r(142, 231, 256, 1, "#f0c987"),
          r(142, 208, 40, 18, "#3f7f78"), r(146, 204, 32, 4, "#3f7f78"), r(138, 214, 48, 12, "#3f7f78"), r(138, 222, 48, 4, "#2f625d"),
          who(0, 146, 176)]
    if dark:  # dim the room, but not the window, the lamp or the screen
        o.append('<path d="M0 0h420v240h-420zM18 20v108h160v-108zM184 70v22h27v-22zM220 72v99h166v-99z" fill="#0a1024" opacity=".22"/>')
    for i in reversed(range(min(today, 5))):  # one viewer per contribution today, back row first
        o.append(who(i + 1, 104 - i * 23, 206, delay=i))
    o += [r(0, 0, 6, 240, WALL), r(414, 0, 6, 240, WALL), slab(420, 240), link_button(397, 3), t(391, 14, "My repositories", "title", 11, f'text-anchor="end" fill="{YELLOW}"')]
    chan_css = (f".ch{{opacity:0;animation:ch {n * 6}s step-end infinite}} .on{{opacity:1}} "
                f"@keyframes ch{{0%{{opacity:1}}{100 / n:.3f}%,100%{{opacity:0}}}}")
    return svg(d, 420, 246, f'{kind} in Ankara, {d["temp"]}°C, {today} contributions today', "".join(o), chan_css, ext=True)


WALL, SLAB, END = INK, "#4d4035", 'text-anchor="end"'


def slab(w, y):
    return r(0, y, w, 6, WALL) + r(0, y, w, 2, SLAB)


def px(x, y, art, pal, s=2):
    """Draws rows of characters as pixels. Anything not in the palette is see-through."""
    o = ""
    for j, row in enumerate(art):
        for m in re.finditer(r"(.)\1*", row):
            if m[1] in pal:
                o += r(x + m.start() * s, y + j * s, len(m[0]) * s, s, pal[m[1]])
    return o


CAT = ["..k........k....", ".kkk......kkk...", ".kpkk....kkpk...", ".kkkkkkkkkkkk...", ".kkkkkkkkkkkk...", ".kkyykkkkyykk...", ".kkykkkkkykkk...", ".kkkkkkpkkkkk...",
       "..kkkkkkkkkk....", "...kkkkkkkk.....", "..kkkkkkkkkk....", ".kkkkkkkkkkkk...", ".kkkkkkkkkkkk.kk", ".kkkkkkkkkkkkkk.", ".kkkkkkkkkkkkk..", "..kkk.kkkk.kkk.."]  # the cat from bayo.studio


HOUSE = ["bbbbmbbbbbmbbbbb", "mmmmmmmmmmmmmmmm", "bffffffbbffffffb", "bfyyyyfbbfyyyyfb", "mfyyyyfmmfyyyyfm", "bffffffbbffffffb", "bgpggpgbbgpggpgb", "mmmmmmmmmmmmmmmm",
         "bbffffffbbbbmbbb", "bbfddddfbffffffb", "mmfddddfmfyyyyfm", "bbfddddfbfyyyyfb", "bbfdddyfbffffffb", "mmfddddfmgpggpgm", "bbfddddfbbbmbbbb", "ssssssssssssssss"]
HOUSE_PAL = {"b": "#d98a5f", "m": "#c0714a", "f": PAPER, "y": YELLOW, "g": "#5a9e4b", "p": "#e98a8a", "d": BLUE, "s": "#8d8474"}


ARROW = ["..kkkkk", ".....kk", "....k.k", "...k..k", "..k...k", ".k.....", "k......"]


def link_button(x, y):
    """GitHub shows these images without hover, so an arrow says that the room is a link."""
    return r(x + 2, y + 2, 13, 13, INK) + '<g class="nudge">' + r(x - 1, y - 1, 15, 15, INK) + r(x, y, 13, 13, YELLOW) + px(x + 3, y + 3, ARROW, {"k": INK}, 1) + "</g>"


def who(person, x, y, facing=RIGHT, s=2, frame=0, cls="idle", delay=0, walk=False):
    """One 16x16 person, cropped a hair so the neighbour on the sheet never bleeds in."""
    return (f'<g class="{cls}" style="animation-delay:-{delay * .37:.2f}s"><svg x="{x + s / 4}" y="{y + s / 4}" width="{15.5 * s}" height="{15.75 * s}" viewBox=".25 .25 15.5 15.75">'
            f'<image x="{-16 * facing}" y="{-16 * (person * 3 + frame)}" width="64" height="288" class="{"walk" if walk else ""}" style="image-rendering:pixelated" href="data:image/png;base64,{PEOPLE}"/></svg></g>')


def room(d, left, wall, floor, title, line, sign, scene, ink=PAPER):
    """One 210x153 room with its name on the wall and a sign below that says where a click goes. `left` rooms carry the outer wall on the left."""
    a, b = (6, 207) if left else (3, 204)
    o = [r(0, 0, 210, 130, wall), r(0, 110, 210, 20, floor), r(0, 108, 210, 2, INK), t(a + 8, 21, title, "title", 18, f'fill="{ink}"'), t(a + 8, 33, line, "title", 11, f'fill="{ink}" opacity=".8"'), scene,
         r(0, 130, 210, 17, "#17110d"), t(b - 20, 142, sign, "title", 11, f'text-anchor="end" fill="{YELLOW}"'), '<g class="nudge">' + px(b - 15, 135, ARROW, {"k": YELLOW}, 1) + "</g>",
         r(0, 0, a, 147, WALL), r(b, 0, 210 - b, 147, WALL), slab(210, 147)]
    return svg(d, 210, 153, f"{title}: {line}", "".join(o))


def asender(d):
    # one texture, revealed row by row on the canvas and on the cube at the same time
    def texture(x, y, s):
        return px(x, y, HOUSE, HOUSE_PAL, s) + r(x, y, 16 * s, 16 * s, PAPER, f'class="cover" style="animation-delay:-3s;transform-origin:0 {y + 16 * s}px"')
    o = [r(18, 98, 84, 4, INK), r(22, 102, 3, 18, INK), r(95, 102, 3, 18, INK), r(54, 90, 10, 8, INK), r(28, 40, 62, 52, INK), r(31, 43, 56, 46, "#8c7d6b"), texture(46, 50, 2)]
    o += [r(34, 47 + i * 6, 4, 4, c) for i, c in enumerate(("#d98a5f", BLUE, YELLOW, PAPER, "#5a9e4b"))]
    o += [f'<path d="M132 54l14-14h50l-14 14zM182 54l14-14v50l-14 14z" fill="{INK}" stroke="{INK}" stroke-width="4" stroke-linejoin="round"/><path d="M134 54l12-12h48l-12 12z" fill="#e2553b"/><path d="M182 54l12-12v48l-12 12z" fill="#a85f3c"/>',
          r(132, 52, 52, 52, "#f0872d"), texture(134, 54, 3), r(126, 106, 72, 4, INK), r(130, 110, 4, 10, INK), r(190, 110, 4, 10, INK)]
    return room(d, True, PAPER2, "#c9a26b", "Asender", "Paint Blender models in Aseprite", "See the code on GitHub", "".join(o), INK)


def showcase(d):
    o = [r(12, 52, 100, 36, INK)]
    for i, f in enumerate((0, 1, 0, 2)):  # walk cycle on a film strip
        o += [r(16 + i * 24, 57, 21, 26, "#8f83c9"), who(0, 18 + i * 24, 62, s=1, frame=f, cls="")]
    o += [r(14 + i * 8, y, 4, 2, "#a99be0") for i in range(12) for y in (53, 85)] + [r(16, 57, 21, 26, "none", 'stroke="#ff7ab8" stroke-width="2" class="pick"')]
    o += [r(118 + i * 5, 69, 3, 3, "#ff7ab8", f'class="star" style="animation-delay:-{4 - i * .5}s"') for i in range(4)]
    o += [r(142, 40, 42, 72, "#0d0b16"), r(145, 43, 36, 66, "#5b3fd0"), r(145, 65, 36, 22, "#a044c4"), r(145, 87, 36, 22, "#ff7ab8"), r(158, 41, 10, 1, "#444"),
          who(0, 147, 64, cls="", walk=True), r(149, 98, 20, 2, "#fff"), r(149, 102, 13, 2, "#fff", 'opacity=".6"'), r(145, 107, 36, 2, "#0005"), r(145, 107, 36, 2, "#fff", 'class="bar"')]
    o += [px(173, 66 + i * 10, ["w.w", "www", ".w."], {"w": "#fff"}) for i in range(3)]
    o += [r(160, 112, 6, 6, "#0d0b16"), r(150, 118, 26, 3, "#0d0b16")]
    o += [who(c, x, 88, BACK, delay=i) for i, (c, x) in enumerate(((1, 17), (4, 53), (5, 89)))]
    o += [r(16 + i * 18, 106, 16, 9, "#b0402c") + r(16 + i * 18, 115, 16, 4, "#7d2c1f") for i in range(6)]
    return room(d, True, "#352c54", "#40304e", "Aseprite Showcase", "Sprites to vertical videos", "Try it on bayo.studio", "".join(o))


def fleetrime(d):
    def car(x, y, c, c2, cls=""):
        return (f'<g class="{cls}">' + r(x + 10, y, 26, 9, c) + r(x + 13, y + 2, 9, 7, "#bfe3f2") + r(x + 24, y + 2, 9, 7, "#bfe3f2") + r(x, y + 9, 50, 10, c) + r(x, y + 16, 50, 3, c2)
                + r(x + 47, y + 11, 3, 3, "#fff3b0") + r(x, y + 11, 2, 3, "#ff5d4a") + "".join(r(x + q, y + 15, 9, 9, "#14171d") + r(x + q + 3, y + 18, 3, 3, "#aeb9c2") for q in (6, 35)) + "</g>")
    o = [r(12, 46, 52, 46, INK)]
    cols = ("#ffce6b", "#7dffb0", "#ff8f66", "#8fd0ff")
    o += [r(17 + i * 7, 54 + j * 12, 2, 5, cols[(i * 3 + j) % 4]) + r(16 + i * 7, 52 + j * 12, 4, 2, "#aeb9c2") for j in range(3) for i in range(7) if (i, j) not in ((2, 1), (5, 2))] + [who(0, 44, 88)]
    o += [r(76, 44, 120, 66, "#aeb7bd")] + [r(76, y, 120, 1, "#8b959c") for y in range(50, 110, 7)] + [r(76, 44, 120, 3, "#59636a"), r(76, 44, 3, 66, "#59636a"), r(193, 44, 3, 66, "#59636a")]
    o += [r(8 + i * 26, 121, 14, 2, "#ffd23f") for i in range(8)]
    o += [car(84, 87, "#d9573b", "#a53c25"), car(140, 87, "#3f8f86", "#2c6963"), car(-60, 96, "#f0c23f", "#c2952a", "drive")]
    return room(d, False, "#c8bda6", "#8d8474", "Fleetrime", "Fleet management, 200+ vehicles", "Visit fleetrime.com", "".join(o), INK)


def ai_platform(d):
    def page(x, c):
        return px(x, 88, ["wwww.", "wcccw", "wwwww", "wcccw", "wwwww", "wcccw"], {"w": "#f3f5f7", "c": c})
    o = [r(12 + i * 24, 44, 20, 50, "#121c26") + "".join(r(14 + i * 24, 47 + j * 8, 16, 5, "#22323f") + r(15 + i * 24, 49 + j * 8, 2, 1, ("#7dffb0", "#6fc3ff")[(i + j) % 2], f'class="star" style="animation-delay:-{(i * 2 + j) % 5}s"') for j in range(6)) for i in range(3)]
    o += [r(6, 100, 198, 6, "#59646e"), r(6, 106, 198, 3, "#333c45")] + [r(12 + i * 16, 102, 2, 2, "#22292f") for i in range(12)] + [r(16 + i * 58, 109, 4, 11, "#333c45") for i in range(4)]
    o += [f'<g class="pass" style="animation-delay:-{q}s">{page(0, "#36a86f")}</g>' for q in (0, 6)] + [f'<g class="stop" style="animation-delay:-{q}s">{page(0, "#e0503a")}</g>' for q in (3, 9)]
    o += [r(104, 58, 34, 42, "#7a8691"), r(108, 72, 26, 28, "#0f171e"), r(104, 58, 34, 4, "#aeb9c2"), r(114, 64, 14, 5, "#e0503a"), r(114, 64, 14, 5, "#4ee08c", 'class="gate"')]
    o.append(who(4, 148, 68, LEFT))
    return room(d, True, "#2b4a63", "#2d3943", "AI Code Platform", "File permissions for AI agents", "See the code on GitHub", "".join(o))


def rag(d):
    rnd = random.Random(11)
    o = [r(10, 42, 92, 70, "#6b4026"), r(13, 45, 86, 64, "#3a2115")]
    for j in range(4):
        x = 14
        while x < 94:
            w, h = rnd.choice((3, 4, 5)), rnd.randint(9, 13)
            o.append(r(x, 59 + j * 16 - h, w, h, rnd.choice(("#c2492f", "#3f7f78", "#e6b045", "#6f86c9", "#d9cfb4", "#7d5fb2"))))
            x += w + (0 if rnd.random() < .85 else 4)
        o.append(r(13, 59 + j * 16, 86, 2, "#8a5636"))
    o += [r(60, 44, 2, 74, "#d6a566"), r(72, 44, 2, 74, "#d6a566")] + [r(60, y, 14, 2, "#d6a566") for y in range(50, 116, 8)]
    o += [f'<g class="climb">{who(5, 51, 68, BACK, cls="")}</g>']
    o += [r(114, 42, 84, 62, "#8a5636"), r(117, 45, 78, 56, "#24463c"), r(124, 95, 64, 1, "#e9f2ec"),
          r(132, 89, 16, 6, RED), r(164, 55, 16, 40, PAPER, 'class="grow"'), t(140, 86, "11%", "body", 12, 'text-anchor="middle"'), t(159, 64, "80%", "body", 12, END)]
    o += [r(118, 101, 14, 2, "#e9f2ec")] + [who(2, 172, 88, LEFT)]
    return room(d, False, "#7a5a3a", "#5a3d28", "RAG Harness", "Test bench for local AI answers", "See the code on GitHub", "".join(o))


def akop(d):
    """Citizens drop reports on the city map."""
    o = [r(12, 38, 124, 66, INK), r(15, 41, 118, 60, PAPER2)]
    o += [r(x, y, w, h, c) for x, y, w, h, c in ((18, 44, 24, 14, "#d9c9a3"), (46, 44, 18, 14, "#d9c9a3"), (68, 44, 30, 14, "#a9c48f"), (102, 44, 28, 14, "#d9c9a3"), (18, 62, 14, 18, "#d9c9a3"), (36, 62, 28, 18, "#d9c9a3"),
          (68, 62, 12, 18, "#d9c9a3"), (84, 62, 46, 18, "#d9c9a3"), (18, 84, 46, 14, "#a9c48f"), (68, 84, 30, 14, "#d9c9a3"), (102, 84, 28, 14, "#8fb3d9"))]
    pin = ["krrk.", "rwwrk", "rwwrk", "rrrrk", ".rrk.", ".rrk.", "..k.."]
    o += [f'<g class="pin" style="animation-delay:-{12 - i * 1.3:.1f}s">{px(x, y, pin, {"k": INK, "r": RED, "w": PAPER})}</g>' for i, (x, y) in enumerate(((27, 48), (90, 56), (60, 74), (110, 66), (38, 78)))]
    o += [r(150, 46, 34, 56, INK), r(153, 50, 28, 46, "#8d8474"), r(153, 74, 28, 22, "#5d554a"), r(160, 80, 14, 6, INK), r(158, 82, 18, 3, INK), r(165, 98, 4, 2, PAPER), r(153, 50, 28, 46, "#fff", 'class="flash" style="animation-delay:-3s"')]
    return room(d, False, "#a8432d", "#6b3324", "AKOP", "Citizen reports for city teams", "See the code on GitHub", "".join(o + [who(3, 142, 88, LEFT), who(1, 172, 88, LEFT, delay=3)]))


NIGHT = "#18232a"
# fixed steps: GitHub's own levels are relative to the best day, so one huge day makes all others look the same
LIGHTS = ((25, "#e4f9a6"), (10, "#9be15d"), (3, "#5cb84a"), (1, "#3a8540"), (0, "#26343a"))


def graph_left(d):
    return (420 - len(d["weeks"]) * 7 + 1) // 2


def contributions(d):
    """The numbers and month names above the contribution graph. The days below are separate images, see days()."""
    o = [r(0, 0, 420, 56, NIGHT)]
    for i, (n, label) in enumerate(((d["ever"], "total contributions"), (f'{d["streak"][1]} days', "longest streak"), (f'{d["streak"][0]} days', "current streak"), (d["best"], "best day"))):
        o += [t(63 + i * 98, 26, n, "title", 22, f'text-anchor="middle" fill="{"#9be15d" if i == 1 else PAPER}"'), t(63 + i * 98, 38, label, "title", 9, f'text-anchor="middle" fill="{PAPER}" opacity=".8"')]
    month = ""
    for i, week in enumerate(d["weeks"]):
        if month != (month := f'{datetime.fromisoformat(week[-1]["date"]):%b}') and 0 < i < len(d["weeks"]) - 2:
            o.append(t(graph_left(d) + i * 7, 52, month, "title", 8, f'fill="{PAPER}" opacity=".7"'))
    o += [r(0, 0, 6, 56, WALL), r(414, 0, 6, 56, WALL)]
    return svg(d, 420, 56, f'{d["ever"]} contributions, longest streak {d["streak"][1]} days, current streak {d["streak"][0]} days', "".join(o))


def day_tiles(d):
    """The few images the graph is laid from: a window per brightness, an empty day, the walls beside it and the floor."""
    def tile(w, h, body):
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * 2}" height="{h * 2}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" shape-rendering="crispEdges">{r(0, 0, w, h, NIGHT)}{body}</svg>'
    left = graph_left(d)
    right = 420 - left - len(d["weeks"]) * 7
    return {**{f"day-{least}": tile(7, 7, r(0, 0, 6, 6, c)) for least, c in LIGHTS}, "day-none": tile(7, 7, ""),
            "graph-left": tile(left, 7, r(0, 0, 6, 7, WALL)), "graph-right": tile(right, 7, r(right - 6, 0, 6, 7, WALL)),
            "graph-floor": tile(420, 11, r(0, 0, 6, 5, WALL) + r(414, 0, 6, 5, WALL) + slab(420, 5))}


def days(d):
    """README rows for the graph. An image cannot react to the mouse on GitHub, but its title can, so every day is its own image."""
    def img(name, w, title=""):
        # rounded down: a row a hair wider than the page would wrap
        return f'<img{title} src="https://raw.githubusercontent.com/{USER}/{USER}/output/house/{name}.svg" width="{int(w / 420 * 1e5) / 1e3}%" align="top">'
    left = graph_left(d)
    rows = []
    for weekday in range(7):
        row = ""
        for week in d["weeks"]:
            day = next((x for x in week if (datetime.fromisoformat(x["date"]).weekday() + 1) % 7 == weekday), None)
            if day:
                n, date = day["contributionCount"], datetime.fromisoformat(day["date"])
                title = f'{n or "No"} contribution{"" if n == 1 else "s"} on {date:%A, %B} {date.day}'
                light = next(least for least, _ in LIGHTS if n >= least)
                row += f'<a\n  href="https://github.com/{USER}?tab=overview&amp;from={day["date"]}&amp;to={day["date"]}">' + img(f"day-{light}", 7, f' title="{title}"') + "</a>"
            else:
                row += img("day-none", 7)
        rows.append(f'<div><a href="https://github.com/{USER}">{img("graph-left", left)}</a>{row}<a href="https://github.com/{USER}">{img("graph-right", 420 - left - len(d["weeks"]) * 7)}</a></div>')
    return "\n".join(rows)


def roof(d):
    """Live sky, my name in neon and the one-line bio on the parapet."""
    phase, kind, rnd = phase_of(d), sky_kind(d["code"]), random.Random(9)
    far = {"night": "#1a2340", "dusk": "#6b4a6e", "day": "#8fa9b5"}[phase]
    o = [sky(d, phase, kind, 0, 0, 420, 104, 44, rnd), clouds(phase, kind, 0, 0, 420)]
    o.append(f'<path d="M0 74h24v-6h30v10h26v-14h20v8h44v-5h36v9h50v-12h24v6h38v-8h30v12h40v-6h30v8h28v40h-420z" fill="{far}"/>')
    # water tank
    o += [r(16, 58, 38, 24, INK), r(18, 60, 34, 20, "#8a5636"), r(18, 66, 34, 1, INK), r(18, 73, 34, 1, INK), f'<path d="M14 60l21-12 21 12z" fill="{INK}"/>', r(20, 82, 3, 14, INK), r(47, 82, 3, 14, INK)]
    o += [t(70 + q, 83 + q, "Enes Bayar", "title", 50, f'fill="{c}" stroke="{INK}" stroke-width="4" paint-order="stroke"') for q, c in ((3, INK), (0, PAPER))]
    o += [r(354, 74, 13, 12, INK), r(355, 75, 8, 8, RED), r(0, 96, 420, 20, INK), r(0, 96, 420, 2, PAPER if kind == "snow" else SLAB)]
    o += [px(376, 64, CAT, {"k": INK, "y": YELLOW, "p": "#e98a8a"}), falling(kind, 0, 0, 420, 96, rnd)]
    o += [link_button(397, 8), t(411, 36, "bayo.studio", "title", 11, f'text-anchor="end" fill="{YELLOW}"')]
    o.append(t(210, 111, BIO, "body", 14, 'text-anchor="middle"'))
    return svg(d, 420, 116, "Enes Bayar. " + BIO, f'<g clip-path="url(#all)">{"".join(o)}</g>')


def shop(d, i, name, scene):
    """Street level: five 84x112 shopfronts, one per link."""
    kind, rnd = sky_kind(d["code"]), random.Random(20 + i)
    o = [r(0, 0, 84, 84, "#7d3f33")] + [r((x * 12 + (j % 2) * 6) - 6, j * 5, 1, 5, "#5f2d25") for j in range(17) for x in range(8)] + [r(0, j * 5, 84, 1, "#5f2d25") for j in range(17)]
    o += [r(4, 3, 76, 18, INK), t(42, 16, name, "title", 13, f'text-anchor="middle" fill="{PAPER}"'), r(8, 28, 68, 56, "#14171d"), r(11, 31, 62, 53, "#ffdf9c"), scene]
    o += [r(4 + j * 8, 23, 8, 9, RED if j % 2 else PAPER) + r(5 + j * 8, 32, 6, 2, RED if j % 2 else PAPER) for j in range(9)] + [r(4, 23, 76, 1, "#fff5")]
    o += [r(0, 84, 84, 28, "#6d747c"), r(0, 84, 84, 2, "#9aa2aa"), r(0, 100, 84, 12, "#2b2f36"), r(0, 98, 84, 2, "#4a5057"), r(20, 105, 44, 2, "#d9cfb4")] + [r(x, 86, 1, 12, "#565d65") for x in (0, 28, 56)]
    if kind == "snow":
        o += [r(0, 82, 84, 6, "#e9eef2"), r(0, 98, 84, 2, "#e9eef2"), r(4, 21, 76, 3, "#fff"), r(4, 3, 76, 2, "#fff")]
    if kind in ("rain", "storm"):
        o += [r(rnd.randint(4, 60), y, rnd.randint(10, 20), 2, "#a9c4d8", 'opacity=".6"') for y in (90, 95, 103)]
    o += [falling(kind, 0, 0, 84, 112, rnd), link_button(58, 66)]
    return svg(d, 84, 112, name, f'<g clip-path="url(#all)">{"".join(o)}</g>')


def shops(d):
    door = r(26, 40, 32, 44, "#8a3d2a") + r(30, 66, 24, 14, "#6b2d1f") + r(52, 63, 3, 3, "#ffd36b") + r(30, 44, 24, 18, "#bfe3f2") + who(0, 34, 46, FRONT, s=1) + r(24, 82, 36, 3, "#3f7f78")
    desk = r(16, 68, 52, 4, "#8a5636") + r(20, 72, 3, 12, "#6b4029") + r(61, 72, 3, 12, "#6b4029") + px(30, 50, ["..kkkk..", "..k..k..", "bbbbbbbb", "bbbbbbbb", "dddyyddd", "bbbbbbbb"], {"k": "#33251c", "b": "#2f7fc4", "d": "#1f5c93", "y": "#ffd36b"}, 3)
    ex = r(11, 31, 62, 53, "#1b1f26") + px(24, 40, ["ww....ww", ".ww..ww.", "..wwww..", "...ww...", "..wwww..", ".ww..ww.", "ww....ww"], {"w": "#fff"}, 4) + r(11, 76, 62, 8, "#0d0f13")
    cam = px(24, 46, [".....kkk....", ".pppppppppp.", "pppkkkkppwwp", "ppkcccckpppp", "ppkcwcckpppp", "ppkccccckppp", "pppkkkkppppp", "oooooooooooo"], {"k": "#2a1a2a", "p": "#d6408f", "w": "#fff", "c": "#7fd6ff", "o": "#ff9a4f"}, 3) + r(40, 70, 4, 6, "#33251c") + r(30, 76, 24, 8, "#33251c") + r(11, 31, 62, 53, "#fff", 'class="flash" style="animation-delay:-3s"')
    post = r(26, 50, 32, 34, "#ffd23f") + r(26, 50, 32, 3, "#fff0a8") + r(26, 78, 32, 6, "#c2952a") + r(31, 58, 22, 3, "#33251c") + f'<g class="letter">{r(33, 38, 18, 12, "#fff")}<path d="M33 38l9 7 9-7" fill="none" stroke="#c2492f" stroke-width="1"/></g>' + r(26, 61, 32, 17, "#ffd23f") + r(33, 66, 18, 7, "#c2492f")
    items = (("site", "Website", door), ("linkedin", "LinkedIn", desk), ("x", "X", ex), ("instagram", "Instagram", cam), ("email", "Email", post))
    return {k: shop(d, i, n, sc) for i, (k, n, sc) in enumerate(items)}


def svg(d, w, h, title, body, css="", ext=False):
    # Pixelify Sans draws its 5 like an 8, so the digits come from Jersey 10
    faces = "".join(f'@font-face{{font-family:P;src:url(data:font/woff2;base64,{d["fonts"][i]}) format("woff2");unicode-range:{u}}}'
                    for i, u in (((0, "U+0-2F,U+3A-FF,U+131,U+2000-206F"), (1, "U+100-130,U+132-24F")) if ext else ((2, "U+0-2F,U+3A-FF"),)))
    faces += f'@font-face{{font-family:P;src:url(data:font/woff2;base64,{d["fonts"][3]}) format("woff2");unicode-range:U+30-39;size-adjust:118%}}'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w * 2}" height="{h * 2}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" shape-rendering="crispEdges" role="img">
<title>{escape(title)}</title><style>{faces}{CSS}{css}</style>
<defs><clipPath id="all"><rect width="{w}" height="{h}"/></clipPath><clipPath id="win"><rect x="18" y="20" width="160" height="108"/></clipPath>
<clipPath id="tv"><path d="M222 72h162v2h2v95h-2v2h-162v-2h-2v-95h2z"/></clipPath></defs>
{body}</svg>"""


CSS = """
text{font-variant-ligatures:none}
text{font-family:P,monospace;white-space:pre} .hi,.body{fill:#f6efdf} .lo{fill:#a8977f} .head{fill:#f2c14e}
.noise{opacity:0;animation:noise 6s step-end infinite} @keyframes noise{0%{opacity:.9;transform:translateY(0)}2%{opacity:.9;transform:translateY(-7px)}4%,100%{opacity:0}}
.fall{animation:fall 1s linear infinite} @keyframes fall{to{transform:translateY(var(--h))}}
.cloud{animation:cloud 80s linear infinite} @keyframes cloud{from{transform:translateX(-48px)}to{transform:translateX(var(--w))}}
.fog{animation:fog 18s ease-in-out infinite alternate} @keyframes fog{to{transform:translateX(38px)}}
.bolt{opacity:0;animation:bolt 7s step-end infinite} @keyframes bolt{0%,3%{opacity:1}1.5%,4.5%,100%{opacity:0}}
.star{animation:star 5s step-end infinite} @keyframes star{80%{opacity:.25}}
.lamp{animation:lamp 41s step-end infinite} @keyframes lamp{60%{opacity:0}}
.idle{animation:idle 2.6s step-end infinite} @keyframes idle{50%{transform:translateY(1px)}}
.cover{animation:cover 12s steps(16) infinite} @keyframes cover{0%{transform:none}45%,96%{transform:scaleY(0)}100%{transform:none}}
.pin{animation:pin 12s step-end infinite} @keyframes pin{0%{opacity:1;transform:translateY(-4px)}1%{opacity:1;transform:none}80%,100%{opacity:0}}
.nudge{animation:nudge 2.4s step-end infinite} @keyframes nudge{0%,24%{transform:none}12%,36%{transform:translate(2px,2px)}48%{transform:none}}
.pick{animation:pick 2s step-end infinite} @keyframes pick{0%{transform:none}25%{transform:translateX(24px)}50%{transform:translateX(48px)}75%{transform:translateX(72px)}}
.walk{animation:walk .8s step-end infinite} @keyframes walk{0%,50%{transform:none}25%{transform:translateY(-16px)}75%{transform:translateY(-32px)}}
.bar{transform-origin:145px 0;animation:bar 8s linear infinite} @keyframes bar{from{transform:scaleX(0)}}
.drive{animation:drive 11s linear infinite} @keyframes drive{to{transform:translateX(280px)}}
.pass{animation:pass 12s linear infinite} @keyframes pass{from{transform:translateX(-10px)}to{transform:translateX(212px)}}
.stop{animation:stop 12s linear infinite} @keyframes stop{0%{transform:translateX(-10px);opacity:1}50%{transform:translateX(101px);opacity:1}51%,100%{transform:translateX(101px);opacity:0}}
.gate{animation:gate 6s step-end infinite} @keyframes gate{0%,100%{opacity:1}25%{opacity:0}62%{opacity:1}}
.climb{animation:climb 7s steps(14) infinite alternate} @keyframes climb{to{transform:translateY(-26px)}}
.grow{transform-origin:0 95px;animation:grow 7s steps(20) infinite} @keyframes grow{0%{transform:scaleY(.14)}35%,100%{transform:none}}
.flash{opacity:0;animation:flash 6s step-end infinite} @keyframes flash{0%{opacity:.85}2%,100%{opacity:0}}
.letter{animation:letter 5s ease-in infinite} @keyframes letter{0%{transform:translateY(-8px)}40%{transform:none}70%,100%{transform:translateY(22px)}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}"""


def render(d):
    return {"roof": roof(d), "living-room": living_room(d), "contributions": contributions(d), **day_tiles(d), "asender": asender(d), "rag": rag(d), "showcase": showcase(d),
            "akop": akop(d), "ai-platform": ai_platform(d), "fleetrime": fleetrime(d), **shops(d)}


if __name__ == "__main__":
    data = fetch()
    drawings = render(data)
    for s in drawings.values():
        ET.fromstring(s)  # a broken drawing stops here, and the last good house stays online
    os.makedirs("house", exist_ok=True)
    for name, s in drawings.items():
        with open(f"house/{name}.svg", "w", encoding="utf-8") as f:
            f.write(s)
    with open("README.md", encoding="utf-8") as f:
        before, rest = f.read().split("<!-- days -->")
    after = rest.split("<!-- /days -->")[1]
    with open("README.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{before}<!-- days -->\n{days(data)}\n<!-- /days -->{after}")
