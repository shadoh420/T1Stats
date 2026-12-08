"""Duplicate-name review on facts/ (T1DemoStuff PLAN.md, "Duplicate names"). Writes duplicates.md; merges nothing.

Usage: python -I review.py   (FACTS=<dir> OUT=<file.md> to review another set)

Clan tags:
- learned from teams: teammates in a match whose names share the same characters at the start or the end
  ("-mL- crisis", "-mL- danger"), up to a space or punctuation, are wearing a tag; a tag must be seen on at least
  MIN_TEAMS (demo, team) rosters, and needs a letter or digit or 2+ symbols (Crayons "())name))>", Arrows "--name-->");
- learned from one demo: two names playing at the same time that share a start or end with 3+ letters or digits and
  punctuation ("-K2-Gangstah-elm" / "-K2-Gangstah-hjO");
- joined tags: of a name's two parts split by "|" or "^", the part the player's teammates also wore, else a tag learned
  from teams, else the part paired with more names ("NoVA|WC", "|5150|DaBomb", "carn0va|5150|", "Epic^virus");
- unlearned symbol tags: 2+ bracket, arrow or line characters at either end (supporting evidence only);
- bracket-like groups anywhere: [..] (..) {..} <..> =..= |..|;
- a short pipe tag at either end, joined by a space or punctuation: "E|C-Army", "Fury E|C";
- dot tags ("...", ".:.") count as symbol tags; any run of 3+ dots is the same tag.
Name themes (Sticks "AgnoStick", Fish "SwordFish"): a capitalised 4+ letter ending shared by teammates on MIN_TEAMS
demos. Reported as possible clans; never stripped or used as a key.
Keys: a name without its learned tags and bracket groups, split into words on spaces, underscores and punctuation,
lowercased and joined; also joined without a first or last word that looks like an unlearned bare tag ("420 shadoh",
"sDt evolvo", "Elixir WR"): at most 5 characters, shorter than the rest, and digits, all capitals or a capital
after its first letter, so "Slick Rick" keeps "Rick". Names sharing any key are one candidate group.
Evidence, from each demo's slot-keyed roster events:
- strong same: a reconnect, X beside the server's X.N for under RECONNECT_MS (or a rename, which T1 doesn't send);
- strong different: both names playing at the same time, beyond a reconnect or a rejoin (shown in minutes);
- likely same: one name leaving within REJOIN_MS of a lookalike joining (a reconnect under a new name); or the same
  name once tags, case and spacing are gone, and either a shared tag (only spacing, case or the tag's position
  differs) or a clan switch (MIN_SWITCH+ players seen under the same two tag sets);
- supporting: shared clan tag, shared server.
"""
import collections, itertools, json, os, re
from pathlib import Path

here = Path(__file__).resolve().parent
MIN_TEAMS = 2
DECOR = set("()[]{}<>-=~*#|/\\:;^+.")  # "." for dot tags: "...", ".:." (Choontak, 2026-12-05)
# A short tag with a pipe inside at either end, joined to the name: "E|C-Army", "Fury E|C". Not "SlotR|NuTz" (the
# pipe joins two words) or "E|Cacophobia" (no separator after the tag, so the tag and name can't be told apart).
# Capitals and digits only, so "td|E-RoCk" is the tag "td" and the name "E-RoCk".
PIPE = re.compile(r"^\s*([0-9A-Z]{1,3}\*?\|[0-9A-Z]{1,3})(?=[^0-9A-Za-z|])|(?<=[^0-9A-Za-z|])([0-9A-Z]{1,3}\*?\|[0-9A-Z]{1,3})\s*$")  # and HF*|T
# Wrapped tags at either end: -W-, -TnT-, ^iG^, ^SC^, *IDK*.
WRAP = re.compile(r"^\s*([-^*?])[^\s\-^*?]{1,6}\1|([-^*?])[^\s\-^*?]{1,6}\2\s*$")  # and ?E?
# Away notes, not names: "Sharp|sitting", "ranus|laptop".
STATUS = {"afk", "away", "brb", "busy", "idle", "laptop", "sitting", "sleeping", "work", "phone", "eating"}
TAG_GROUP = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}|<[^>]*>|-=[^=]+=-|=[^=]+=|\|[^|]+\|")  # -=VuP=-
def unsuffix(name): return re.sub(r"\.\d+$", "", name)  # the server's duplicate-name suffix

# Pass 1: presence spans per demo, and each match's teams.
demos, rosters = [], []
FACTS = Path(os.environ.get("FACTS") or here / "facts")  # FACTS=<dir> OUT=<file.md> to review another set
for p in sorted(FACTS.glob("*.json")):
    f = json.loads(p.read_text(encoding="utf-8"))
    demo, end = p.stem[:12], f.get("Duration") or 0
    spans, open_, renames = [], {}, []
    for e in sorted((e for e in f["Events"] if e["Type"] in ("join", "leave", "rename")), key=lambda e: e["Ms"]):
        slot, ms = e.get("Client"), e["Ms"]
        if e["Type"] != "join" and slot in open_:
            n, since = open_.pop(slot); spans.append((n, since, ms))
        if e["Type"] != "leave": open_[slot] = (e["Player"], ms)
        if e["Type"] == "rename": renames.append((e["Other"], e["Player"]))
    for slot, (n, since) in open_.items(): spans.append((n, since, max(end, since)))
    # Playing spans: on a team (0+), not watching (-1). Only these count as two names playing at the same time.
    play, on = [], {}  # on: slot -> (name, team, since)
    for e in sorted((e for e in f["Events"] if e["Type"] in ("join", "leave", "rename", "team")), key=lambda e: e["Ms"]):
        slot, ms, team = e.get("Client"), e["Ms"], -1
        if slot in on:
            n, team, since = on.pop(slot)
            if team >= 0: play.append((n, team, since, ms))
        if e["Type"] != "leave": on[slot] = (e["Player"], e.get("Team", team), ms)
    for n, team, since in on.values():
        if team >= 0: play.append((n, team, since, max(end, since)))
    demos.append((demo, f.get("Host") or "?", spans, renames, play, p))
    for n, m in enumerate(f["Matches"]):
        teams = collections.defaultdict(set)
        for pl in m["Players"]:
            if pl["Team"] >= 0: teams[pl["Team"]].add(unsuffix(pl["Name"]))
        rosters += [(demo, n, t, sorted(v)) for t, v in teams.items() if len(v) > 1]

# Learned tags: the shared start or end of two teammates' names, cut back to a space or punctuation.
def common_start(a, b):
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]: i += 1
    cut = a[:i]
    while cut and cut[-1].isalnum(): cut = cut[:-1]
    # symbol-only tags too, from 2 characters: Crayons "())name))>", Arrows "--name-->"
    return cut if re.search(r"[0-9A-Za-z]", cut) or len(cut.strip()) >= 2 else ""
seen_on = collections.defaultdict(set); members = collections.defaultdict(set)
for demo, n, team, ns in rosters:
    found = set()
    for a, b in itertools.combinations(ns, 2):
        s = common_start(a, b)
        if s: found.add(("start", s))
        e = common_start(a[::-1], b[::-1])[::-1]
        if e: found.add(("end", e))
    for kind, t in found:
        who = [x for x in ns if (x.startswith(t) if kind == "start" else x.endswith(t))]
        if len(who) >= 2: seen_on[(kind, t)].add((demo, team)); members[(kind, t)].update(who)
learned = {k for k, v in seen_on.items() if len({d for d, _ in v}) >= MIN_TEAMS}
# Also from one demo: two names playing at the same time (so two people, on any teams) that share a start or end with
# 3+ letters or digits in it, and a name left on both: "-K2-Gangstah-elm" / "-K2-Gangstah-hjO",
# "Ryker_Guard_CMD_Male" / "Spock_Guard_CMD_Male" (Charles, 2026-12-06).
TOGETHER_MS = 60_000
def alnum(s): return len(re.findall(r"[0-9A-Za-z]", s))
for d in demos:
    spans = [(unsuffix(n), a, b) for n, _, a, b in d[4]]
    for (x, a1, b1), (y, a2, b2) in itertools.combinations(spans, 2):
        if x == y or min(b1, b2) - max(a1, a2) < TOGETHER_MS: continue
        for kind, t in (("start", common_start(x, y)), ("end", common_start(x[::-1], y[::-1])[::-1])):
            # punctuation in it, so two players named "Magic Man" and "Magic Mike" don't make "Magic " a tag
            if alnum(t) >= 3 and re.search(r"[^0-9A-Za-z\s]", t) and alnum(x) - alnum(t) >= 2 and alnum(y) - alnum(t) >= 2:
                learned.add((kind, t)); members[(kind, t)].update((x, y))

# Name themes: clans with no tag, only a shared ending (Sticks "AgnoStick", "PessimiStick"; Fish "SwordFish"). A
# capitalised word of 4+ letters that teammates' names end in, joined or not. Only reported: names keep it.
theme_seen = collections.defaultdict(set); theme_members = collections.defaultdict(set)
for demo, n, team, ns in rosters:
    found = set()
    for a, b in itertools.combinations(ns, 2):
        i = 0
        while i < min(len(a), len(b)) and a[-1 - i] == b[-1 - i]: i += 1
        if m := re.search(r"[A-Z][a-z]{3,}$", a[len(a) - i:]): found.add(m.group(0))
    for t in found:
        who = [x for x in ns if x.endswith(t)]
        if len(who) >= 2: theme_seen[t].add(demo); theme_members[t].update(who)
themes = {t for t, v in theme_seen.items() if len(v) >= MIN_TEAMS}
def themes_of(name): return sorted(t for t in themes if unsuffix(name).endswith(t))
starts = sorted((t for k, t in learned if k == "start"), key=len, reverse=True)
ends = sorted((t for k, t in learned if k == "end"), key=len, reverse=True)

# Joined tags: a name of two parts split by "|" or "^", however wrapped ("NOVA|BriDuDE|", "|5150|DaBomb", "carn0va|5150|",
# "Epic^virus", "Skully|RT"). A part learned from teammates above is the clan ("|5150|": every player on the team wears
# it); otherwise the part paired with more different names: "NOVA" with 6, "BriDuDE" with 1 (Charles, 2026-12-06); "RT"
# with 5, "Skully" with 3. Counted over every name, not only teammates, so a clan seen in one demo is found too.
SEP = re.compile(r"[|^]+")
def join_parts(name):
    parts = [p.strip() for p in SEP.split(name) if p.strip()]
    if len(parts) != 2 or PIPE.search(name) or any(len(re.findall(r"[0-9A-Za-z]", p)) < 2 for p in parts): return None
    return None if {p.lower() for p in parts} & STATUS else parts  # "Sharp|sitting" is an away note
partners = collections.defaultdict(set)
for n in {unsuffix(n) for d in demos for n, _, _ in d[2]}:
    if ps := join_parts(n): partners[ps[0].lower()].add(ps[1].lower()); partners[ps[1].lower()].add(ps[0].lower())
learned_words = {t.strip(" |^").lower() for _, t in learned}
# First of all, a part the player's own teammates wore in the same match: "NoVA|WC" played beside "NOVA|BriDuDE|", so
# NOVA is that player's clan, though |WC| is a bigger clan elsewhere.
team_parts = collections.defaultdict(set)
for demo, n, team, ns in rosters:
    worn = collections.Counter(p.lower() for x in ns for p in (join_parts(x) or []))
    for x in ns:
        team_parts[x].update(p.lower() for p in (join_parts(x) or []) if worn[p.lower()] >= 2)
def joined_tag(name):
    """(tag, the rest) when one part of a joined name is a clan by that rule, else None."""
    if not (ps := join_parts(name)): return None
    score = [(p.lower() in team_parts[name], p.lower() in learned_words, len(partners[p.lower()])) for p in ps]
    for i in (0, 1):
        if score[i] > score[1 - i] and (score[i][0] or score[i][1] or score[i][2] >= 2): return ps[i], ps[1 - i]
    return None

def strip_tags(name):
    name, changed = unsuffix(name), True
    joined = joined_tag(name)
    if joined: name = joined[1]
    found = {m.group(0) for m in PIPE.finditer(name)}  # before learned tags, which may hold half of one ("|C")
    if joined: found.add(joined[0])
    if found: name = PIPE.sub(" ", name).strip(" -_.")
    while changed:
        changed = False
        for t in starts:
            if name.startswith(t) and len(name) > len(t): found.add(t.strip()); name = name[len(t):]; changed = True; break
        for t in ends:
            if name.endswith(t) and len(name) > len(t): found.add(t.strip()); name = name[:-len(t)]; changed = True; break
    # Unlearned symbol tags at either end, 2+ bracket, arrow or line characters ("())", "))>", "-->").
    for m in (re.match(r"\s*([^0-9A-Za-z\s]{2,})", name), re.search(r"([^0-9A-Za-z\s]{2,})\s*$", name)):
        if m and set(m.group(1)) <= DECOR: found.add(m.group(1))
    groups = [m.group(0) for m in WRAP.finditer(name)]
    rest = WRAP.sub(" ", name)
    groups += TAG_GROUP.findall(rest)
    rest = TAG_GROUP.sub(" ", rest)
    # A symbol run that is the edge of a lettered group ("=-" of "-=VuP=-") isn't a tag of its own.
    found = {t for t in found if re.search(r"[0-9A-Za-z]", t) or not any(t.strip(" *") in g for g in groups)}
    if not re.search(r"[0-9A-Za-z]", rest): return name, {norm_tag(t) for t in found if t.strip()}  # the brackets hold the name
    return rest, {norm_tag(t) for t in found | set(groups) if t.strip() and t.strip() not in ("()", "[]", "{}", "<>")}

# One spelling per tag, so "[n202]" at the start and "[n202]" at the end, or "[pEw]" and "[pew]", compare equal.
def norm_tag(t):  # and any run of 3+ dots is one dot tag: "Racerboy......." and "Darknight....."
    t = re.sub(r"\.{3,}", "...", t.strip()).replace("*|", "|")  # HF*|T is HF|T with a rank star
    # A tag of symbols only is its shape: stripping its brackets left ":" of ":[Hazard]:", ":<Dman>:" and "(:SoftWear:)"
    # alike (Charles, 2026-12-06). The end is the start mirrored, so ":[" and "]:" are one tag.
    if not re.search(r"[0-9A-Za-z]", t): return min(t, t[::-1].translate(MIRROR))
    return t.strip("[](){}<>=|-^* ").lower() or t.lower()
MIRROR = str.maketrans("[](){}<>", "][)(}{><")

# A bare word that looks like a tag: digits, all capitals ("RT", "TF"), or a capital after the first letter ("sDt").
def tag_like(w): return bool(re.search(r"\d", w) or (w.isupper() and w.isalpha()) or re.search(r"[A-Z]", w[1:]))

def split_words(text):
    """Words and the separators between them, without a trailing away note."""
    parts = re.split(r"([^0-9A-Za-z$]+)", text.strip())  # "$" is a letter: Insane Stylez "i$: Apollo"
    words, seps = parts[::2], parts[1::2]
    if words and not words[0]: words, seps = words[1:], seps[1:]
    if words and not words[-1]: words, seps = words[:-1], seps[:-1]
    if len(words) > 1 and words[-1].lower() in STATUS: words, seps = words[:-1], seps[:-1]
    return words, seps

def bare_tags(words, seps):
    """Indexes of end words that are probably unbracketed tags ("sDt evolvo", "SlotR|NuTz", "zX-Shallah"): at most
    5 characters, shorter than the rest, and joined by punctuation or tag-like. Not a letter of a spaced-out name."""
    out = []
    if len(words) > 1:
        for i, keep, sep, near in ((0, words[1:], seps[0], words[1]), (len(words) - 1, words[:-1], seps[-1], words[-2])):
            w = words[i]
            if len(w) == 1 and len(near) == 1: continue  # "K e L o"
            if len(w) <= 5 and len(w) < len("".join(keep)) and (tag_like(w) or sep.strip()): out.append(i)
    return out

def keys(name):
    words, seps = split_words(strip_tags(name)[0])
    out = {"".join(words).lower()}
    for i in bare_tags(words, seps): out.add("".join(w for j, w in enumerate(words) if j != i).lower())
    return {k.replace("$", "") for k in out if len(k.replace("$", "")) >= 3}  # "$" only counts in tags: $$MoNeY$$ is money

def tags_of(name):
    rest, found = strip_tags(name)
    words, seps = split_words(rest)
    return found | {words[i].lower() for i in bare_tags(words, seps)}

# Groups: names sharing any key (union-find).
names = collections.defaultdict(lambda: {"demos": set(), "ms": 0, "hosts": set()})
for demo, host, spans, *_ in demos:
    for n, a, b in spans:
        r = names[n]; r["demos"].add(demo); r["ms"] += b - a; r["hosts"].add(host)
parent = {}
def find(x):
    while parent.setdefault(x, x) != x: x = parent[x]
    return x
for n in names:
    for k in keys(n): parent[find(("n", n))] = find(("k", k))
group_of = {n: find(("n", n)) for n in names if keys(n)}
groups = collections.defaultdict(list)
for n, g in group_of.items(): groups[g].append(n)
cands = [sorted(v) for v in groups.values() if len(v) > 1]

# Evidence per pair inside a group.
# On the full archive (2026-12-06), 95% of overlaps between two lookalike names are one leaving within a minute of the
# other joining: a crash and rejoin, the old connection timing out. X / X.N overlaps run up to 5 minutes that way.
RECONNECT_MS = 300_000  # X beside the server's X.N: a crash and rejoin unless longer (=RENO=.1 / .2: 15 min, namesakes)
REJOIN_MS = 90_000      # other names: the earlier one left within this of the later one joining
renames = collections.Counter(); overlap = collections.defaultdict(set); reconnect = collections.defaultdict(set)
rejoin = collections.defaultdict(set); together_ms = collections.Counter(); windows = collections.defaultdict(list)
for demo, host, spans, rn, play, path in demos:
    for old, new in rn: renames[tuple(sorted((old, new)))] += 1
    long = set()
    for (n1, a1, b1), (n2, a2, b2) in itertools.combinations(spans, 2):
        if n1 == n2 or n1 not in group_of or group_of.get(n2) != group_of[n1]: continue
        ov = min(b1, b2) - max(a1, a2)
        if ov < 1000: continue
        pair = tuple(sorted((n1, n2)))
        staggered = (b1 <= b2) == (a1 <= a2)  # the one that joined first also left first
        if unsuffix(n1) == unsuffix(n2) and ov < RECONNECT_MS: reconnect[pair].add(demo)
        elif ov < REJOIN_MS:  # too short to call playing together
            if staggered: rejoin[pair].add(demo)
        else: long.add(pair)
    # Only time both were on a team counts: a watcher beside a player says nothing (Charles, 2026-12-06).
    for pair in long:
        ws = [(path, max(a1, a2), min(b1, b2), t1, t2) for n1, t1, a1, b1 in play if n1 == pair[0]
              for n2, t2, a2, b2 in play if n2 == pair[1] and min(b1, b2) > max(a1, a2)]
        ov = sum(b - a for _, a, b, _, _ in ws)
        if ov >= REJOIN_MS: overlap[pair].add(demo); together_ms[pair] += ov; windows[pair] += ws
def together_min(p): return max(1, round(together_ms[p] / 60000)) if overlap[p] else 0

# What each name did while both were playing (Charles: "both played at the same time tells me nothing"): their teams,
# kills, deaths and flag touches, and kills between the two. A name with none of those may have been away.
detail = collections.defaultdict(lambda: {"teams": set(), "did": collections.Counter(), "killed": collections.Counter()})
by_path = collections.defaultdict(list)
for pair, ws in windows.items():
    for path, a, b, t1, t2 in ws: by_path[path].append((pair, a, b, t1, t2))
for path, ws in by_path.items():
    events = json.loads(path.read_text(encoding="utf-8"))["Events"]
    for pair, a, b, t1, t2 in ws:
        d = detail[pair]; d["teams"].add("the same team" if t1 == t2 else "opposite teams")
        for e in events:
            if not a <= e["Ms"] <= b: continue
            t, who, other = e["Type"], e.get("Player"), e.get("Other")
            for n in pair:
                if t == "kill" and who == n: d["did"][(n, "kills")] += 1
                if (t in ("kill", "teamkill") and other == n) or (t in ("suicide", "death") and who == n): d["did"][(n, "deaths")] += 1
                if t in ("grab", "cap", "return") and who == n: d["did"][(n, "flag")] += 1
            if t in ("kill", "teamkill") and who in pair and other in pair and who != other: d["killed"][(who, other)] += 1
def plural(k, word): return f"{k} {word}" + ("s" if k != 1 else "")
def activity(p):
    """What the two names did in the minutes both were playing, in plain words."""
    if not overlap[p]: return ""
    d, out = detail[p], []
    for n in p:
        k, de, fl = (d["did"][(n, x)] for x in ("kills", "deaths", "flag"))
        out.append(f"{n} had {plural(k, 'kill')}, {plural(de, 'death')}, {plural(fl, 'flag touch')}".replace("touchs", "touches")
                   if k + de + fl else f"{n} did nothing recorded (no kills, deaths or flag touches): maybe away")
    out += [f"{a} killed {b} {plural(c, 'time')}" for (a, b), c in sorted(d["killed"].items())]
    teams = ("on opposite teams part of the time and the same team the rest" if len(d["teams"]) > 1
             else "on " + next(iter(d["teams"])))
    return f"{teams}; " + "; ".join(out)

# Tag evidence, for two names with the same name once tags, case, spacing and punctuation are gone ("core"):
# - same tag: the same lettered tags, so only spacing, case or the tag's position differs ("Droop[n202]" / "[n202] Droop");
# - clan switch: no shared tag, and at least MIN_SWITCH players appear under the same two tag sets
#   ("*IDK* BADBOY" / "[BOs]BADBOY" beside AOL Sucks, ELMEJOR, ...): a clan that changed its tag.
# Compared on lettered tags only: symbol decorations ("->" / "-->") don't make two names differ.
MIN_SWITCH = 2
# The same tags, none included: names that differ only in spacing, case or punctuation ("K e L o" / "KeLo").
def core(n): return min(keys(n), key=len)
tagset = {n: frozenset(t for t in tags_of(n) if re.search(r"[0-9a-z]", t)) for n in group_of}
same_tag, switch_of, switched = set(), {}, collections.defaultdict(set)
for ns in cands:
    for p in itertools.combinations(ns, 2):
        a, b = p
        if core(a) != core(b): continue
        if tagset[a] == tagset[b]: same_tag.add(p)
        elif tagset[a] and tagset[b] and not tagset[a] & tagset[b]:
            switch_of[p] = frozenset((tagset[a], tagset[b])); switched[switch_of[p]].add(core(a))
switch = {p: k for p, k in switch_of.items() if len(switched[k]) >= MIN_SWITCH}
def same_label(p): return ("same name and clan tag: only spacing, capitals or where the tag sits differ" if tagset[p[0]]
                           else "same name: only spacing, capitals or punctuation differ")

def strength(p):
    s, d = bool(renames[p] or reconnect[p]), bool(overlap[p])
    likely = p in same_tag or p in switch or rejoin[p]
    return "mixed" if s and d else "same" if s else "different" if d else "likely same" if likely else "open"

def verdict(ns):
    pairs = list(itertools.combinations(ns, 2)); kinds = collections.Counter(map(strength, pairs))
    same, diff, likely = kinds["same"] + kinds["mixed"], kinds["different"] + kinds["mixed"], kinds["likely same"]
    v = "mixed" if same and diff else "same" if same else "different" if diff else "likely same" if likely else "open"
    return v, same, diff, len(pairs)

def label(ns):
    return max((k for n in ns for k in keys(n)), key=lambda k: (sum(k in keys(n) for n in ns), -len(k)))

# Answers: files downloaded from the online page, dropped into answers/ as they are, plus decisions.jsonl (written by
# review_server.py, or by hand for aliases no name rule finds). One JSON per line: {"people": [[name, ...], ...],
# "by": ..., "at": ..., "note": ...}. Names in one list are one person; names in different lists of the same line are
# different people; names left out (the page's "not sure", listed in "unsure") stay undecided. Names are exact: never
# trimmed ("TSI[tm] " and "TSI[tm]" are two names).
# Everyone counts the same (Charles, 2026-12-06): each person's latest answer on a pair is their vote, the majority
# decides, and a tie stays undecided. Every pair people disagree on is listed.
DECISIONS = Path(os.environ.get("DECISIONS") or here / "decisions.jsonl")
ANSWERS = Path(os.environ.get("ANSWERS") or here / "answers")
def read_lines(path): return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
def pairs_of(people):
    people = [sorted(set(p)) for p in people]
    for i, person in enumerate(people):
        for p in itertools.combinations(person, 2): yield p, "same"
        for other in people[i + 1:]:
            for a, b in itertools.product(person, other):
                if a != b: yield tuple(sorted((a, b))), "different"
# Gotchyawallet's first answers split pub names (no tag) from comp names, not people ("Yah I didn't mark pubs the same
# as comp", 2026-12-06): only their "same" counts (Charles, "Keep only his same"). Later answers count in full.
PUB_SPLITS = {"Gotchyawallet": "2026-12-07"}  # who -> answers before this date keep only "same"
files = sorted(ANSWERS.glob("*.jsonl")) + ([DECISIONS] if DECISIONS.exists() else [])
reviewers = collections.defaultdict(dict)  # pair -> person -> their latest answer
# Auto-sorted (Charles, 2026-12-08): answers with "auto": true were filled in as one person, unchecked, for every group
# left with no two names playing at the same time. A later answer by hand replaces them like any other.
auto_vote = collections.defaultdict(dict)  # pair -> person -> was their latest answer auto-sorted
for d in sorted((d for f in files for d in read_lines(f) if "people" in d), key=lambda d: str(d.get("at", ""))):  # not clan reports
    by = str(d.get("by", "")); pub = str(d.get("at", "")) < PUB_SPLITS.get(by, "")
    for p, v in pairs_of(d["people"]):
        if not (pub and v == "different"): reviewers[p][by] = v; auto_vote[p][by] = bool(d.get("auto"))
decided = {}  # (a, b) sorted -> "same" | "different", by majority
for p, r in reviewers.items():
    votes = collections.Counter(r.values())
    if votes["same"] != votes["different"]: decided[p] = votes.most_common(1)[0][0]
disagree = sorted((p, ", ".join(f"{who or '?'}: {v}" for who, v in sorted(r.items())))
                  for p, r in reviewers.items() if len(set(r.values())) > 1)
person = {}  # "same" answers joined: A=B and B=C make A=C
def person_of(x):
    while person.setdefault(x, x) != x: x = person[x]
    return x
for (a, b), v in decided.items():
    if v == "same": person[person_of(a)] = person_of(b)
def answer(p): return decided.get(p) or ("same" if person_of(p[0]) == person_of(p[1]) else None)
# Contradictions to fix by hand: answered different, but joined through other "same" answers.
conflicts = sorted((p, "answered different, but joined by other same answers") for p, v in decided.items()
                   if v == "different" and person_of(p[0]) == person_of(p[1]))
# Worth a second look, but can be right (a second client, a long X / X.N overlap): answered same, though together.
recheck = sorted((p, f"answered same, but together for {together_min(p)} min in {len(overlap[p])} demos, {activity(p)}") for p, v in decided.items()
                 if v == "same" and overlap[p])
def done(ns): return all(answer(p) for p in itertools.combinations(ns, 2))
def autosorted(ns): return done(ns) and all(p in auto_vote and all(auto_vote[p].values()) for p in itertools.combinations(ns, 2))
# Review later: answered same, though two of the names played at the same time (an impostor using I / l / 1 lookalikes,
# or a second client).
later = {p for p, _ in recheck}

def evidence(p, ids=True):
    """Why two names might, or might not, be one person, in plain words (with demo ids for duplicates.md)."""
    def where(demos): return f" {sorted(demos)[:3]}" if ids else ""
    def games(n): return f"{n} demo" + ("s" if n != 1 else "")
    bits = []
    if renames[p]: bits.append(f"renamed in a game {renames[p]}x")
    if reconnect[p]: bits.append(f"dropped and reconnected in the same game ({games(len(reconnect[p]))}){where(reconnect[p])}")
    if rejoin[p]: bits.append(f"one left within a minute or so of the other joining, maybe a reconnect under a new name "
                              f"({games(len(rejoin[p]))}){where(rejoin[p])}")
    if overlap[p]: bits.append(f"both playing on teams at the same time for {together_min(p)} min ({games(len(overlap[p]))}){where(overlap[p])}, "
                               + activity(p))
    if p in same_tag: bits.append(same_label(p))
    if p in switch:
        a, b = sorted(switch[p], key=sorted)
        bits.append(f"{len(switched[switch[p]])} players went from {'/'.join(sorted(a))} to {'/'.join(sorted(b))} together "
                    "(probably a clan that changed its tag)")
    return "; ".join(bits)

def suggest(ns, join=lambda p: strength(p) in ("same", "likely same")):
    """A guess at who is who: answers and same / likely-same evidence join names, unless that would put two names
    answered different, or seen together, in one person."""
    root = {n: n for n in ns}
    def top(x):
        while root[x] != x: x = root[x]
        return x
    apart = {p for p in itertools.combinations(ns, 2) if answer(p) == "different" or overlap[p]}
    for p in itertools.combinations(ns, 2):
        if answer(p) == "same" or (answer(p) is None and join(p)):
            ra, rb = top(p[0]), top(p[1])
            if ra != rb and not any(tuple(sorted((x, y))) in apart for x in ns if top(x) == ra for y in ns if top(y) == rb):
                root[ra] = rb
    people = collections.defaultdict(list)
    for n in ns: people[top(n)].append(n)
    return sorted(people.values(), key=lambda g: ns.index(g[0]))

# Assumed one person (Charles, 2026-12-06): a group nobody has answered any pair of, with no two names playing at the
# same time, whose names the first guess joins into one person by same / likely-same clues alone. A name match by
# itself doesn't count: Gotchyawallet split 475 of 1,377 such pairs, against 27 of 1,173 with a clue. Not a vote and not
# an answer: friends can still answer it, and then only their answers count.
auto = {tuple(ns) for ns in cands if not any(p in reviewers or overlap[p] for p in itertools.combinations(ns, 2))
        and len(suggest(ns)) == 1}
def assumed(ns): return tuple(sorted(ns)) in auto
# The review page's pre-filled guess is bolder: every name one person unless answered different or seen playing at the
# same time. Of shadoh's first 104 answered groups it matched 98 exactly (the clue-only guess: 13); of Gotchyawallet's
# 85, 35 (clue-only: 20). Only a starting point to confirm or change: it doesn't make a group assumed.
def prefill(ns): return suggest(ns, join=lambda p: not overlap[p])

ORDER = {"mixed": 0, "different": 1, "likely same": 2, "open": 3, "same": 4}
cands.sort(key=lambda ns: (ORDER[verdict(ns)[0]], -sum(len(names[n]["demos"]) for n in ns)))
counts = collections.Counter(verdict(ns)[0] for ns in cands)
pair_counts = collections.Counter(strength(p) for ns in cands for p in itertools.combinations(ns, 2))

out = ["# Duplicate-name review", "", "Built by review.py from facts/. Candidates only: nothing is merged.", "",
       f"{len(names)} distinct names in {len(demos)} demos; {sum(1 for n in names if n not in group_of)} too short to key.",
       f"{len(learned)} clan tags learned from {len(rosters)} team rosters (seen on {MIN_TEAMS}+ demos) and names playing at the same time.",
       f"{len(cands)} candidate groups ({sum(map(len, cands))} names): {dict(counts)}.",
       f"Name pairs in them: {dict(pair_counts)}.",
       f"Answered: {sum(map(done, cands))} groups fully, from {len(decided)} answered pairs "
       f"(from {ANSWERS.name}/ and {DECISIONS.name}; everyone counts the same).",
       f"Assumed one person: {len(auto)} groups nobody has answered, every name tied by a clue, none playing at the same time.", ""]
if disagree:
    out += ["## People disagree", "", "The majority decides; a tie stays undecided. More answers settle it.", ""]
    out += [f"- `{a}` / `{b}`: {who}" for (a, b), who in disagree] + [""]
if conflicts:
    out += ["## Conflicting answers", "", "Answered different, but joined by other \"same\" answers: one of them is wrong.", ""]
    out += [f"- `{a}` / `{b}`: {why}" for (a, b), why in conflicts] + [""]
if recheck:
    out += ["## Review later", "", "Answered same, though both names played at the same time: an impostor, or a second client.", ""]
    out += [f"- `{a}` / `{b}`: {why}" for (a, b), why in recheck] + [""]
for ns in cands:
    v, same, diff, total = verdict(ns)
    out.append(f"## `{label(ns)}`: {v} ({same} same, {diff} different, of {total} pairs)" + (" (auto-sorted)" if autosorted(ns) else " (answered)" if done(ns) else " (assumed one person)" if assumed(ns) else ""))
    tag_sets = [tags_of(n) for n in ns]
    for n, ts in zip(ns, tag_sets):
        r = names[n]
        out.append(f"- `{n}`: {len(r['demos'])} demos, {r['ms'] / 60000:.0f} min, tags {sorted(ts) or '-'}"
                   + (f", theme {themes_of(n)}" if themes_of(n) else ""))
    for p in itertools.combinations(ns, 2):
        if e := evidence(p): out.append(f"  - `{p[0]}` / `{p[1]}`: " + e)
    shared_tags = set.intersection(*tag_sets); shared_hosts = set.intersection(*(names[n]["hosts"] for n in ns))
    if shared_tags: out.append(f"  - shared tags: {sorted(shared_tags)}")
    if shared_hosts: out.append(f"  - shared servers: {len(shared_hosts)} ({sorted(shared_hosts)[:2]})")
    out.append("")
out += ["## Learned clan tags", "", "Tag, where it sits, demos, members seen.", ""]
for (kind, t) in sorted(learned, key=lambda k: -len({d for d, _ in seen_on[k]})):
    out.append(f"- `{t}` ({kind}): {len({d for d, _ in seen_on[(kind, t)]})} demos, {len(members[(kind, t)])} members, "
               f"e.g. {sorted(members[(kind, t)])[:3]}")
out += ["", "## Learned name themes", "", "A shared ending with no tag, a possible clan to name by hand: theme, demos, members seen.", ""]
for t in sorted(themes, key=lambda t: -len(theme_seen[t])):
    out.append(f"- `{t}`: {len(theme_seen[t])} demos, {len(theme_members[t])} members, e.g. {sorted(theme_members[t])[:4]}")
Path(os.environ.get("OUT") or here / "duplicates.md").write_text("\n".join(out) + "\n", encoding="utf-8")

# candidates.json for the review page (index.html). Committed, so the website has it: rerun review.py and commit it
# again after adding answers, and friends see those groups as answered.
page = {"decisions": DECISIONS.name, "conflicts": [{"a": a, "b": b, "why": why} for (a, b), why in conflicts + disagree],
        "groups": []}
for ns in cands:
    pairs = [{"a": p[0], "b": p[1], "evidence": evidence(p, ids=False), "together": together_min(p),
              "playing": activity(p), "answer": answer(p)}
             for p in itertools.combinations(ns, 2) if evidence(p) or answer(p)]
    page["groups"].append({"label": label(ns), "verdict": verdict(ns)[0], "done": done(ns), "auto": assumed(ns), "autosorted": autosorted(ns),
                           "later": any(p in later for p in itertools.combinations(ns, 2)), "suggest": prefill(ns), "pairs": pairs,
                           "names": [{"name": n, "demos": len(names[n]["demos"]), "minutes": round(names[n]["ms"] / 60000),
                                      "tags": sorted(tags_of(n)), "themes": themes_of(n)} for n in ns]})
target = Path(os.environ.get("CANDIDATES") or here / "candidates.json")
tmp = target.with_suffix(".tmp"); tmp.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8"); tmp.replace(target)
print("\n".join(out[:7]))
