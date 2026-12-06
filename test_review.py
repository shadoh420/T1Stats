"""review.py's name keys and clan tags, with nothing learned from teams (an empty facts folder). Each case is a real
player name style; the comments name the clan where a veteran told us.

Run: python -m unittest test_review
"""
import io, json, os, runpy, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

CASES = [  # name, keys, tags
    ("[420] shadoh", ["shadoh"], ["420"]),
    ("shadoh [420]", ["shadoh"], ["420"]),
    ("420 shadoh", ["420shadoh", "shadoh"], ["420"]),
    ("-mL- danger", ["danger"], ["ml"]),
    ("cabana |RT|", ["cabana"], ["rt"]),
    ("Slick Rick", ["slickrick"], []),  # a plain word after a space stays
    ("sDt evolvo", ["evolvo", "sdtevolvo"], ["sdt"]),
    ("Elixir WR", ["elixir", "elixirwr"], ["wr"]),
    ("[IL]-Sharp.wtf?!", ["sharp", "sharpwtf"], ["il", "wtf"]),
    ("())shadoh))>", ["shadoh"], ["(()", "))>"]),  # Crayons ("())" kept as its mirror, "(()")
    ("--shadoh-->", ["shadoh"], ["--", "-->"]),  # Arrows
    ("-W- SlotR", ["slotr"], ["w"]),
    ("SlotR|NuTz", ["slotr", "slotrnutz"], ["nutz"]),
    ("K e L o", ["kelo"], []),  # spaced out, not tags
    ("^iG^QuaidPanda", ["quaidpanda"], ["ig"]),
    ("TsN|k3vorkian", ["k3vorkian", "tsnk3vorkian"], ["tsn"]),
    ("Sharp|sitting", ["sharp"], []),  # an away note
    (":[SpaceGhost]:", ["spaceghost"], [":["]),  # Red Death: ":[" … "]:", not ":<" … ">:"
    ("E|C-Army", ["army"], ["e|c"]),
    ("Fury E|C", ["fury"], ["e|c"]),
    ("HF*|T Incylador", ["incylador"], ["hf|t"]),  # a rank star
    ("....xcom....", ["xcom"], ["..."]),  # team nothing
    (".:.malice", ["malice"], [".:."]),
    ("=S3= Bimbo", ["bimbo"], ["s3"]),  # South Side SToners
    ("td|E-RoCk", ["erock", "tderock"], ["td"]),
    ("Bohica-=VuP=-", ["bohica"], ["vup"]),  # Vex Ubiquity Project
    ("*Calric-=VuP=-*", ["calric"], ["vup"]),
    ("?E? SetupsClaus", ["setupsclaus"], ["?e?"]),
    ("z2.AkumA", ["akuma", "z2akuma"], ["z2"]),
    ("i$: Apollo", ["apollo", "iapollo"], ["i$"]),  # Insane Stylez
    ("$$MoNeY$$", ["money"], []),
    ("[Andy-RG-]", ["andy", "andyrg"], ["rg"]),  # Run and Gun
    ("Dr.AkumA", ["akuma", "drakuma"], ["dr"]),  # doctors
    ("-69- AgnoStick", ["agnostick"], ["69"]),
]

ANSWERS = [  # decisions.jsonl lines, in order
    {"people": [["A", "B"], ["C"]], "by": "me"},  # A = B, both different from C
    {"people": [["B", "C"]], "by": "me"},  # later: B = C, which replaces my B / C answer but joins A and C, answered different
    {"people": [["D"], ["E"]], "by": "me"},
    {"people": [["TSI[tm] ", "TSI[tm]"]], "by": "me"},  # exact names: the trailing space stays
]

FRIENDS = {  # answers/ files downloaded from the online page
    "ann.jsonl": [{"people": [["F", "G"]], "by": "ann", "at": "2026-12-01T00:00:00Z"},
                  {"people": [["D", "E"]], "by": "ann", "at": "2026-12-01T00:00:00Z"}],  # disagrees with me: a tie
    "bob.jsonl": [{"people": [["F"], ["G"]], "by": "bob", "at": "2026-12-02T00:00:00Z"}],  # disagrees with ann on F / G
    "dan.jsonl": [{"people": [["F"], ["G"]], "by": "dan", "at": "2026-11-30T00:00:00Z"}],  # sides with bob, earlier
    "cat.jsonl": [{"people": [["J", "K"]], "unsure": ["L"], "by": "cat", "at": "2026-12-03T00:00:00Z"}],  # L: not sure
    "eve.jsonl": [{"people": [["Uma", "[X]Uma"]], "unsure": ["Uma[Y]"], "by": "eve"}],  # part of a group in the demo
    "wallet.jsonl": [{"people": [["H", "Hx"], ["I"]], "by": "Gotchyawallet", "at": "2026-12-06T06:00:00Z"},  # a pub split:
                     {"people": [["N"], ["O"]], "by": "Gotchyawallet", "at": "2026-12-08T00:00:00Z"}],  # only "same" counts
}

def span(slot, name, a, b, team=0): return [{"Type": "join", "Client": slot, "Player": name, "Team": team, "Ms": a * 1000},
                                            {"Type": "leave", "Client": slot, "Player": name, "Ms": b * 1000}]
DEMO = {"Duration": 1_200_000, "Matches": [], "Players": [], "Events":  # one demo, no teams: nothing learned from it
        span(1, "Zed", 0, 600) + span(2, "Zed.1", 500, 1200)            # crashed, rejoined as Zed.1: 100 s overlap
        + span(3, "[A]Kilo", 0, 600) + span(4, "[B]Kilo", 560, 1200)    # left 40 s after a new name joined
        + span(5, "Moe", 0, 1200) + span(6, "[X]Moe", 60, 1200)         # both playing for 19 minutes
        + [{"Type": "kill", "Player": "Moe", "Other": "[X]Moe", "Ms": 300_000},  # and fighting: Moe killed [X]Moe
           {"Type": "grab", "Player": "Moe", "Team": 0, "Ms": 400_000},
           {"Type": "kill", "Player": "Moe", "Other": "Zed", "Ms": 30_000}]   # before [X]Moe joined: not counted
        + span(7, "Pip", 0, 1200) + span(8, "[X]Pip", 300, 360)         # on together for a minute: says nothing
        + span(9, "Rex", 0, 1200) + span(10, "[X]Rex", 60, 1200, -1)    # one only watching: says nothing
        + span(11, "Ivy", 0, 1200) + span(12, "[X]Ivy", 60, 1200, -1)   # watched, then joined a team at 600 s:
        + [{"Type": "team", "Client": 12, "Player": "[X]Ivy", "Team": 1, "Ms": 600_000}]  # 10 minutes playing
        + span(13, "Uma", 0, 100) + span(14, "[X]Uma", 200, 300) + span(15, "Uma[Y]", 400, 500)}  # never together

class ReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); (tmp / "facts").mkdir(); (tmp / "answers").mkdir()
            (tmp / "facts" / "0123456789ab.json").write_text(json.dumps(DEMO), encoding="utf-8")
            (tmp / "decisions.jsonl").write_text("".join(json.dumps(a) + "\n" for a in ANSWERS), encoding="utf-8")
            for name, lines in FRIENDS.items():
                (tmp / "answers" / name).write_text("".join(json.dumps(a) + "\n" for a in lines), encoding="utf-8")
            env = {"FACTS": tmp / "facts", "OUT": tmp / "out.md", "DECISIONS": tmp / "decisions.jsonl",
                   "CANDIDATES": tmp / "c.json", "ANSWERS": tmp / "answers"}
            os.environ.update({k: str(v) for k, v in env.items()})
            try:
                with redirect_stdout(io.StringIO()): cls.g = runpy.run_path(str(Path(__file__).with_name("review.py")))
            finally:
                for k in env: del os.environ[k]
            cls.page = json.loads((tmp / "c.json").read_text(encoding="utf-8"))

    def test_keys_and_tags(self):
        for name, keys, tags in CASES:
            with self.subTest(name=name):
                self.assertEqual((sorted(self.g["keys"](name)), sorted(self.g["tags_of"](name))), (keys, tags))

    def test_joined_tags(self):  # of two parts split by "|" or "^": a tag learned from teammates, else the part with more partners
        partners, learned = self.g["partners"], self.g["learned_words"]
        partners.update({"nova": {"bridude", "wc", "bounty"}, "virus": {"epic", "kaoz"}, "rt": {"skully", "freak", "gargan"},
                         "skully": {"rt", "urt"}, "carn0va": {"5150", "x"}, "dabomb": {"5150", "w", "z"}})
        learned.add("5150")  # every player on the team wears |5150|
        team = self.g["team_parts"]; learned.add("wc"); team["NoVA|WC"] = {"nova"}  # beside NOVA|BriDuDE|, though |WC| is a clan
        try:
            for name, keys, tags in [("NOVA|BriDuDE|", ["bridude"], ["nova"]), ("NoVA|WC", [], ["nova"]),
                                     ("Epic^virus", ["epic"], ["virus"]), ("Skully|RT", ["skully"], ["rt"]),
                                     ("|5150|DaBomb", ["dabomb"], ["5150"]), ("carn0va|5150|", ["carn0va"], ["5150"])]:
                with self.subTest(name=name):
                    self.assertEqual((sorted(self.g["keys"](name)), sorted(self.g["tags_of"](name))), (keys, tags))
        finally:
            partners.clear(); learned.difference_update({"5150", "wc"}); team.pop("NoVA|WC")

    def test_symbol_tags(self):  # a tag of symbols only keeps its shape; its end mirrors its start
        norm = self.g["norm_tag"]
        self.assertEqual(norm(":["), norm("]:"))
        self.assertEqual(len({norm(":["), norm(":<"), norm("(:"), norm(":[]"), norm(":(")}), 5)
        self.assertEqual(norm("[pEw]"), "pew")

    def test_answers(self):
        answer, done, suggest = self.g["answer"], self.g["done"], self.g["suggest"]
        self.assertEqual(answer(("A", "B")), "same")
        self.assertEqual(answer(("B", "C")), "same")  # my later line replaces my earlier one
        self.assertIsNone(answer(("A", "D")))
        self.assertEqual(answer(("TSI[tm]", "TSI[tm] ")), "same")
        self.assertEqual([p for p, _ in self.g["conflicts"]], [("A", "C")])
        self.assertEqual(self.page["conflicts"][0]["a"], "A")
        self.assertTrue(done(["A", "B"])); self.assertFalse(done(["A", "B", "D"]))
        self.assertEqual(suggest(["A", "B", "D", "E"]), [["A", "B"], ["D"], ["E"]])

    def test_reconnects_and_time_together(self):
        strength, together = self.g["strength"], self.g["together_min"]
        self.assertEqual((strength(("Zed", "Zed.1")), together(("Zed", "Zed.1"))), ("same", 0))
        self.assertEqual((strength(("[A]Kilo", "[B]Kilo")), together(("[A]Kilo", "[B]Kilo"))), ("likely same", 0))
        self.assertEqual((strength(("Moe", "[X]Moe")), together(("Moe", "[X]Moe"))), ("different", 19))
        self.assertEqual((strength(("Pip", "[X]Pip")), together(("Pip", "[X]Pip"))), ("open", 0))
        self.assertEqual((strength(("Rex", "[X]Rex")), together(("Rex", "[X]Rex"))), ("open", 0))
        self.assertEqual((strength(("Ivy", "[X]Ivy")), together(("Ivy", "[X]Ivy"))), ("different", 10))

    def test_what_they_did_together(self):
        activity = self.g["activity"]
        self.assertEqual(activity(("Moe", "[X]Moe")), "on the same team; Moe had 1 kill, 0 deaths, 1 flag touch; "
                         "[X]Moe had 0 kills, 1 death, 0 flag touches; Moe killed [X]Moe 1 time")
        self.assertEqual(activity(("Ivy", "[X]Ivy")), "on opposite teams; Ivy did nothing recorded (no kills, deaths or "
                         "flag touches): maybe away; [X]Ivy did nothing recorded (no kills, deaths or flag touches): maybe away")
        self.assertEqual(activity(("Pip", "[X]Pip")), "")

    def test_assumed_one_person(self):
        assumed, answer = self.g["assumed"], self.g["answer"]
        self.assertTrue(assumed(["Zed", "Zed.1"]))  # a reconnect, nobody answered, never playing at the same time
        self.assertTrue(assumed(["[A]Kilo", "[B]Kilo"]))  # left as the other joined
        self.assertFalse(assumed(["Pip", "[X]Pip"]))  # only the name matches: left for people
        self.assertFalse(assumed(["Moe", "[X]Moe"]))  # played at the same time: left for people
        self.assertFalse(assumed(["Uma", "[X]Uma", "Uma[Y]"]))  # someone answered part of it: only answers count
        self.assertIsNone(answer(("Uma", "Uma[Y]")))
        self.assertEqual({g["label"] for g in self.page["groups"] if g["auto"]}, {"kilo", "zed"})

    def test_prefill(self):  # the page's starting guess: one person unless seen playing together; not an assumption
        prefill = self.g["prefill"]
        self.assertEqual(prefill(["Pip", "[X]Pip"]), [["Pip", "[X]Pip"]])  # only the name matches: still pre-filled as one
        self.assertEqual(prefill(["Moe", "[X]Moe"]), [["Moe"], ["[X]Moe"]])  # played at the same time
        pip = next(g for g in self.page["groups"] if g["label"] == "pip")
        self.assertEqual((pip["suggest"], pip["auto"]), ([["Pip", "[X]Pip"]], False))

    def test_friends_answers(self):
        answer = self.g["answer"]
        self.assertIsNone(answer(("D", "E")))  # me against ann: mine counts no more than hers, so a tie
        self.assertEqual(answer(("F", "G")), "different")  # bob and dan against ann
        self.assertEqual(self.g["disagree"], [(("D", "E"), "ann: same, me: different"),
                                              (("F", "G"), "ann: same, bob: different, dan: different")])
        self.assertEqual(answer(("J", "K")), "same")
        self.assertIsNone(answer(("J", "L")))  # "not sure" leaves L open for someone else
        self.assertEqual((answer(("H", "Hx")), answer(("H", "I")), answer(("N", "O"))), ("same", None, "different"))
        self.assertFalse(self.g["done"](["J", "K", "L"]))

class ServerTest(unittest.TestCase):
    def test_saves_answers_from_its_own_page_only(self):
        import http.server, threading, urllib.error, urllib.request
        from review_server import handler
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); (tmp / "c.json").write_text('{"groups": []}', encoding="utf-8")
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(tmp / "c.json", tmp / "d.jsonl"))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            root = f"http://127.0.0.1:{server.server_port}"
            def post(body, origin=root):
                req = urllib.request.Request(root + "/decide", data=json.dumps(body).encode(), headers={"Origin": origin})
                try: return urllib.request.urlopen(req).status
                except urllib.error.HTTPError as e: return e.code
            try:
                self.assertIn(b"who's who", urllib.request.urlopen(root + "/").read())
                self.assertEqual(urllib.request.urlopen(root + "/candidates.json").read(), b'{"groups": []}')
                self.assertEqual(post({"people": [["A"]]}, origin="http://evil.example"), 403)
                self.assertEqual(post({"people": "A"}), 400)
                self.assertEqual(post({"people": [["A", "B"]], "unsure": "C"}), 400)
                self.assertEqual(post({"people": [["TSI[tm] ", "<AvA> \"x\""], ["B"]], "unsure": ["C"], "by": "me"}), 200)
                saved = [json.loads(l) for l in urllib.request.urlopen(root + "/decisions.jsonl").read().decode().splitlines()]
                self.assertEqual([(s["people"], s["unsure"], s["by"]) for s in saved], [([["TSI[tm] ", "<AvA> \"x\""], ["B"]], ["C"], "me")])
            finally:
                server.shutdown(); server.server_close()

if __name__ == "__main__":
    unittest.main()
