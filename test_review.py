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
    ("())shadoh))>", ["shadoh"], ["())", "))>"]),  # Crayons
    ("--shadoh-->", ["shadoh"], ["--", "-->"]),  # Arrows
    ("-W- SlotR", ["slotr"], ["w"]),
    ("SlotR|NuTz", ["slotr", "slotrnutz"], ["nutz"]),
    ("K e L o", ["kelo"], []),  # spaced out, not tags
    ("^iG^QuaidPanda", ["quaidpanda"], ["ig"]),
    ("TsN|k3vorkian", ["k3vorkian", "tsnk3vorkian"], ["tsn"]),
    ("Sharp|sitting", ["sharp"], []),  # an away note
    (":[SpaceGhost]:", ["spaceghost"], [":"]),  # Red Death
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
    {"people": [["A", "B"], ["C"]]},  # A = B, both different from C
    {"people": [["B", "C"]]},  # later: B = C, which overrides B / C but now joins A and C, answered different
    {"people": [["D"], ["E"]]},
    {"people": [["TSI[tm] ", "TSI[tm]"]]},  # exact names: the trailing space stays
]

FRIENDS = {  # answers/ files downloaded from the online page
    "ann.jsonl": [{"people": [["F", "G"]], "by": "ann", "at": "2026-12-01T00:00:00Z"},
                  {"people": [["D", "E"]], "by": "ann", "at": "2026-12-01T00:00:00Z"}],  # yours says different: yours wins
    "bob.jsonl": [{"people": [["F"], ["G"]], "by": "bob", "at": "2026-12-02T00:00:00Z"}],  # disagrees with ann on F / G
    "cat.jsonl": [{"people": [["J", "K"]], "unsure": ["L"], "by": "cat", "at": "2026-12-03T00:00:00Z"}],  # L: not sure
}

class ReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); (tmp / "facts").mkdir(); (tmp / "answers").mkdir()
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

    def test_answers(self):
        answer, done, suggest = self.g["answer"], self.g["done"], self.g["suggest"]
        self.assertEqual(answer(("A", "B")), "same")
        self.assertEqual(answer(("B", "C")), "same")  # the later line wins
        self.assertEqual(answer(("D", "E")), "different")
        self.assertIsNone(answer(("A", "D")))
        self.assertEqual(answer(("TSI[tm]", "TSI[tm] ")), "same")
        self.assertEqual([p for p, _ in self.g["conflicts"]], [("A", "C")])
        self.assertEqual(self.page["conflicts"][0]["a"], "A")
        self.assertTrue(done(["A", "B"])); self.assertFalse(done(["A", "B", "D"]))
        self.assertEqual(suggest(["A", "B", "D", "E"]), [["A", "B"], ["D"], ["E"]])

    def test_friends_answers(self):
        answer = self.g["answer"]
        self.assertEqual(answer(("D", "E")), "different")  # your answer beats ann's
        self.assertEqual(answer(("F", "G")), "different")  # bob answered later
        self.assertEqual(self.g["disagree"], [(("F", "G"), "ann: same, bob: different")])  # but it's listed for you
        self.assertEqual(answer(("J", "K")), "same")
        self.assertIsNone(answer(("J", "L")))  # "not sure" leaves L open for someone else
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
