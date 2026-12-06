"""Build the stats site from facts/ and the review answers: python -I build.py  ->  site/

Like the Tribes Mods Wiki: plain pages, no server. Match pages (m/), player pages (p/), a player and match list, and a
search box that reads names.json. The review page (index.html, candidates.json, decisions.jsonl) is copied in too, so
one deploy serves both.

People: names joined by "same" answers (answers/ and decisions.jsonl, through review.py) and groups review.py assumes
are one person; every other exact name is its own player. Bots (Duck-*, Blazore-*) get no page.
One game recorded by several people counts once: matches on the same mission that share runs of DUP_RUN identical
kills (killer, victim, weapon) are one game, and the copy with the most kills is kept. Matches with fewer than two
players on teams (practice) are left out.
"""
import collections, hashlib, html, itertools, json, os, re, runpy, shutil, tempfile, urllib.parse
from pathlib import Path

here = Path(__file__).resolve().parent
FACTS = Path(os.environ.get("FACTS") or here / "facts")
MANIFEST = Path(os.environ.get("MANIFEST") or here / "manifest.jsonl")
SITE = Path(os.environ.get("SITE") or here / "site")
STATS = "stats"  # the stats pages' folder in the site; "" puts them at the root
REVIEW = ""      # the review page's folder: friends have the root link (2026-12-06)
BOT = re.compile(r"^(Duck|Blazore)-\d+$")  # Duck-*: boot camp targets; Blazore-*: a mod's bots (Charles, 2026-12-06)
DUP_RUN = 6
STAT = ["Kills", "Deaths", "Suicides", "TeamKills", "Caps", "Grabs", "Returns", "CarrierKills", "Score"]
# A recording names the server's whole mod chain ("bwadmin base"). Admin, skin, stats and bot add-ons don't change the
# game; what is left is a gameplay mod. A word not listed here shows as its own mod until someone says what it is.
# Base is only the physics: LT and TR run on base but are mods of their own (Charles, 2026-12-06). LT games are on
# "LT Maps" missions (names end in LT); TR games are on TRabbit missions.
UTILITY = {"base", "bwadmin", "ixadmin", "admincon", "dkadmin", "zfree_admin", "admin", "modmgt", "pskin", "fstat", "stats",
           "teamplay", "stupasuite", "permaban", "tkpunish", "spoonbot_05i", "(vx4a)",
           "turretcredit"}  # an add-on, not a mod (Charles, 2026-12-06); InEyes is a real mod
MOD_NAMES = {"renegades": "Renegades", "renegades_mod": "Renegades", "eliterenegades": "Elite Renegades",
             "renegadesclassic": "Renegades Classic", "renclassic": "Renegades Classic",
             "ultra_renegades3_league15": "Ultra Renegades", "ultra_renegadesvx": "Ultra Renegades",
             "ultra_renegadesvx5": "Ultra Renegades", "ineyes": "InEyes", "shifter_v1": "Shifter","ultra_competition": "Ultra Competition"}
def mod_of(chain, mtype, mission):
    mod = " + ".join(dict.fromkeys(MOD_NAMES.get(w, w) for w in chain.lower().split() if w not in UTILITY))
    if mod: return mod
    if mtype == "TRabbit": return "TR"
    if mtype == "LT Maps" or mission.endswith("LT"): return "LT"
    return "Base"
esc = html.escape

# Who is who, from review.py (its own outputs go to a temporary folder).
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(OUT=str(Path(tmp) / "d.md"), CANDIDATES=str(Path(tmp) / "c.json"))
    r = runpy.run_path(str(here / "review.py"))
    del os.environ["OUT"], os.environ["CANDIDATES"]
if r["conflicts"]: print(f"warning: {len(r['conflicts'])} conflicting answers (see duplicates.md); those names may join wrongly")
parent, how = {}, {}  # how: name -> "confirmed" (a same answer) or "assumed"
def find(x):
    while parent.setdefault(x, x) != x: x = parent[x]
    return x
for (a, b), v in r["decided"].items():
    if v == "same" and a in r["names"] and b in r["names"]:
        parent[find(a)] = find(b); how[a] = how[b] = "confirmed"
for ns in r["auto"]:
    for n in ns[1:]: parent[find(n)] = find(ns[0])
    for n in ns: how.setdefault(n, "assumed")

# Matches, from each recording's match sheets.
source = {}  # recording sha256 -> (archive file, url)
for line in MANIFEST.read_text(encoding="utf-8").splitlines() if MANIFEST.exists() else []:
    row = json.loads(line)
    for rec in row.get("recs", []): source.setdefault(rec["sha256"], (row["file"], row["url"]))
matches = []; recordings = 0
for p in sorted(FACTS.glob("*.json")):
    recordings += 1
    f = json.loads(p.read_text(encoding="utf-8"))
    kills = collections.defaultdict(list)
    for e in f["Events"]:
        if e["Type"] == "kill" and "Match" in e: kills[e["Match"]].append((e["Player"], e.get("Other"), e.get("Detail")))
    for n, m in enumerate(f["Matches"]):
        rows = [pl for pl in m["Players"] if pl["Team"] >= 0]
        if len(rows) < 2: continue
        matches.append({"id": f"{p.stem[:12]}-{n}", "mission": m.get("Mission") or "?", "type": m.get("Type") or "",
                        "host": (f.get("Host") or "").strip(), "mods": f.get("Mods") or "", "mod": mod_of(f.get("Mods") or "", m.get("Type") or "", m.get("Mission") or ""), "recorder": f.get("Recorder") or "",
                        "teams": f.get("TeamNames") or [], "scores": m.get("Scores") or {}, "ms": (m.get("EndMs") or 0) - (m.get("StartMs") or 0),
                        "rows": rows, "kills": kills[n], "source": source.get(p.stem, ("", "")), "copies": []})

# One game recorded several times: keep the copy with the most kills.
# ponytail: kills only one copy's view; a recorder who joined late loses the rest of the game, merging sheets would fix it.
runs = collections.defaultdict(set)
for i, m in enumerate(matches):
    for j in range(len(m["kills"]) - DUP_RUN + 1): runs[(m["mission"],) + tuple(m["kills"][j:j + DUP_RUN])].add(i)
shared = collections.Counter(pair for ms in runs.values() if 1 < len(ms) <= 4 for pair in itertools.combinations(sorted(ms), 2))
same = list(range(len(matches)))
def top(i):
    while same[i] != i: i = same[i]
    return i
for (a, b), c in shared.items():
    if c >= 3: same[top(a)] = top(b)
games = collections.defaultdict(list)
for i in range(len(matches)): games[top(i)].append(i)
kept = []
for g in games.values():
    best = max(g, key=lambda i: (len(matches[i]["kills"]), matches[i]["ms"]))
    matches[best]["copies"] = [matches[i] for i in g if i != best]; kept.append(matches[best])
kept.sort(key=lambda m: (m["source"][0].lower(), m["id"]))

# Players.
def person(name): return None if BOT.match(name) else find(name)
pid = {}
def page_id(k):  # from the player's first name in sort order, so it doesn't depend on the order names were joined
    if k not in pid: pid[k] = hashlib.sha1(min(players[k]["names"]).encode("utf-8")).hexdigest()[:10]
    return pid[k]
players = collections.defaultdict(lambda: {"names": collections.Counter(), "games": [], "tot": collections.Counter(),
                                           "weapons": collections.defaultdict(lambda: [0, 0]), "wlt": collections.Counter(),
                                           "bymod": collections.defaultdict(collections.Counter)})
for m in kept:
    mine = collections.defaultdict(list)
    for row in m["rows"]:
        if (k := person(row["Name"])) is not None: mine[k].append(row)
    for k, rows in mine.items():
        pl = players[k]; t = collections.Counter()
        for row in rows:
            pl["names"][row["Name"]] += 1
            for s in STAT: t[s] += row.get(s) or 0
            t["FlagMs"] += row.get("FlagMs") or 0; t["TeamMs"] += sum((row.get("TeamMs") or {}).values())
            for w, (kk, dd) in (row.get("Weapons") or {}).items(): pl["weapons"][w][0] += kk; pl["weapons"][w][1] += dd
        team = max(rows, key=lambda row: sum((row.get("TeamMs") or {}).values()))["Team"]
        res = ""
        if len(m["scores"]) == 2 and str(team) in m["scores"]:
            a = m["scores"][str(team)]; b = next(v for kk, v in m["scores"].items() if kk != str(team))
            res = "W" if a > b else "L" if a < b else "T"; pl["wlt"][res] += 1
        pl["tot"] += t; pl["games"].append((m, team, res, t))
        pl["bymod"][m["mod"]].update({"games": 1, "Kills": t["Kills"], "Deaths": t["Deaths"], "Caps": t["Caps"], res: 1})
def display(k): return players[k]["names"].most_common(1)[0][0]

# Pages.
def page(title, body, depth):
    up = "../" * depth
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(title)} · Tribes 1 stats</title><link rel="stylesheet" href="{up}stats.css"></head><body>'
            f'<header><a class="logo" href="{up}index.html">Tribes 1 stats</a><a href="{up}players.html">Players</a>'
            f'<a href="{up}matches.html">Matches</a><a href="{up}servers.html">Servers</a><a href="{up}mods.html">Mods</a><a href="{up}{"../" if STATS else ""}{REVIEW + "/" if REVIEW else ""}index.html">Help sort who\'s who</a></header>'
            f'<main>{body}</main></body></html>\n')
def name_html(n, depth):
    k = person(n); text = f'<span class="name">{esc(n)}</span>'
    if k is not None and k in players: return f'<a href="{"../" * depth}p/{page_id(k)}.html">{text}</a>'
    return text + (' <span class="muted">(bot)</span>' if BOT.match(n) else "")  # a bot, or only ever watching
def server_id(host): return hashlib.sha1(host.encode("utf-8")).hexdigest()[:10]
def server_html(host, depth):
    return f'<a href="{"../" * depth}s/{server_id(host)}.html">{esc(host) or "?"}</a>'
def mod_html(mod, depth): return f'<a href="{"../" * depth}mod/{server_id(mod)}.html">{esc(mod)}</a>'
def mins(ms): return f"{ms / 60000:.0f}"
def title_of(m): return m["source"][0] or m["id"]
def result_of(m):
    return " – ".join(f"{esc(m['teams'][int(t)] if int(t) < len(m['teams']) else 'Team ' + t)} {s}" for t, s in sorted(m["scores"].items()))

out = SITE / STATS if STATS else SITE
if SITE.exists(): shutil.rmtree(SITE)
(out / "m").mkdir(parents=True); (out / "p").mkdir(); (out / "s").mkdir(); (out / "mod").mkdir()
shutil.copy(here / "stats.css", out / "stats.css")
for f in ("index.html", "candidates.json", "decisions.jsonl"):
    if (here / f).exists(): (SITE / REVIEW).mkdir(parents=True, exist_ok=True); shutil.copy(here / f, SITE / REVIEW / f)

for m in kept:
    body = [f'<h1>{esc(m["mission"])} <span class="muted">{esc(m["type"])}</span></h1>',
            f'<p class="lead">{result_of(m) or "No score recorded"}</p><table class="kv">',
            *(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in [
                ("Server", server_html(m["host"], 1)), ("Mod", mod_html(m["mod"], 1)), ("Server mods", esc(m["mods"])), ("Length", mins(m["ms"]) + " min"),
                ("Recorded by", name_html(m["recorder"], 1) if m["recorder"] else "?"),
                ("Demo file", f'<a href="{esc(urllib.parse.quote(m["source"][1], safe=":/"))}">{esc(m["source"][0])}</a>' if m["source"][1] else "?")] if v),
            "</table>"]
    if m["copies"]:
        body.append(f'<p class="muted">Also recorded by {len(m["copies"])} other demo(s), counted once: '
                    + ", ".join(esc(c["source"][0] or c["id"]) for c in m["copies"]) + "</p>")
    for team in sorted({row["Team"] for row in m["rows"]}):
        rows = sorted((row for row in m["rows"] if row["Team"] == team), key=lambda row: -(row.get("Score") or 0))
        tname = m["teams"][team] if team < len(m["teams"]) else f"Team {team}"
        body.append(f'<h2>{esc(tname)}</h2><div class="tw"><table class="data"><tr><th>Player</th>'
                    + "".join(f"<th>{s}</th>" for s in STAT) + "<th>Flag min</th><th>Min</th></tr>")
        body += [f"<tr><td>{name_html(row['Name'], 1)}</td>" + "".join(f"<td>{row.get(s) or 0}</td>" for s in STAT)
                 + f"<td>{mins(row.get('FlagMs') or 0)}</td><td>{mins(sum((row.get('TeamMs') or {}).values()))}</td></tr>" for row in rows]
        body.append("</table></div>")
    (out / "m" / f"{m['id']}.html").write_text(page(f"{m['mission']} · {title_of(m)}", "".join(body), 1), encoding="utf-8")

groupmates = collections.defaultdict(set)  # names that might be the same player, not yet answered
for ns in r["cands"]:
    for a, b in itertools.combinations(ns, 2):
        ka, kb = person(a), person(b)
        if ka in players and kb in players and ka != kb and r["answer"]((a, b)) != "different": groupmates[ka].add(b); groupmates[kb].add(a)
for k, pl in players.items():
    t, n = pl["tot"], len(pl["games"])
    names = "".join(f"<li>{name_html(x, 1)} <span class='muted'>({c} game{'s' * (c != 1)}{', ' + how[x] if how.get(x) else ''})</span></li>"
                    for x, c in pl["names"].most_common())
    body = [f'<h1><span class="name">{esc(display(k))}</span></h1>',
            f'<p class="lead">{n} game{"s" * (n != 1)} · {pl["wlt"]["W"]} won, {pl["wlt"]["L"]} lost, {pl["wlt"]["T"]} tied · '
            f'{t["Kills"]} kills, {t["Deaths"]} deaths · {t["Caps"]} caps · {mins(t["TeamMs"])} minutes played</p>',
            "<h2>Names</h2><ul>" + names + "</ul>",
            '<p class="muted">"confirmed": someone who knows said so; "assumed": the computer joined them because every name is '
            'tied by a strong clue. Wrong? Say so on the <a href="../' + ("../" if STATS else "") + (REVIEW + "/" if REVIEW else "") + 'index.html">review page</a>.</p>']
    if groupmates[k]:
        body.append("<h2>Maybe also</h2><p>Names that look alike, not answered yet: "
                    + ", ".join(name_html(x, 1) for x in sorted(groupmates[k])) + "</p>")
    body.append('<h2>Totals</h2><div class="tw"><table class="data"><tr>' + "".join(f"<th>{s}</th>" for s in STAT)
                + "<th>Flag min</th></tr><tr>" + "".join(f"<td>{t[s]}</td>" for s in STAT) + f"<td>{mins(t['FlagMs'])}</td></tr></table></div>")
    body.append('<h2>By mod</h2><div class="tw"><table class="data"><tr><th>Mod</th><th>Games</th><th>Won</th><th>Lost</th><th>Tied</th>'
                "<th>Kills</th><th>Deaths</th><th>Caps</th></tr>"
                + "".join(f'<tr><td>{mod_html(mod, 1)}</td>' + "".join(f"<td>{c[s]}</td>" for s in ("games", "W", "L", "T", "Kills", "Deaths", "Caps")) + "</tr>"
                          for mod, c in sorted(pl["bymod"].items(), key=lambda x: -x[1]["games"])) + "</table></div>")
    if pl["weapons"]:
        body.append('<h2>Weapons</h2><div class="tw"><table class="data"><tr><th>Weapon</th><th>Kills</th><th>Deaths</th></tr>'
                    + "".join(f"<tr><td>{esc(w)}</td><td>{kd[0]}</td><td>{kd[1]}</td></tr>"
                              for w, kd in sorted(pl["weapons"].items(), key=lambda x: -x[1][0])) + "</table></div>")
    body.append('<h2>Games</h2><div class="tw"><table class="data"><tr><th>Game</th><th>Map</th><th>Mod</th><th>Server</th><th>Result</th>'
                "<th>Kills</th><th>Deaths</th><th>Caps</th></tr>"
                + "".join(f'<tr><td><a href="../m/{m["id"]}.html">{esc(title_of(m))}</a></td><td>{esc(m["mission"])}</td><td>{mod_html(m["mod"], 1)}</td>'
                          f'<td>{server_html(m["host"], 1)}</td><td>{res}</td><td>{gt["Kills"]}</td><td>{gt["Deaths"]}</td><td>{gt["Caps"]}</td></tr>'
                          for m, team, res, gt in pl["games"]) + "</table></div>")
    (out / "p" / f"{page_id(k)}.html").write_text(page(display(k), "".join(body), 1), encoding="utf-8")

ranked = sorted(players, key=lambda k: (-len(players[k]["games"]), display(k).lower()))
def player_row(k):
    t = players[k]["tot"]
    return (f'<tr><td>{name_html(display(k), 0)}</td><td>{len(players[k]["games"])}</td><td>{t["Kills"]}</td><td>{t["Deaths"]}</td>'
            f'<td>{t["Caps"]}</td><td>{len(players[k]["names"])}</td></tr>')
head = "<tr><th>Player</th><th>Games</th><th>Kills</th><th>Deaths</th><th>Caps</th><th>Names</th></tr>"
(out / "players.html").write_text(page("Players", f"<h1>Players</h1><p>{len(players)} players, by games played.</p>"
    f'<div class="tw"><table class="data">{head}' + "".join(map(player_row, ranked)) + "</table></div>", 0), encoding="utf-8")
def match_rows(ms, depth):
    up = "../" * depth
    return ('<div class="tw"><table class="data"><tr><th>Game</th><th>Map</th><th>Type</th><th>Mod</th><th>Server</th><th>Result</th><th>Players</th></tr>'
            + "".join(f'<tr><td><a href="{up}m/{m["id"]}.html">{esc(title_of(m))}</a></td><td>{esc(m["mission"])}</td><td>{esc(m["type"])}</td>'
                      f'<td>{mod_html(m["mod"], depth)}</td>'
                      f'<td>{server_html(m["host"], depth)}</td><td>{result_of(m)}</td><td>{len(m["rows"])}</td></tr>' for m in ms) + "</table></div>")
(out / "matches.html").write_text(page("Matches", f"<h1>Matches</h1><p>{len(kept)} games.</p>" + match_rows(kept, 0), 0), encoding="utf-8")
by_server = collections.defaultdict(list)
for m in kept: by_server[m["host"]].append(m)
def server_people(ms): return len({k for m in ms for row in m["rows"] if (k := person(row["Name"])) in players})
for host, ms in by_server.items():
    maps = collections.Counter(m["mission"] for m in ms).most_common(5)
    (out / "s" / f"{server_id(host)}.html").write_text(page(host or "Unknown server",
        f'<h1>{esc(host) or "Unknown server"}</h1><p class="lead">{len(ms)} game{"s" * (len(ms) != 1)} · {server_people(ms)} players · '
        f'{mins(sum(m["ms"] for m in ms))} minutes</p><p>Most played maps: ' + ", ".join(f"{esc(k)} ({v})" for k, v in maps) + "</p>"
        + match_rows(ms, 1), 1), encoding="utf-8")
(out / "servers.html").write_text(page("Servers", f"<h1>Servers</h1><p>{len(by_server)} servers, by games recorded on them.</p>"
    '<div class="tw"><table class="data"><tr><th>Server</th><th>Games</th><th>Players</th><th>Most played map</th></tr>'
    + "".join(f'<tr><td>{server_html(h, 0)}</td><td>{len(ms)}</td><td>{server_people(ms)}</td>'
              f'<td>{esc(collections.Counter(m["mission"] for m in ms).most_common(1)[0][0])}</td></tr>'
              for h, ms in sorted(by_server.items(), key=lambda x: (-len(x[1]), x[0].lower()))) + "</table></div>", 0), encoding="utf-8")
by_mod = collections.defaultdict(list)
for m in kept: by_mod[m["mod"]].append(m)
for mod, ms in by_mod.items():
    maps = collections.Counter(m["mission"] for m in ms).most_common(5)
    who = sorted((k for k in players if mod in players[k]["bymod"]), key=lambda k: (-players[k]["bymod"][mod]["games"], display(k).lower()))
    (out / "mod" / f"{server_id(mod)}.html").write_text(page(mod,
        f'<h1>{esc(mod)}</h1><p class="lead">{len(ms)} game{"s" * (len(ms) != 1)} · {len(who)} players · '
        f'{mins(sum(m["ms"] for m in ms))} minutes</p><p>Most played maps: ' + ", ".join(f"{esc(k)} ({v})" for k, v in maps) + "</p>"
        '<h2>Players</h2><div class="tw"><table class="data"><tr><th>Player</th><th>Games</th><th>Won</th><th>Lost</th><th>Kills</th><th>Deaths</th><th>Caps</th></tr>'
        + "".join(f'<tr><td>{name_html(display(k), 1)}</td>' + "".join(f"<td>{players[k]['bymod'][mod][s]}</td>" for s in ("games", "W", "L", "Kills", "Deaths", "Caps"))
                  + "</tr>" for k in who[:50]) + "</table></div>"
        + (f'<p class="muted">Top 50 of {len(who)}.</p>' if len(who) > 50 else "") + "<h2>Games</h2>" + match_rows(ms, 1), 1), encoding="utf-8")
(out / "mods.html").write_text(page("Mods", f"<h1>Mods</h1><p>{len(by_mod)} mods, by games. Base is plain base physics and rules; "
    "LT and TR run on base physics but count as their own mods. Admin, skin and stats add-ons don't change the mod.</p>"
    '<div class="tw"><table class="data"><tr><th>Mod</th><th>Games</th><th>Players</th><th>Most played map</th></tr>'
    + "".join(f'<tr><td>{mod_html(mod, 0)}</td><td>{len(ms)}</td><td>{server_people(ms)}</td>'
              f'<td>{esc(collections.Counter(m["mission"] for m in ms).most_common(1)[0][0])}</td></tr>'
              for mod, ms in sorted(by_mod.items(), key=lambda x: (-len(x[1]), x[0].lower()))) + "</table></div>", 0), encoding="utf-8")
# Search: one row per player, [shown name, page, games, all names (most used first)], most games first.
search = [[display(k), page_id(k), len(players[k]["games"]), [x for x, _ in players[k]["names"].most_common()]] for k in ranked]
(out / "names.json").write_text(json.dumps(search, ensure_ascii=False), encoding="utf-8")
(out / "index.html").write_text(page("Home", f"""<h1>Tribes 1 stats</h1>
<p class="lead">{len(kept):,} games and {len(players):,} players from {recordings:,} old demos
(TribesArchive and the TribalWar demo archive). One game recorded by several people counts once.</p>
<p><input id="q" type="search" placeholder="Find a player" autofocus></p><ul id="hits"></ul>
<h2>Most games played</h2><div class="tw"><table class="data">{head}{''.join(map(player_row, ranked[:25]))}</table></div>
<script>
let people = [];  // [shown name, page, games, names]
fetch("names.json").then(r => r.json()).then(p => {{ people = p; }});
document.getElementById("q").oninput = e => {{
  const q = e.target.value.trim().toLowerCase(), hits = document.getElementById("hits");
  // A match at the start of a name or after a tag ("[E5] TSI") comes before one inside a word ("Lightside").
  const start = new RegExp("(^|[^a-z0-9])" + q.replace(/[.*+?^${{}}()|[\\]\\\\]/g, "\\\\$&"), "i");
  const found = !q ? [] : people.map(p => {{ const m = p[3].filter(n => n.toLowerCase().includes(q)); return m.length && {{ p, m, s: m.some(n => start.test(n)) }}; }})
    .filter(Boolean).sort((a, b) => b.s - a.s || b.p[2] - a.p[2]).slice(0, 40);
  hits.replaceChildren(...found.map(({{ p, m }}) => {{
    const li = document.createElement("li"), a = document.createElement("a"), info = document.createElement("span");
    a.href = "p/" + p[1] + ".html"; a.className = "name"; a.textContent = p[0];
    const also = p[3].filter(n => n !== p[0]);
    info.className = "muted";
    info.textContent = ` · ${{p[2]}} game${{p[2] === 1 ? "" : "s"}}` + (also.length ? ` · also ${{also.slice(0, 6).join(", ")}}${{also.length > 6 ? ` and ${{also.length - 6}} more` : ""}}` : "");
    li.append(a, info); return li; }}));
}};
</script>""", 0), encoding="utf-8")
print(f"{len(kept)} games ({len(matches) - len(kept)} extra recordings counted once), {len(players)} players -> {SITE}")
