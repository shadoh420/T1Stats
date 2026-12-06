"""build.py on a tiny facts folder: names joined by answers, one game recorded twice counted once, bots and practice left
out, names escaped. Run: python -I -m unittest discover -s . -p "test_build.py"
"""
import io, json, os, re, runpy, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

def row(name, team, kills=0, deaths=0, caps=0, **more):
    return {"Name": name, "Team": team, "TeamMs": {str(team): 600_000}, "Kills": kills, "Deaths": deaths, "Caps": caps, "Score": kills, **more}
TEN_MIN = {"StartMs": 0, "EndMs": 600_000}  # long enough to rate
def joins(*names): return [{"Type": "join", "Client": i, "Player": n, "Team": 0, "Ms": 0} for i, n in enumerate(names)]
KILLS = [("Ann", "Bo", "Disc"), ("Bo", "Ann", "Chaingun"), ("Ann", "<b>Evil", "Disc"), ("Duck-3", "Bo", "Disc"),
         ("Ann", "Bo", "Grenade"), ("<b>Evil", "Ann", "Disc"), ("Ann", "Bo", "Disc"), ("Bo", "Duck-3", "Disc"), ("Ann", "<b>Evil", "Mortar")]
def kills(n): return [{"Type": "kill", "Player": a, "Other": b, "Detail": w, "Match": 0, "Ms": 1000 * i} for i, (a, b, w) in enumerate(KILLS[:n])]
# Ann's team wins, but both players on the losing team outperform her (the parser's Rating: $OldRatings points).
GAME = [row("Ann", 0, 5, 2, 1, Grabs=1, Rating=100), row("Duck-3", 0, 1, 1), row("Bo", 1, 2, 4, Rating=300), row("<b>Evil", 1, 1, 2, Rating=200)]
FACTS = {
    "aaaaaaaaaaaa": {"Recorder": "Ann", "Host": "Server A", "TeamNames": ["Blood Eagle", "Diamond Sword"],  # all 9 kills
                     "Events": joins("Ann", "Duck-3", "Bo", "<b>Evil") + kills(9),
                     "Matches": [{"Mission": "Raindance", "Scores": {"0": 3, "1": 1}, "Players": GAME, **TEN_MIN}]},
    "bbbbbbbbbbbb": {"Recorder": "Bo", "Host": "Server A", "TeamNames": ["Blood Eagle", "Diamond Sword"],  # the same game, joined late
                     "Events": joins("Ann", "Duck-3", "Bo", "<b>Evil") + kills(8),
                     "Matches": [{"Mission": "Raindance", "Scores": {"0": 3, "1": 1}, "Players": GAME, **TEN_MIN}]},
    "cccccccccccc": {"Host": "Server B", "Mods": "bwadmin base", "TeamNames": ["Blood Eagle", "Diamond Sword"],
                     "Events": joins("Ann.x", "Bo2", "Solo") + [  # Cy crashed and came back as Cy.1: assumed one person
                         {"Type": "join", "Client": 5, "Player": "Cyd", "Team": 0, "Ms": 0}, {"Type": "leave", "Client": 5, "Player": "Cyd", "Ms": 600_000},
                         {"Type": "join", "Client": 6, "Player": "Cyd.1", "Team": 0, "Ms": 500_000}, {"Type": "leave", "Client": 6, "Player": "Cyd.1", "Ms": 1_200_000}],
                     "Matches": [{"Mission": "Bridge", "Type": "TRabbit", "Scores": {"1": 2}, **TEN_MIN,  # team 0 never scored: left out
                                  "Players": [row("Ann.x", 0, 3, 1, Weapons={"Disc": [3, 0]}, FlagMs=60_000), row("Bo2", 1, 1, 3, Weapons={"Disc": [1, 0]}),
                                              row("Cyd", 0, 1, 0), row("Cyd.1", 0, 2, 1)]},
                                 {"Mission": "Practice", "Players": [row("Solo", 0, 0, 0)]}]},  # one player: left out
}
ANSWERS = [{"people": [["Ann", "Ann.x"]], "by": "me"}, {"people": [["Bo"], ["Bo2"]], "by": "me"},
           {"clan": "[e5m]", "same_as": "[e5]", "by": "me"}, {"clan": "[nova]", "not_member": "[NoVA]Dee", "by": "me"},  # clan reports
           {"clan": "[x]", "not_clan": True, "by": "me"}]

class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); tmp = Path(cls.tmp.name)
        (tmp / "facts").mkdir(); (tmp / "answers").mkdir()
        for stem, f in FACTS.items(): (tmp / "facts" / f"{stem}.json").write_text(json.dumps(f), encoding="utf-8")
        (tmp / "manifest.jsonl").write_text(json.dumps({"file": "a #1 100%.zip", "url": "https://x.test/d/a #1 100%.zip",
                                                         "recs": [{"sha256": "cccccccccccc"}]}) + "\n", encoding="utf-8")
        (tmp / "decisions.jsonl").write_text("".join(json.dumps(a) + "\n" for a in ANSWERS), encoding="utf-8")
        (tmp / "dates.json").write_text(json.dumps({"bbbbbbbbbbbb": "2000-01-05", "cccccccccccc": "2000-03-01"}), encoding="utf-8")
        env = {"FACTS": tmp / "facts", "MANIFEST": tmp / "manifest.jsonl", "SITE": tmp / "site", "DECISIONS": tmp / "decisions.jsonl",
               "ANSWERS": tmp / "answers", "DATES": tmp / "dates.json"}
        os.environ.update({k: str(v) for k, v in env.items()})
        try:
            with redirect_stdout(io.StringIO()): cls.g = runpy.run_path(str(Path(__file__).with_name("build.py")))
        finally:
            for k in env: del os.environ[k]
        cls.out = tmp / "site" / "stats"

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def player(self, name):
        pl = self.g["players"][self.g["person"](name)]
        return pl, (self.out / "p" / f"{self.g['page_id'](self.g['person'](name))}.html").read_text(encoding="utf-8")

    def test_games(self):
        kept = self.g["kept"]
        self.assertEqual(sorted(m["id"] for m in kept), ["aaaaaaaaaaaa-0", "cccccccccccc-0"])  # the copy with more kills, no practice
        self.assertEqual([c["id"] for c in kept[0]["copies"]], ["bbbbbbbbbbbb-0"])
        self.assertEqual(len(list((self.out / "m").glob("*.html"))), 2)

    def test_servers(self):
        page = (self.out / "servers.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"<td>(\d+)</td><td>\d+</td><td>(\w+)</td>", page), [("1", "Raindance"), ("1", "Bridge")])  # the copy counts once
        self.assertEqual(len(list((self.out / "s").glob("*.html"))), 2)

    def test_mods(self):
        mod_of = self.g["mod_of"]
        self.assertEqual(mod_of("bwadmin base", "CTF", "Raindance"), "Base")  # admin add-ons don't count
        self.assertEqual(mod_of("turretcredit base", "CTF", "Raindance"), "Base")
        self.assertEqual(mod_of("base", "LT Maps", "HildebrandLT"), "LT")
        self.assertEqual(mod_of("base", "CTF", "StonehengeLT"), "LT")
        self.assertEqual(mod_of("ixadmin base", "TRabbit", "Timberline"), "TR")
        self.assertEqual(mod_of("admincon renegades", "CTF", "Raindance"), "Renegades")
        self.assertEqual(dict((k, v["games"]) for k, v in self.player("Ann")[0]["bymod"].items()), {"Base": 1, "TR": 1})
        self.assertEqual(re.findall(r'html">(\w+)</a></td><td>1</td>', (self.out / "mods.html").read_text(encoding="utf-8")), ["Base", "TR"])
        self.assertEqual(len(list((self.out / "mod").glob("*.html"))), 2)

    def test_clans(self):  # 2+ wearing a tag on one team is a clan game; on both teams, it's nobody's
        m = {"rows": [row("[E5] Ann", 0), row("[E5] Bo", 0), row("[NOVA]Cy", 1), row("[NoVA]Dee", 1), row("[E5] Eve", 1), row("x|Fay", 0),
                      row("[E5m] Hal", 0), row("[X]Ian", 0), row("[X]Jo", 0), row("[NOVA]Kim", 1)],
             "scores": {"0": 2, "1": 1}}
        teams = self.g["clan_teams"](m)
        self.assertEqual((teams["[e5]"], teams["[nova]"]), ((0, {"[E5] Ann", "[E5] Bo", "[E5m] Hal"}), (1, {"[NOVA]Cy", "[NOVA]Kim"})))
        self.assertNotIn("[x]", teams)  # reported: [E5m] is [E5], [NoVA]Dee isn't NoVA, [X] isn't a clan
        self.assertEqual((self.g["result"](m, 0), self.g["result"](m, 1)), ("W", "L"))
        m["rows"] += [row("[E5] Gus", 1)]
        self.assertNotIn("[e5]", self.g["clan_teams"](m))
        shape = self.g["shape"]  # the tag as written: *S*, >s<, [S] and |S are four clans, whichever side |S is on
        self.assertEqual([shape(n, "s")[0] for n in ("Lemon    *S*", ">s<-amoO!", "{KOI}Cain[S]", "|DBC|Froslappa|S", "S|Bob", "-=S=-Al")],
                         ["*s*", ">s<", "[s]", "s|", "s|", "=s="])
        self.assertIn('href="clans.html"', (self.out / "clans.html").read_text(encoding="utf-8"))

    def test_glicko2(self):  # Glickman's worked example: 1464.06, 151.52, 0.05999 (his steps are rounded; unrounded it's 1464.05)
        r, rd, vol = self.g["glicko2"](1500, 200, 0.06, [(1400, 30, 1), (1550, 100, 0), (1700, 300, 0)])
        self.assertAlmostEqual(r, 1464.06, delta=0.015); self.assertAlmostEqual(rd, 151.52, delta=0.01); self.assertAlmostEqual(vol, 0.05999, delta=1e-5)
        one = self.g["glicko2"](1500, 200, 0.06, [(1400, 30, 1)])  # five pairings at 1/5 each count as one game
        five = self.g["glicko2"](1500, 200, 0.06, [(1400, 30, 1, 0.2)] * 5)
        for x, y in zip(one, five): self.assertAlmostEqual(x, y, places=6)

    def test_trueskill(self):  # the trueskill package's 1v1 at defaults: 29.396/7.171 and 20.604/7.171; a draw 25.000/6.458
        a, b = [25, 25 / 3], [25, 25 / 3]; self.g["trueskill"]([a], [b])
        self.assertEqual([round(x, 3) for x in a + b], [29.396, 7.171, 20.604, 7.171])
        a, b = [25, 25 / 3], [25, 25 / 3]; self.g["trueskill"]([a], [b], drawn=True)
        self.assertEqual([round(x, 3) for x in a + b], [25.0, 6.458, 25.0, 6.458])
        ts, ann, bo = self.g["ts"], self.g["person"]("Ann"), self.g["person"]("Bo")
        self.assertGreater(ts[(ann, "Base CTF")][0], 25); self.assertLess(ts[(bo, "Base CTF")][0], 25)  # only who won counts
        self.assertIn('data-pick="trueskill"', (self.out / "ratings.html").read_text(encoding="utf-8"))
        self.assertIn("25+ games", (self.out / "ratings-25.html").read_text(encoding="utf-8"))
        seed = json.loads((self.out / "ratings.json").read_text(encoding="utf-8"))  # for servers: every name of each player
        self.assertIn(["Ann", "Ann.x"], [sorted(p[3]) for p in seed["pools"]["Base CTF"]])

    def test_ratings(self):
        rating, ann = self.g["rating"], self.g["person"]("Ann")
        self.assertEqual(self.g["kept"][0]["date"], "2000-01-05")  # the kept copy is undated; the other copy's date counts
        bo = self.g["person"]("Bo")
        self.assertLess(rating[(ann, "Base CTF")][0], 1500)    # her team won, but both opponents outplayed her
        self.assertGreater(rating[(bo, "Base CTF")][0], 1500)  # lost, but outplayed Ann
        self.assertGreater(rating[(ann, "TR Team Rabbit")][0], 1500)  # 3 disc kills and a minute on the flag beat Bo2's 1 kill
        self.assertNotIn((bo, "TR Team Rabbit"), rating)  # Bo2 is someone else
        self.assertNotIn((self.g["person"]("Duck-3"), "Base CTF"), rating)  # a bot
        perf = self.g["performance"]
        self.assertAlmostEqual(perf("Team Rabbit", [{"Weapons": {"Disc": [2, 1], "Mortar": [1, 0]}, "FlagMs": 30_000, "Deaths": 9}]), (2 * 25 + 15) / 5 + 30)
        self.assertEqual(perf("Duel", [{"DuelWins": 5, "DuelLosses": 2, "Kills": 0}]), 3)
        mode_of = self.g["mode_of"]
        self.assertEqual(mode_of({"type": "", "rows": [{"DuelWins": 1}]}), "Duel")  # DuelMOD recordings carry no type
        self.assertEqual(mode_of({"type": "C&Hb", "rows": [{}]}), "C&H")
        self.assertEqual(mode_of({"type": "CTF", "rows": [{}]}), "CTF")  # nobody touched a flag
        self.assertIsNone(mode_of({"type": "", "rows": [{}]}))
        self.assertEqual(perf("Arena", [{"Weapons": {"Laser": [5, 0]}, "Deaths": 2, "Suicides": 1}]), 5 * 20 - 2 * 2 - 5)
        self.assertEqual(self.g["outcome"](100, 104), 0.5); self.assertEqual(self.g["outcome"](100, 120), 0)
        self.assertIn("Ratings", self.player("Ann")[1])

    def test_reports(self):  # a "not this player" flag on each of two names, the smurf report box, and its script
        page = self.player("Cyd")[1]
        self.assertEqual(page.count('class="flag"'), 2); self.assertIn('data-name="Cyd.1"', page)
        self.assertIn('id="smurf-open"', page); self.assertIn('<script src="../flags.js" defer></script>', page)
        self.assertNotIn('class="flag"', self.player("Bo")[1])  # one name: nothing to flag, smurf report only
        self.assertIn("<b>Assumed</b>", page); self.assertNotIn("<b>Confirmed</b>", page)  # the note explains only what's shown
        self.assertNotIn("not this player", re.sub(r"<button.*?</button>", "", self.player("Bo")[1]))
        self.assertTrue((self.out / "flags.js").exists())
        home = (self.out / "index.html").read_text(encoding="utf-8")  # search: tick players, mark them as one
        self.assertIn('id="same-save"', home); self.assertIn('className: "same"', home); self.assertIn('<script src="flags.js" defer>', home)

    def test_match_page(self):
        page = (self.out / "m" / "aaaaaaaaaaaa-0.html").read_text(encoding="utf-8")
        self.assertIn('<script src="../sort.js" defer></script>', page); self.assertTrue((self.out / "sort.js").exists())
        self.assertIn('Blood Eagle <span class="won">Won 3–1</span>', page)
        self.assertIn('Diamond Sword <span class="lost">Lost 1–3</span>', page)
        self.assertIn('<tr class="total"><td>Team total</td><td>6</td><td>3</td>', page)  # Ann 5+1, Duck-3 1+1... kills 6, deaths 3
        self.assertIn("<b>Blood Eagle 3</b> – Diamond Sword 1", page)

    def test_players(self):
        ann, page = self.player("Ann")
        self.assertEqual((sorted(ann["names"]), len(ann["games"]), ann["tot"]["Kills"], ann["tot"]["Caps"]), (["Ann", "Ann.x"], 2, 8, 1))
        self.assertEqual(dict(ann["wlt"]), {"W": 1, "L": 1})
        self.assertIn("confirmed", page)
        self.assertNotEqual(self.g["person"]("Bo"), self.g["person"]("Bo2"))  # answered different
        self.assertNotIn(None, self.g["players"])  # no bot page
        self.assertEqual(len(list((self.out / "p").glob("*.html"))), 5)  # Ann, Bo, Bo2, <b>Evil, Cyd
        cy, page = self.player("Cyd")
        self.assertEqual((sorted(cy["names"]), len(cy["games"]), cy["tot"]["Kills"]), (["Cyd", "Cyd.1"], 1, 3))  # one game, both rows
        self.assertIn("assumed", page)

    def test_demo_link(self):
        page = (self.out / "m" / "cccccccccccc-0.html").read_text(encoding="utf-8")
        self.assertIn('href="https://x.test/d/a%20%231%20100%25.zip"', page)

    def test_escaped(self):
        page = (self.out / "m" / "aaaaaaaaaaaa-0.html").read_text(encoding="utf-8")
        self.assertNotIn("<b>Evil", page); self.assertIn("&lt;b&gt;Evil", page)
        self.assertIn("Duck-3</span> <span class=\"muted\">(bot)", page)
        search = json.loads((self.out / "names.json").read_text(encoding="utf-8"))  # one row per player, most games first
        self.assertEqual(search[0][0], "Ann"); self.assertEqual((search[0][2], sorted(search[0][3])), (2, ["Ann", "Ann.x"]))
        for p in self.out.rglob("*.html"):  # every link inside the site points at a page that exists
            for href in re.findall(r'href="([^"#:]+)"', p.read_text(encoding="utf-8")):
                with self.subTest(page=p.name, href=href): self.assertTrue((p.parent / href).resolve().exists())

if __name__ == "__main__":
    unittest.main()
