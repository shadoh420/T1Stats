"""review.py's name keys and clan tags, with nothing learned from teams (an empty facts folder). Each case is a real
player name style; the comments name the clan where a veteran told us.

Run: python -m unittest test_review
"""
import io, os, runpy, sys, tempfile, unittest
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

class ReviewTest(unittest.TestCase):
    def test_keys_and_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["FACTS"], os.environ["OUT"] = tmp, str(Path(tmp) / "out.md")
            try:
                with redirect_stdout(io.StringIO()): g = runpy.run_path(str(Path(__file__).with_name("review.py")))
            finally:
                del os.environ["FACTS"], os.environ["OUT"]
        for name, keys, tags in CASES:
            with self.subTest(name=name):
                self.assertEqual((sorted(g["keys"](name)), sorted(g["tags_of"](name))), (keys, tags))

if __name__ == "__main__":
    unittest.main()
