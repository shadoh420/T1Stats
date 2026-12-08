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
import collections, hashlib, html, itertools, json, math, os, re, runpy, shutil, statistics, tempfile, urllib.parse
from pathlib import Path

here = Path(__file__).resolve().parent
FACTS = Path(os.environ.get("FACTS") or here / "facts")
MANIFEST = Path(os.environ.get("MANIFEST") or here / "manifest.jsonl")
SITE = Path(os.environ.get("SITE") or here / "site")
DATES = Path(os.environ.get("DATES") or here / "dates.json")  # from dates.py: recording sha256 -> day it was recorded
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
           "turretcredit", "ineyes"}  # add-ons, not mods (Charles, 2026-12-06); InEyes may be an anti-cheat
MOD_NAMES = {"renegades": "Renegades", "renegades_mod": "Renegades", "eliterenegades": "Elite Renegades",
             "renegadesclassic": "Renegades Classic", "renclassic": "Renegades Classic",
             "ultra_renegades3_league15": "Ultra Renegades", "ultra_renegadesvx": "Ultra Renegades",
             "ultra_renegadesvx5": "Ultra Renegades", "shifter_v1": "Shifter","ultra_competition": "Ultra Competition"}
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
dates = json.loads(DATES.read_text(encoding="utf-8")) if DATES.exists() else {}
for p in sorted(FACTS.glob("*.json")):
    recordings += 1
    f = json.loads(p.read_text(encoding="utf-8"))
    kills = collections.defaultdict(list)
    for e in f["Events"]:
        if e["Type"] == "kill" and "Match" in e: kills[e["Match"]].append((e["Player"], e.get("Other"), e.get("Detail")))
    for n, m in enumerate(f["Matches"]):
        rows = [pl for pl in m["Players"] if pl["Team"] >= 0]
        if len(rows) < 2: continue
        # A team that never scored is left out of Scores, and some recordings carry no score updates at all; their
        # flag caps per team are the score then. Neither, and the result stays unknown.
        teams = {str(pl["Team"]) for pl in rows}; scores = m.get("Scores") or m.get("Caps") or {}
        if len(teams) == 2 and scores and set(scores) <= teams: scores = {t: scores.get(t, 0) for t in teams}
        matches.append({"id": f"{p.stem[:12]}-{n}", "date": dates.get(p.stem, ""),"mission": m.get("Mission") or "?", "type": m.get("Type") or "",
                        "host": (f.get("Host") or "").strip(), "mods": f.get("Mods") or "", "mod": mod_of(f.get("Mods") or "", m.get("Type") or "", m.get("Mission") or ""), "recorder": f.get("Recorder") or "",
                        "teams": f.get("TeamNames") or [], "scores": scores, "ms": (m.get("EndMs") or 0) - (m.get("StartMs") or 0),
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
    matches[best]["date"] = min((matches[i]["date"] for i in g if matches[i]["date"]), default="")  # any copy's date
kept.sort(key=lambda m: (m["source"][0].lower(), m["id"]))

# Ratings, part 1: each player's performance in a game, by game mode (QLStats' method: qlstats.net, its gamerating.js).
# Kill weights and the rest are the Tribes stats scripts' $OldRatings (config\Modules\Stats\OldRatings.acs.cs, old and
# new stats alike), which the parser already sums into each sheet's Rating; flag time counts 1 a second, as in ltpub's
# stats add-on. Team Rabbit counts kills and flag time (Charles, 2026-12-06); Arena counts kills and deaths. Damage and
# midairs are in the new stats but not in recordings this old, so nothing counts them.
KILL_WEIGHT = {"CG": 25, "Disc": 25, "Plas": 15, "Laser": 20, "Mortar": 15, "Xplosv": 25, "ELF": 25, "Blaster": 5, "Impact": 25}
MIN_GAME_MS = 10 * 60_000
ACTIVE = ("Kills", "Deaths", "Grabs", "Returns", "FlagMs", "DuelWins", "DuelLosses")
TR_KILL_SHARE = 0.2  # Team Rabbit: a kill counts a fifth of its weight (a disc kill 5, as much as 5 s on the flag)
OBJECTIVE = {"C&H": "C&H", "C&Hb": "C&H", "D&D": "D&D", "MT": "Multiple Team"}
FFA = {"Duel"}  # everyone against everyone: no teams to compare across
def mode_of(m):
    if m["type"] == "TRabbit": return "Team Rabbit"
    if m["type"] == "Arena": return "Arena"
    # DuelMOD: a duel server, everyone on one team; each player's duels won and lost (untyped in most recordings)
    if m["type"] == "Duel" or any(row.get("DuelWins") or row.get("DuelLosses") for row in m["rows"]): return "Duel"
    if m["type"] in OBJECTIVE: return OBJECTIVE[m["type"]]
    if any(row.get("Grabs") or row.get("Pickups") for row in m["rows"]) or "CTF" in m["type"] or m["type"] in ("Open Call", "LT Maps"):
        return "CTF"  # CTF, CTFb, CTF+, LT Maps, Open Call..., and CTF games where nobody touched a flag
    return None  # untyped without flags, DM, Rabbit and other one-offs
def kill_points(row): return sum(KILL_WEIGHT.get(w, 0) * kd[0] for w, kd in (row.get("Weapons") or {}).items())
def performance(mode, rows):
    # CTF and the objective modes: the stats scripts' rating. In C&H and D&D that is kills, deaths, suicides and team
    # kills only: the recordings don't say who took a tower or blew up an objective.
    if mode == "CTF" or mode in OBJECTIVE.values(): return sum((row.get("Rating") or 0) + (row.get("FlagMs") or 0) / 1000 for row in rows)
    if mode == "Team Rabbit": return sum(TR_KILL_SHARE * kill_points(row) + (row.get("FlagMs") or 0) / 1000 for row in rows)
    if mode == "Duel": return sum((row.get("DuelWins") or 0) - (row.get("DuelLosses") or 0) for row in rows)
    return sum(kill_points(row) - 2 * (row.get("Deaths") or 0) - 5 * ((row.get("Suicides") or 0) + (row.get("TeamKills") or 0)) for row in rows)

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
        on_team = sum((row.get("TeamMs") or {}).get(str(team), 0) for row in rows)
        mode = mode_of(m)
        # Rated: a dated game of a rated mode, 10 minutes or more, on one team for half of it or more, and not idle.
        if mode and m["date"] and m["ms"] >= MIN_GAME_MS and on_team * 2 >= m["ms"] and any(row.get(s) for row in rows for s in ACTIVE):
            m.setdefault("rated", {})[k] = (team, performance(mode, rows) * m["ms"] / on_team)
def display(k): return players[k]["names"].most_common(1)[0][0]

# Clans: a tag (as review.py reads tags: "[E5]", "NOVA|", "|5150|") worn by 2+ players on one team plays as the clan, and
# the team's result is the clan's. Worn by 2+ on both teams (a clan split up in a pub) isn't a clan game for either.
CLAN_GAMES = 3  # clan games before a tag gets a page
# Reports from clan pages (flags.js), in the answers files: a tag that's the same clan as another joins it; one that
# isn't a clan, or a name that isn't in it, is left out.
# ponytail: every report counts and none can be taken back; votes like the name answers' if people start to disagree.
clan_reports = [d for f in r["files"] for d in r["read_lines"](f) if "clan" in d]
same_clan = {d["clan"]: d["same_as"] for d in clan_reports if d.get("same_as") and d["same_as"] != d["clan"]}
def clan_of(t):
    seen = set()
    while t in same_clan and t not in seen: seen.add(t); t = same_clan[t]  # a loop of reports stops where it closes
    return t
not_clan = {clan_of(d["clan"]) for d in clan_reports if d.get("not_clan")}
not_member = {(clan_of(d["clan"]), d["not_member"]) for d in clan_reports if d.get("not_member")}
# A clan is its tag as written, brackets and all: "*S*", ">s<", "=s=", "[S]" and "|S" are five clans, though review.py
# reads them all as "s" (right for telling players apart, wrong for clans: Choontak, 2026-12-06). Case, an edge "-",
# "_", "." or "~" ("-=VuP=-" is "=VuP="), and side ("|S" at the end, "S|" at the start) don't count.
def shape(name, t):  # -> (clan key, the tag as this name writes it)
    if not re.search(r"[0-9A-Za-z]", t): return t, t  # symbols only: review.py keeps those as written already
    word = ("(?<![0-9A-Za-z])" if t[0].isalnum() else "") + re.escape(t) + ("(?![0-9A-Za-z])" if t[-1].isalnum() else "")
    hit = re.search(r"([^\w\s]*)(" + word + r")([^\w\s]*)", name, re.I)
    if not hit: return t, t
    pre, core, post = hit.group(1).lstrip("-_.~"), hit.group(2).lower(), hit.group(3).rstrip("-_.~")
    def mirror(x): return x[::-1].translate(r["MIRROR"])
    return min(pre + core + post, mirror(post) + core + mirror(pre)), hit.group(0)
shapes_cache = {}
def shapes(name):  # clan key -> as written
    if name not in shapes_cache: shapes_cache[name] = dict(shape(name, t) for t in r["tags_of"](name))
    return shapes_cache[name]
def clan_teams(m):  # clan key -> (team, names wearing it there)
    sides = collections.defaultdict(lambda: collections.defaultdict(set))
    for row in m["rows"]:
        if person(row["Name"]) is not None:
            for t in {clan_of(t) for t in shapes(row["Name"])}:
                if t not in not_clan and (t, row["Name"]) not in not_member: sides[t][row["Team"]].add(row["Name"])
    out = {}
    for t, by_team in sides.items():
        worn = [(team, ns) for team, ns in by_team.items() if len(ns) >= 2]
        if len(worn) == 1: out[t] = worn[0]
    return out
def result(m, team):
    if len(m["scores"]) != 2 or str(team) not in m["scores"]: return ""
    a = m["scores"][str(team)]; b = next(v for kk, v in m["scores"].items() if kk != str(team))
    return "W" if a > b else "L" if a < b else "T"
clan_games = collections.defaultdict(list)  # tag -> [(match, team, result, names)]
for m in kept:
    for t, (team, ns) in clan_teams(m).items(): clan_games[t].append((m, team, result(m, team), ns))
clans = {t: g for t, g in clan_games.items() if len(g) >= CLAN_GAMES}
spelled = collections.defaultdict(collections.Counter)  # tag -> how names write it, brackets and all ("[E5]", "=X=")
player_clans = collections.defaultdict(collections.Counter)  # person -> tag -> clan games
for t, g in clans.items():
    for m, team, res, ns in g:
        for n in ns:
            for key, raw in shapes(n).items():  # a joined clan's other spellings count too
                if clan_of(key) == t: spelled[t][raw] += 1
        for k in {person(n) for n in ns}: player_clans[k][t] += 1
def clan_name(t): return spelled[t].most_common(1)[0][0] if spelled[t] else t

# Ratings, part 2: Glicko-2 (Glickman, "Example of the Glicko-2 system"), one pool per mod and mode ("Base CTF", "TR
# Team Rabbit"), a calendar month per rating period. As in QLStats, every player meets every player of the other team
# (not teammates): the higher performance wins, within 5% is a draw, and each pairing is weighted so a game counts once.
# The team's win or loss doesn't count by itself.
TAU, SCALE, START = 0.5, 173.7178, (1500.0, 350.0, 0.06)
def glicko2(r, rd, vol, results):
    """One rating period: results are (opponent rating, opponent RD, score 1/0.5/0[, weight]). Returns (rating, RD, volatility).
    A weight scales how much a result counts as evidence (1 if left out)."""
    mu, phi = (r - 1500) / SCALE, rd / SCALE
    g = lambda p: 1 / math.sqrt(1 + 3 * p * p / math.pi ** 2)
    gs = [(g(rdj / SCALE), (rj - 1500) / SCALE, s, w) for rj, rdj, s, w in ((*x, 1)[:4] for x in results)]
    es = [1 / (1 + math.exp(-gj * (mu - muj))) for gj, muj, _, _ in gs]
    v = 1 / sum(w * gj * gj * e * (1 - e) for (gj, _, _, w), e in zip(gs, es))
    delta = v * sum(w * gj * (s - e) for (gj, _, s, w), e in zip(gs, es))
    a = math.log(vol * vol)
    f = lambda x: math.exp(x) * (delta ** 2 - phi ** 2 - v - math.exp(x)) / (2 * (phi ** 2 + v + math.exp(x)) ** 2) - (x - a) / TAU ** 2
    lo = a; hi = math.log(delta ** 2 - phi ** 2 - v) if delta ** 2 > phi ** 2 + v else next(a - k * TAU for k in itertools.count(1) if f(a - k * TAU) >= 0)
    flo, fhi = f(lo), f(hi)
    while abs(hi - lo) > 1e-6:
        c = lo + (lo - hi) * flo / (fhi - flo); fc = f(c)
        if fc * fhi <= 0: lo, flo = hi, fhi
        else: flo /= 2
        hi, fhi = c, fc
    vol = math.exp(lo / 2)
    phi = 1 / math.sqrt(1 / (phi * phi + vol * vol) + 1 / v)
    mu += phi * phi * sum(w * gj * (s - e) for (gj, _, s, w), e in zip(gs, es))
    return 1500 + SCALE * mu, SCALE * phi, vol
def month_of(date): return int(date[:4]) * 12 + int(date[5:7]) - 1
def outcome(a, b): return 0.5 if abs(a - b) <= 0.05 * max(abs(a), abs(b)) else 1 if a > b else 0
rating = {}   # (person, pool) -> [rating, RD, volatility, last month played]
history = collections.defaultdict(list)  # (person, pool) -> [(month, rating, RD, games that month)]
periods = collections.defaultdict(list); pool_mod = {}
for m in kept:
    m["ffa"] = mode_of(m) in FFA  # 2+ players for everyone against everyone, else 2+ teams
    if len(m.get("rated", {})) >= 2 if m["ffa"] else len({team for team, _ in m.get("rated", {}).values()}) >= 2:
        m["pool"] = f'{m["mod"]} {mode_of(m)}'; pool_mod[m["pool"]] = m["mod"]
        periods[(m["pool"], month_of(m["date"]))].append(m)
for (pool, month), ms in sorted(periods.items(), key=lambda x: x[0][1]):
    def before(k):  # as the month starts: RD grows by the volatility for each month not played, up to the start value
        r, rd, vol, last = rating.get((k, pool), (*START, month - 1))
        return r, min(START[1], math.sqrt(rd * rd + (month - 1 - last) * (SCALE * vol) ** 2)), vol
    pre = {k: before(k) for m in ms for k in m["rated"]}
    for m in ms: m["glicko_pre"] = {k: pre[k][:2] for k in m["rated"]}  # for backtest.py: ratings before the game
    results = collections.defaultdict(list); played = collections.Counter()
    for m in ms:
        for k, (team, perf) in m["rated"].items():
            played[k] += 1
            opp = [(o, p) for o, (t, p) in m["rated"].items() if (o != k if m["ffa"] else t != team)]
            # Each opponent is 1/len(opp) of a result: the pairings in one game aren't independent evidence, so a game
            # counts once however many opponents there were (unweighted, 10 games of 5v5 left RD as low as 50 games would).
            results[k] += [(*pre[o][:2], outcome(perf, p), 1 / len(opp)) for o, p in opp]
    for k, got in results.items():
        nr, nrd, nvol = glicko2(*pre[k], got)
        rating[(k, pool)] = [nr, nrd, nvol, month]; history[(k, pool)].append((month, nr, nrd, played[k]))
rated_pools = collections.defaultdict(list)
for k, pool in history: rated_pools[k].append(pool)

# The other ranking: TrueSkill (Herbrich, Minka and Graepel 2007) on team results alone, in the same pools and with the
# same players, one game at a time in date order. Two teams have an exact closed form, so no factor graph is needed.
# Defaults as the trueskill package has them: mu 25, sigma 25/3, beta sigma/2, tau sigma/100, 10% draws.
TS_MU, TS_SIGMA = 25.0, 25 / 3; TS_BETA, TS_TAU, TS_DRAW = TS_SIGMA / 2, TS_SIGMA / 100, 0.10
NORMAL = statistics.NormalDist()
def trueskill(win, lose, drawn=False):
    """One game: win and lose are lists of [mu, sigma], updated in place (on a draw the order doesn't matter)."""
    for p in win + lose: p[1] = math.sqrt(p[1] ** 2 + TS_TAU ** 2)
    n = len(win) + len(lose)
    c = math.sqrt(sum(p[1] ** 2 for p in win + lose) + n * TS_BETA ** 2)
    t = (sum(p[0] for p in win) - sum(p[0] for p in lose)) / c
    e = NORMAL.inv_cdf((TS_DRAW + 1) / 2) * math.sqrt(n) * TS_BETA / c
    if drawn:
        a, b = e - abs(t), -e - abs(t); den = NORMAL.cdf(a) - NORMAL.cdf(b)
        v = (NORMAL.pdf(b) - NORMAL.pdf(a)) / den * (-1 if t < 0 else 1); w = v * v + (a * NORMAL.pdf(a) - b * NORMAL.pdf(b)) / den
    else:
        v = NORMAL.pdf(t - e) / NORMAL.cdf(t - e); w = v * (v + t - e)
    for sign, team in ((1, win), (-1, lose)):
        for p in team:
            p[0] += sign * p[1] ** 2 / c * v
            p[1] = math.sqrt(p[1] ** 2 * max(1 - p[1] ** 2 / c ** 2 * w, 1e-4))
ts = {}  # (person, pool) -> [mu, sigma, games]
for m in sorted((m for ms in periods.values() for m in ms), key=lambda m: (m["date"], m["id"])):
    teams = collections.defaultdict(list)
    for k, (team, _) in m["rated"].items(): teams[str(team)].append(ts.setdefault((k, m["pool"]), [TS_MU, TS_SIGMA, 0]))
    if len(teams) != 2 or set(teams) != set(m["scores"]): continue  # no result for both teams
    m["ts_pre"] = {k: tuple(ts[(k, m["pool"])]) for k in m["rated"]}  # for backtest.py: [mu, sigma, games] before the game
    (ta, a), (tb, b) = teams.items()
    if m["scores"][ta] < m["scores"][tb]: a, b = b, a
    trueskill(a, b, m["scores"][ta] == m["scores"][tb])
    for p in a + b: p[2] += 1
ts = {key: v for key, v in ts.items() if v[2]}  # everyone here is in a Glicko pool too: same players, same games
def ts_skill(k, pool): return ts[(k, pool)][0] - 3 * ts[(k, pool)][1]  # the usual conservative estimate

# Pages.
def page(title, body, depth):
    up = "../" * depth
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(title)} · Tribes 1 stats</title><link rel="stylesheet" href="{up}stats.css"></head><body>'
            f'<header><a class="logo" href="{up}index.html">Tribes 1 stats</a><a href="{up}players.html">Players</a>'
            f'<a href="{up}matches.html">Matches</a><a href="{up}clans.html">Clans</a><a href="{up}servers.html">Servers</a><a href="{up}mods.html">Mods</a><a href="{up}ratings.html">Ratings</a><a href="{up}ratings-25.html">Ratings 25+</a><a href="{up}{"../" if STATS else ""}{REVIEW + "/" if REVIEW else ""}index.html">Help sort who\'s who</a></header>'
            f'<main>{body}</main><script src="{up}sort.js" defer></script></body></html>\n')
def name_html(n, depth):
    k = person(n); text = f'<span class="name">{esc(n)}</span>'
    if k is not None and k in players: return f'<a href="{"../" * depth}p/{page_id(k)}.html">{text}</a>'
    return text + (' <span class="muted">(bot)</span>' if BOT.match(n) else "")  # a bot, or only ever watching
def server_id(host): return hashlib.sha1(host.encode("utf-8")).hexdigest()[:10]
def server_html(host, depth):
    return f'<a href="{"../" * depth}s/{server_id(host)}.html">{esc(host) or "?"}</a>'
def mod_html(mod, depth): return f'<a href="{"../" * depth}mod/{server_id(mod)}.html">{esc(mod)}</a>'
def clan_html(t, depth): return f'<a href="{"../" * depth}c/{server_id(t)}.html">{esc(clan_name(t))}</a>'
def pool_html(pool, depth): return mod_html(pool_mod[pool], depth) + " " + esc(pool[len(pool_mod[pool]) + 1:])
def ym(month): return f"{month // 12}-{month % 12 + 1:02d}"
MIN_RATED = 10  # rated games in a pool before a player is ranked in it
SEASONED = 25  # the stricter list on its own page: fewer players, but every rating rests on a real record
def rated_games(k, mod): return sum(h[3] for h in history[(k, mod)])
def peak(k, mod): return max(history[(k, mod)], key=lambda h: h[1])
def ranked_in(mod, least=MIN_RATED):  # by rating minus twice the RD: a high rating from a few games doesn't top the list
    return sorted((k for (k, md) in rating if md == mod and rated_games(k, md) >= least),
                  key=lambda k: -(rating[(k, mod)][0] - 2 * rating[(k, mod)][1]))
def rating_table(mod, depth, limit, least=MIN_RATED):  # both rankings; the "Rank by" switch shows one (TrueSkill without script)
    who = ranked_in(mod, least)[:limit]
    by_ts = sorted((k for (k, md) in ts if md == mod and ts[(k, md)][2] >= least), key=lambda k: -ts_skill(k, mod))[:limit]
    return ('<div class="tw by-glicko"><table class="data"><tr><th>#</th><th>Player</th><th>Rating</th><th>RD</th><th>Peak</th><th>Rated games</th>'
            '<th>Last rated</th></tr>' + "".join(
                f'<tr><td>{i}</td><td>{name_html(display(k), depth)}</td><td>{rating[(k, mod)][0]:.0f}</td><td>{rating[(k, mod)][1]:.0f}</td>'
                f'<td>{peak(k, mod)[1]:.0f} <span class="muted">({ym(peak(k, mod)[0])})</span></td><td>{rated_games(k, mod)}</td>'
                f'<td>{ym(rating[(k, mod)][3])}</td></tr>' for i, k in enumerate(who, 1)) + "</table></div>"
            '<div class="tw by-trueskill"><table class="data"><tr><th>#</th><th>Player</th><th>Skill (μ − 3σ)</th><th>μ</th><th>σ</th>'
            '<th>Games</th></tr>' + "".join(
                f'<tr><td>{i}</td><td>{name_html(display(k), depth)}</td><td>{ts_skill(k, mod):.1f}</td><td>{ts[(k, mod)][0]:.1f}</td>'
                f'<td>{ts[(k, mod)][1]:.1f}</td><td>{ts[(k, mod)][2]}</td></tr>' for i, k in enumerate(by_ts, 1)) + "</table>"
            + ("" if by_ts else '<p class="muted">No TrueSkill list here: it needs two teams and a result.</p>') + "</div>")
def pool_list(pool, depth, limit):  # a pool where nobody has MIN_RATED games yet shows everyone rated, marked as such
    if ranked_in(pool): return rating_table(pool, depth, limit)
    return (f'<p class="muted">Nobody has {MIN_RATED} rated games here yet; everyone rated so far, so these ratings are '
            'provisional:</p>' + rating_table(pool, depth, limit, 1))
RANK_BY = ('<p class="rank-by">Rank by: <button type="button" data-pick="trueskill">TrueSkill</button>'
           '<button type="button" data-pick="glicko">Glicko-2</button></p>')
def mins(ms): return f"{ms / 60000:.0f}"
def title_of(m): return m["source"][0] or m["id"]
def result_of(m):  # the winner in bold
    best = max(m["scores"].values(), default=None); won = list(m["scores"].values()).count(best) == 1
    return " – ".join((f"<b>{x}</b>" if won and s == best else x) for t, s in sorted(m["scores"].items())
                      for x in [f"{esc(m['teams'][int(t)] if int(t) < len(m['teams']) else 'Team ' + t)} {s}"])

out = SITE / STATS if STATS else SITE
if SITE.exists(): shutil.rmtree(SITE)
(out / "m").mkdir(parents=True); (out / "p").mkdir(); (out / "s").mkdir(); (out / "mod").mkdir(); (out / "c").mkdir()
shutil.copy(here / "stats.css", out / "stats.css"); shutil.copy(here / "sort.js", out / "sort.js"); shutil.copy(here / "flags.js", out / "flags.js")
for f in ("index.html", "candidates.json", "decisions.jsonl"):
    if (here / f).exists(): (SITE / REVIEW).mkdir(parents=True, exist_ok=True); shutil.copy(here / f, SITE / REVIEW / f)

for m in kept:
    body = [f'<h1>{esc(m["mission"])} <span class="muted">{esc(m["type"])}</span></h1>',
            f'<p class="lead">{result_of(m) or "No score recorded"}</p><table class="kv">',
            *(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in [
                ("Server", server_html(m["host"], 1)), ("Mod", mod_html(m["mod"], 1)), ("Server mods", esc(m["mods"])), ("Date", m["date"]), ("Length", mins(m["ms"]) + " min"),
                ("Recorded by", name_html(m["recorder"], 1) if m["recorder"] else "?"),
                ("Demo file", f'<a href="{esc(urllib.parse.quote(m["source"][1], safe=":/"))}">{esc(m["source"][0])}</a>' if m["source"][1] else "?")] if v),
            "</table>"]
    if m["copies"]:
        body.append(f'<p class="muted">Also recorded by {len(m["copies"])} other demo(s), counted once: '
                    + ", ".join(esc(c["source"][0] or c["id"]) for c in m["copies"]) + "</p>")
    for team in sorted({row["Team"] for row in m["rows"]}):
        rows = sorted((row for row in m["rows"] if row["Team"] == team), key=lambda row: -(row.get("Score") or 0))
        tname = m["teams"][team] if team < len(m["teams"]) else f"Team {team}"
        won_label = ""
        if len(m["scores"]) == 2 and str(team) in m["scores"]:
            a = m["scores"][str(team)]; b = next(v for kk, v in m["scores"].items() if kk != str(team))
            won_label = f' <span class="{"won" if a > b else "lost" if a < b else "muted"}">{"Won" if a > b else "Lost" if a < b else "Tied"} {a}–{b}</span>'
        body.append(f'<h2>{esc(tname)}{won_label}</h2><div class="tw"><table class="data"><tr><th>Player</th>'
                    + "".join(f"<th>{s}</th>" for s in STAT) + "<th>Flag min</th><th>Min</th></tr>")
        body += [f"<tr><td>{name_html(row['Name'], 1)}</td>" + "".join(f"<td>{row.get(s) or 0}</td>" for s in STAT)
                 + f"<td>{mins(row.get('FlagMs') or 0)}</td><td>{mins(sum((row.get('TeamMs') or {}).values()))}</td></tr>" for row in rows]
        body.append('<tr class="total"><td>Team total</td>' + "".join(f"<td>{sum(row.get(s) or 0 for row in rows)}</td>" for s in STAT)
                    + f"<td>{mins(sum(row.get('FlagMs') or 0 for row in rows))}</td><td></td></tr></table></div>")
    (out / "m" / f"{m['id']}.html").write_text(page(f"{m['mission']} · {title_of(m)}", "".join(body), 1), encoding="utf-8")

groupmates = collections.defaultdict(set)  # names that might be the same player, not yet answered
for ns in r["cands"]:
    for a, b in itertools.combinations(ns, 2):
        ka, kb = person(a), person(b)
        if ka in players and kb in players and ka != kb and r["answer"]((a, b)) != "different": groupmates[ka].add(b); groupmates[kb].add(a)
for k, pl in players.items():
    t, n = pl["tot"], len(pl["games"])
    common = [x for x, _ in pl["names"].most_common()]
    kinds = {how.get(x) for x in common}
    flag = (lambda x: f' <button type="button" class="flag" data-name="{esc(x)}" title="Report that this name is a different player">not this player</button>'
            ) if len(common) > 1 else (lambda x: "")
    names = "".join(f"<li>{name_html(x, 1)} <span class='muted'>({c} game{'s' * (c != 1)}{', ' + how[x] if how.get(x) else ''})</span>{flag(x)}</li>"
                    for x, c in pl["names"].most_common())
    # Reports (flags.js): a wrong name, or this player as someone else's smurf, saved with the review page's answers.
    report = (f'<div id="report" class="report" data-main="{esc(common[0])}" data-second="{esc(common[1] if len(common) > 1 else "")}" '
              f'data-names="{esc(json.dumps(common, ensure_ascii=False))}"><p>Know better? <input id="report-by" placeholder="Your name"> '
              '<input id="report-note" placeholder="How you know (optional)"> <button type="button" id="smurf-open">Report smurf</button></p>'
              '<p id="smurf-form" hidden>This player is also <input id="smurf-name" list="smurf-names" placeholder="their name in these stats">'
              '<datalist id="smurf-names"></datalist> <button type="button" id="smurf-save">Report</button></p>'
              '<p id="report-status" class="muted"></p><p id="report-sent" hidden><span id="report-count"></span> '
              '<button type="button" id="report-download">Download them</button> and send the file in, as from the review page.</p></div>'
              '<script src="../flags.js" defer></script>')
    body = [f'<h1><span class="name">{esc(display(k))}</span></h1>',
            f'<p class="lead">{n} game{"s" * (n != 1)} · {pl["wlt"]["W"]} won, {pl["wlt"]["L"]} lost, {pl["wlt"]["T"]} tied · '
            f'{t["Kills"]} kills, {t["Deaths"]} deaths · {t["Caps"]} caps · {mins(t["TeamMs"])} minutes played</p>',
            "<h2>Names</h2><ul>" + names + "</ul>",
            # Only what this page shows: the labels in use, and the flag buttons when there are any.
            '<p class="muted">' + " ".join(s for s, show in [
                ("<b>Confirmed</b> means someone who knows the player said these names are theirs.", "confirmed" in kinds),
                ("<b>Assumed</b> means the names were matched automatically, for example a reconnect or the same name with "
                 "a different clan tag.", "assumed" in kinds),
                ("If one of these names belongs to someone else, click \"not this player\" next to it.", len(common) > 1)] if show)
            + ' You can help sort out who\'s who on the <a href="../' + ("../" if STATS else "") + (REVIEW + "/" if REVIEW else "")
            + 'index.html">review page</a>.</p>' + report]
    if player_clans[k]:
        body.append("<h2>Clans</h2><p>" + ", ".join(f'{clan_html(t, 1)} <span class="muted">({c} game{"s" * (c != 1)})</span>'
                                                   for t, c in player_clans[k].most_common()) + "</p>")
    if groupmates[k]:
        body.append("<h2>Maybe also</h2><p>Names that look alike, not answered yet: "
                    + ", ".join(name_html(x, 1) for x in sorted(groupmates[k])) + "</p>")
    body.append('<h2>Totals</h2><div class="tw"><table class="data"><tr>' + "".join(f"<th>{s}</th>" for s in STAT)
                + "<th>Flag min</th></tr><tr>" + "".join(f"<td>{t[s]}</td>" for s in STAT) + f"<td>{mins(t['FlagMs'])}</td></tr></table></div>")
    body.append('<h2>By mod</h2><div class="tw"><table class="data"><tr><th>Mod</th><th>Games</th><th>Won</th><th>Lost</th><th>Tied</th>'
                "<th>Kills</th><th>Deaths</th><th>Caps</th></tr>"
                + "".join(f'<tr><td>{mod_html(mod, 1)}</td>' + "".join(f"<td>{c[s]}</td>" for s in ("games", "W", "L", "T", "Kills", "Deaths", "Caps")) + "</tr>"
                          for mod, c in sorted(pl["bymod"].items(), key=lambda x: -x[1]["games"])) + "</table></div>")
    mine = sorted(rated_pools[k], key=lambda mod: -rated_games(k, mod))
    if mine:
        def ts_cells(mod):
            if (k, mod) not in ts: return '<td>–</td><td>–</td>'
            return f'<td>{ts_skill(k, mod):.1f} <span class="muted">({ts[(k, mod)][0]:.1f} ± {ts[(k, mod)][1]:.1f})</span></td><td>{ts[(k, mod)][2]}</td>'
        body.append('<h2>Ratings</h2><p class="muted">One per mod and game mode: TrueSkill from team wins and losses alone, '
                    'Glicko-2 from how each game went against every opponent. See <a href="../ratings.html">how</a>.</p>'
                    '<div class="tw"><table class="data"><tr><th>Mod</th><th>TrueSkill (μ ± σ)</th><th>TrueSkill games</th>'
                    '<th>Glicko-2</th><th>RD</th><th>Peak</th><th>Rated games</th><th>Last rated</th></tr>'
                    + "".join(f'<tr><td>{pool_html(mod, 1)}</td>{ts_cells(mod)}<td>{rating[(k, mod)][0]:.0f}</td><td>{rating[(k, mod)][1]:.0f}</td>'
                              f'<td>{peak(k, mod)[1]:.0f} <span class="muted">({ym(peak(k, mod)[0])})</span></td><td>{rated_games(k, mod)}</td>'
                              f'<td>{ym(rating[(k, mod)][3])}</td></tr>' for mod in mine) + "</table></div>")
        for mod in mine:
            body.append(f'<details><summary>{esc(mod)} rating by month</summary><div class="tw"><table class="data"><tr><th>Month</th>'
                        "<th>Rating</th><th>RD</th><th>Games</th></tr>" + "".join(f"<tr><td>{ym(mo)}</td><td>{r_:.0f}</td><td>{rd_:.0f}</td><td>{n_}</td></tr>"
                                                                                  for mo, r_, rd_, n_ in history[(k, mod)]) + "</table></div></details>")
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
        + (RANK_BY if mod in pool_mod.values() else "")
        + "".join(f'<h2>{esc(pool[len(mod) + 1:])} ratings</h2><p class="muted">By TrueSkill μ − 3σ, or by Glicko-2 '
                  f'rating minus twice the RD. <a href="../ratings.html">How ratings work</a>.</p>' + pool_list(pool, 1, 50)
                  for pool in sorted(pool_mod) if pool_mod[pool] == mod)
        + '<h2>Players</h2><div class="tw"><table class="data"><tr><th>Player</th><th>Games</th><th>Won</th><th>Lost</th><th>Kills</th><th>Deaths</th><th>Caps</th></tr>'
        + "".join(f'<tr><td>{name_html(display(k), 1)}</td>' + "".join(f"<td>{players[k]['bymod'][mod][s]}</td>" for s in ("games", "W", "L", "Kills", "Deaths", "Caps"))
                  + "</tr>" for k in who[:50]) + "</table></div>"
        + (f'<p class="muted">Top 50 of {len(who)}.</p>' if len(who) > 50 else "") + "<h2>Games</h2>" + match_rows(ms, 1), 1), encoding="utf-8")
(out / "mods.html").write_text(page("Mods", f"<h1>Mods</h1><p>{len(by_mod)} mods, by games. Base is plain base physics and rules; "
    "LT and TR run on base physics but count as their own mods. Admin, skin and stats add-ons don't change the mod.</p>"
    '<div class="tw"><table class="data"><tr><th>Mod</th><th>Games</th><th>Players</th><th>Most played map</th></tr>'
    + "".join(f'<tr><td>{mod_html(mod, 0)}</td><td>{len(ms)}</td><td>{server_people(ms)}</td>'
              f'<td>{esc(collections.Counter(m["mission"] for m in ms).most_common(1)[0][0])}</td></tr>'
              for mod, ms in sorted(by_mod.items(), key=lambda x: (-len(x[1]), x[0].lower()))) + "</table></div>", 0), encoding="utf-8")
WORD = {"W": "Won", "L": "Lost", "T": "Tied", "": "–"}
def wlt_cells(c): return f'<td>{c["W"]}</td><td>{c["L"]}</td><td>{c["T"]}</td>'
for t, g in clans.items():
    g = sorted(g, key=lambda x: x[0]["date"] or "0", reverse=True)
    c = collections.Counter(res for _, _, res, _ in g)
    who = collections.defaultdict(lambda: {"games": collections.Counter(), "names": collections.Counter()})
    bymod = collections.defaultdict(collections.Counter)
    for m, team, res, ns in g:
        bymod[m["mod"]].update({"games": 1, res: 1})
        for n in ns: who[person(n)]["names"][n] += 1
        for k in {person(n) for n in ns}: who[k]["games"].update({"games": 1, res: 1})
    dates = sorted(m["date"] for m, *_ in g if m["date"])
    body = [f'<h1>{esc(clan_name(t))}</h1><p class="lead">{len(g)} clan game{"s" * (len(g) != 1)} · {c["W"]} won, {c["L"]} lost, '
            f'{c["T"]} tied · {len(who)} members' + (f' · {dates[0][:4]}–{dates[-1][:4]}' if dates else "") + "</p>"
            '<p class="muted">A clan game: 2 or more players wearing the tag on one team (not both). Members: everyone who '
            'wore it in one. <a href="../clans.html">All clans</a>. Wrong? Flag a name that isn\'t in this clan, or report it below.</p>'
            # Reports (flags.js), saved with the review page's answers like a player page's.
            f'<div id="report" class="report" data-clan="{esc(t)}" data-label="{esc(clan_name(t))}"><p>Know better? '
            '<input id="report-by" placeholder="Your name"> <input id="report-note" placeholder="How you know (optional)"> '
            '<button type="button" id="smurf-open">Report duplicate</button> <button type="button" id="not-clan">Not a clan</button></p>'
            '<p id="smurf-form" hidden>The same clan as <input id="smurf-name" list="smurf-names" placeholder="the other tag">'
            '<datalist id="smurf-names"></datalist> <button type="button" id="smurf-save">Report</button></p>'
            '<p id="report-status" class="muted"></p><p id="report-sent" hidden><span id="report-count"></span> '
            '<button type="button" id="report-download">Download them</button> and send the file in, as from the review page.</p></div>'
            '<script src="../flags.js" defer></script>',
            '<h2>Members</h2><div class="tw"><table class="data"><tr><th>Player</th><th>Games</th><th>Won</th><th>Lost</th>'
            '<th>Tied</th><th>As</th></tr>' + "".join(
                f'<tr><td>{name_html(display(k), 1)}</td><td>{w["games"]["games"]}</td>{wlt_cells(w["games"])}'
                "<td>" + ", ".join(f'{esc(n)} <button type="button" class="flag" data-name="{esc(n)}" title="Report that this name '
                                   f'isn\'t in this clan">not in clan</button>' for n, _ in w["names"].most_common()) + "</td></tr>"
                for k, w in sorted(who.items(), key=lambda x: (-x[1]["games"]["games"], display(x[0]).lower()))) + "</table></div>",
            '<h2>By mod</h2><div class="tw"><table class="data"><tr><th>Mod</th><th>Games</th><th>Won</th><th>Lost</th><th>Tied</th></tr>'
            + "".join(f'<tr><td>{mod_html(mod, 1)}</td><td>{x["games"]}</td>{wlt_cells(x)}</tr>'
                      for mod, x in sorted(bymod.items(), key=lambda x: -x[1]["games"])) + "</table></div>",
            '<h2>Games</h2><div class="tw"><table class="data"><tr><th>Game</th><th>Date</th><th>Map</th><th>Mod</th><th>Server</th>'
            '<th>Clan</th><th>Result</th><th>Clan players</th></tr>' + "".join(
                f'<tr><td><a href="../m/{m["id"]}.html">{esc(title_of(m))}</a></td><td>{m["date"]}</td><td>{esc(m["mission"])}</td>'
                f'<td>{mod_html(m["mod"], 1)}</td><td>{server_html(m["host"], 1)}</td>'
                f'<td><span class="{ {"W": "won", "L": "lost"}.get(res, "muted") }">{WORD[res]}</span></td><td>{result_of(m)}</td><td>{len(ns)}</td></tr>'
                for m, team, res, ns in g) + "</table></div>"]
    (out / "c" / f"{server_id(t)}.html").write_text(page(clan_name(t), "".join(body), 1), encoding="utf-8")
(out / "clans.json").write_text(json.dumps([[t, clan_name(t), len(g)] for t, g in sorted(clans.items(), key=lambda x: -len(x[1]))],
                                           ensure_ascii=False), encoding="utf-8")  # for flags.js: [tag, shown name, games]
def clan_members(t): return len({person(n) for *_, ns in clans[t] for n in ns})
def win_pct(c): return f'{100 * c["W"] / n:.0f}' if (n := c["W"] + c["L"] + c["T"]) else "–"  # ties count as games
(out / "clans.html").write_text(page("Clans", f"<h1>Clans</h1><p>{len(clans)} clans with {CLAN_GAMES}+ clan games: games where 2 or "
    "more players on one team wore the tag (and not 2 or more on the other team too). The team's result is the clan's. A "
    "tag is read as written, brackets and all, so [S] and *S* are two clans; one clan written two ways shows as two: report it "
    "as a duplicate on its page, or report a tag that isn't a clan.</p>"
    '<div class="tw"><table class="data"><tr><th>Clan</th><th>Games</th><th>Won</th><th>Lost</th><th>Tied</th><th>Win %</th>'
    '<th>Members</th><th>Last seen</th></tr>' + "".join(
        f'<tr><td>{clan_html(t, 0)}</td><td>{len(g)}</td>{wlt_cells(c)}<td>{pct}</td><td>{clan_members(t)}</td>'
        f'<td>{max((m["date"] for m, *_ in g if m["date"]), default="")}</td></tr>'
        for t, g in sorted(clans.items(), key=lambda x: (-len(x[1]), clan_name(x[0]).lower()))
        for c in [collections.Counter(x[2] for x in g)] for pct in [win_pct(c)]) + "</table></div>", 0), encoding="utf-8")
rated_n = collections.Counter(m["pool"] for ms in periods.values() for m in ms)
weights = ", ".join(f"{w} kill {v}" for w, v in KILL_WEIGHT.items())
(out / "ratings.html").write_text(page("Ratings", "<h1>Ratings</h1>"
    "<p>Two ratings, kept apart for each mod and game mode: Base CTF, LT CTF, TR Team Rabbit and so on. A Base CTF "
    "rating says nothing about TR. The switch below picks which one the lists rank by.</p>"
    "<h2>TrueSkill</h2><p>TrueSkill only knows which team won, lost or tied each game (in date order, one game at a time). "
    "How a player played doesn't count, so it rewards being on winning teams. μ is the skill estimate (25 to start), σ the "
    f"uncertainty (8.3 to start); lists rank by μ − 3σ, among players with {MIN_RATED}+ games that had a result.</p>"
    "<h2>Glicko-2</h2><p>The same pools and players, rated on how each game went. Games are taken in date order, a calendar month at a time, so each player's rating has a "
    "history (on their page). The method is QLStats': each player gets a performance score for the game, and is then "
    "compared with every player on the other team, not with teammates. The higher score wins that pairing; within 5% "
    "is a draw. So a great game on a losing team still raises a rating, and the team's win or loss doesn't count by itself. "
    "The pairings are weighted so a game counts as one game however many opponents there were: against 5 opponents each "
    "pairing counts 1/5. Otherwise 10 games of 5v5 would count as 50 and make a new player's rating look far surer than it is.</p>"
    "<h2>Performance score</h2><ul>"
    f"<li><b>CTF</b> (CTF, CTFb, CTF+, LT and other flag games): the Tribes stats scripts' rating ($OldRatings): {weights}; "
    "carrier kill 45, cap 175, assist 125, grab, pickup and return 10, standoff return 25, death −2 (mortar death −1), "
    "suicide and team kill −5. Plus 1 a second carrying the flag.</li>"
    f"<li><b>Team Rabbit</b>: kills at a fifth of the weights above (a disc kill 5) plus 1 a second carrying the flag.</li>"
    "<li><b>Arena</b>: kills as above, death −2, suicide and team kill −5.</li>"
    "<li><b>C&amp;H, D&amp;D, Multiple Team</b>: the stats scripts' rating as for CTF. The recordings don't say who took a "
    "tower or destroyed an objective, so this is kills, deaths, suicides and team kills only.</li>"
    "<li><b>Duel</b> (DuelMOD servers): duels won minus duels lost. Everyone is compared with everyone else on the server, "
    "as there are no teams; for the same reason there is no TrueSkill list.</li></ul>"
    "<p>The score is scaled up for time missed (a player there for 3/4 of the game has it multiplied by 4/3). A game counts "
    "when it has a date and lasted 10 minutes or more; a player counts when on one team for half of it or more and not idle. "
    "Damage and midairs count in the new stats scripts, but recordings this old don't carry them. RD is the uncertainty: "
    "about ±2 RD around the rating. Glicko-2 lists show players with " + str(MIN_RATED) + "+ rated games, ranked by "
    "rating minus twice the RD.</p>"
    f'<p class="muted">{sum(rated_n.values()):,} of {len(kept):,} games rated; the rest have no date, are shorter than 10 '
    "minutes, or are a mode not rated (deathmatch, Rabbit and other one-offs). Only recorded games count, and recordings are a "
    "small, uneven sample of what was played.</p>"
    f'<p>Top 10 with {MIN_RATED}+ games below; <a href="ratings-25.html">top 50 with {SEASONED}+ games</a> on its own page.</p>' + RANK_BY
    + "".join(f'<h2>{pool_html(pool, 0)} <span class="muted">{rated_n[pool]} rated game{"s" * (rated_n[pool] != 1)}</span></h2>' + pool_list(pool, 0, 10)
              for pool in sorted(rated_n, key=lambda p: -rated_n[p])), 0), encoding="utf-8")
(out / "ratings-25.html").write_text(page(f"Ratings, {SEASONED}+ games", f"<h1>Ratings: {SEASONED}+ games</h1>"
    f'<p>The same ratings as on the <a href="ratings.html">Ratings page</a>, listing only players with {SEASONED} or more rated '
    "games in that mod and mode: top 50 by TrueSkill μ − 3σ, or by Glicko-2 rating minus twice the RD.</p>" + RANK_BY
    + "".join(f'<h2>{pool_html(pool, 0)} <span class="muted">{len(ranked_in(pool, SEASONED))} player{"s" * (len(ranked_in(pool, SEASONED)) != 1)}</span></h2>' + rating_table(pool, 0, 50, SEASONED)
              for pool in sorted(rated_n, key=lambda p: -rated_n[p]) if ranked_in(pool, SEASONED)), 0), encoding="utf-8")
# For game servers (autobalance, PLAN Phase 3): TrueSkill per pool, as of the last recorded game. backtest.py found it the
# better predictor of who wins. Each player: [mu, sigma, games, all names (most used first)].
pools_ts = collections.defaultdict(list)
for (k, pool), (mu, sigma, n) in sorted(ts.items(), key=lambda x: -x[1][2]):
    pools_ts[pool].append([round(mu, 3), round(sigma, 3), n, [x for x, _ in players[k]["names"].most_common()]])
(out / "ratings.json").write_text(json.dumps({"model": "TrueSkill", "mu": TS_MU, "sigma": TS_SIGMA, "beta": TS_BETA, "tau": TS_TAU,
                                              "draw": TS_DRAW, "pools": pools_ts}, ensure_ascii=False), encoding="utf-8")
# Search: one row per player, [shown name, page, games, all names (most used first)], most games first.
search = [[display(k), page_id(k), len(players[k]["games"]), [x for x, _ in players[k]["names"].most_common()]] for k in ranked]
(out / "names.json").write_text(json.dumps(search, ensure_ascii=False), encoding="utf-8")
(out / "index.html").write_text(page("Home", f"""<h1>Tribes 1 stats</h1>
<p class="lead">{len(kept):,} games and {len(players):,} players from {recordings:,} old demos
(TribesArchive and the TribalWar demo archive). One game recorded by several people counts once.</p>
<p><input id="q" type="search" placeholder="Find a player" autofocus></p><ul id="hits"></ul>
<div id="report" class="report" data-search><p>One player listed under several entries? Tick them (ticks stay while you search
again), then <input id="report-by" placeholder="Your name"> <input id="report-note" placeholder="How you know (optional)">
<button type="button" id="same-save" disabled>Mark as the same player</button> <button type="button" id="same-clear" hidden>Clear ticks</button></p>
<p id="same-picked" class="muted"></p><p id="report-status" class="muted"></p><p id="report-sent" hidden><span id="report-count"></span>
<button type="button" id="report-download">Download them</button> and send the file in, as from the review page.</p></div>
<script src="flags.js" defer></script>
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
    const tick = Object.assign(document.createElement("input"), {{type: "checkbox", className: "same", value: p[0], title: "Tick to mark as the same player",
                                                                  checked: !!(window.samePicked && window.samePicked.has(p[0]))}});
    a.href = "p/" + p[1] + ".html"; a.className = "name"; a.textContent = p[0];
    const also = p[3].filter(n => n !== p[0]);
    info.className = "muted";
    info.textContent = ` · ${{p[2]}} game${{p[2] === 1 ? "" : "s"}}` + (also.length ? ` · also ${{also.slice(0, 6).join(", ")}}${{also.length > 6 ? ` and ${{also.length - 6}} more` : ""}}` : "");
    li.append(tick, " ", a, info); return li; }}));
}};
</script>""", 0), encoding="utf-8")
print(f"{len(kept)} games ({len(matches) - len(kept)} extra recordings counted once), {len(players)} players -> {SITE}")
