"""Do the ratings predict who wins? (PLAN Phase 3, before autobalance is built on them.) Builds the site into a temporary
folder, then scores every rated two-team game with a winner by the ratings both teams had before it. Glicko-2 is rated on
performance (who outplayed whom), not on wins, so predicting the winner tests it fairly; TrueSkill is rated on wins, one
game at a time, and Glicko only from earlier months. Baselines: a coin flip, and the bigger team.
Run: python -I backtest.py
"""
import collections, io, math, os, runpy, statistics, tempfile
from contextlib import redirect_stdout
from pathlib import Path

here = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    os.environ["SITE"] = str(Path(tmp) / "site")
    with redirect_stdout(io.StringIO()): b = runpy.run_path(str(here / "build.py"))
SCALE, BETA, NORMAL = b["SCALE"], b["TS_BETA"], statistics.NormalDist()
SEASONED = 5  # prior games in the pool for a player's rating to count as known

def glicko_p(m, a, b_):  # mean expected score over every pairing across the teams
    g = lambda p: 1 / math.sqrt(1 + 3 * p * p / math.pi ** 2)
    pre = m["glicko_pre"]
    es = [1 / (1 + math.exp(-g(math.hypot(pre[x][1], pre[y][1]) / SCALE) * (pre[x][0] - pre[y][0]) / SCALE)) for x in a for y in b_]
    return sum(es) / len(es)
def trueskill_p(m, a, b_):
    pre = m["ts_pre"]
    c = math.sqrt(sum(pre[k][1] ** 2 for k in a + b_) + len(a + b_) * BETA ** 2)
    return NORMAL.cdf((sum(pre[k][0] for k in a) - sum(pre[k][0] for k in b_)) / c)

games = []  # (pool, share of players seasoned, A won, {model: P(A wins)})
for m in b["kept"]:
    if "ts_pre" not in m: continue
    sides = collections.defaultdict(list)
    for k, (team, _) in m["rated"].items(): sides[str(team)].append(k)
    (ta, a), (tb, b_) = sorted(sides.items())
    if m["scores"][ta] == m["scores"][tb]: continue  # a tie: no winner to predict
    seasoned = sum(m["ts_pre"][k][2] >= SEASONED for k in a + b_) / len(a + b_)
    games.append((m["pool"], seasoned, m["scores"][ta] > m["scores"][tb],
                  {"Glicko-2": glicko_p(m, a, b_), "TrueSkill": trueskill_p(m, a, b_), "Bigger team": len(a) / len(a + b_), "Coin": 0.5}))

def score(gs, model):
    ps = [(g[3][model], g[2]) for g in gs]
    called = [(p, won) for p, won in ps if p != 0.5]
    acc = sum((p > 0.5) == won for p, won in called) / len(called) if called else float("nan")
    brier = sum((p - won) ** 2 for p, won in ps) / len(ps)
    logloss = -sum(math.log(min(max(p if won else 1 - p, 1e-9), 1)) for p, won in ps) / len(ps)
    return f"{acc:6.1%} of {len(called):4} called   Brier {brier:.3f}   log loss {logloss:.3f}"
def report(title, gs):
    print(f"\n{title}: {len(gs)} games")
    for model in ("Glicko-2", "TrueSkill", "Bigger team", "Coin"): print(f"  {model:12} {score(gs, model)}")

print(f"{len(games)} rated two-team games with a winner (ties left out). Coin: Brier 0.250, log loss 0.693; lower is better.")
report("All", games)
report(f"Half the players or more with {SEASONED}+ earlier games", [g for g in games if g[1] >= 0.5])
report(f"80% of the players or more with {SEASONED}+ earlier games", [g for g in games if g[1] >= 0.8])
report("Teams the same size", [g for g in games if g[3]["Bigger team"] == 0.5])
for pool, n in collections.Counter(g[0] for g in games).most_common(4): report(pool, [g for g in games if g[0] == pool])
print("\nCalibration, games with half or more seasoned: the favourite's predicted chance against how often it won")
for model in ("Glicko-2", "TrueSkill"):
    bins = collections.defaultdict(list)
    for g in games:
        if g[1] < 0.5: continue
        p = g[3][model]; fav = max(p, 1 - p)
        bins[min(int(fav * 10), 9)].append((fav, (p > 0.5) == g[2]))
    print(f"  {model}: " + ", ".join(f"{statistics.mean(f for f, _ in v):.0%}->{sum(w for _, w in v) / len(v):.0%} ({len(v)})"
                                     for _, v in sorted(bins.items())))
