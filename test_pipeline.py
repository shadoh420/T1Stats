"""pipeline.py on local files (file:// URLs): a nested archive with a duplicate recording, an MD5 mismatch, a skipped
mp3, and a resumed run that has nothing left to do. Needs 7-Zip and the T1DemoStuff Release build.

Run: python -m unittest test_pipeline
"""
import hashlib, io, json, struct, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

here = Path(__file__).resolve().parent

def recording(pov):
    packet = bytes([4])  # an empty packet: the parser refuses a recording with none
    return struct.pack("<II", pov, 0) + struct.pack("<IBH", 100, 255, len(packet)) + packet + struct.pack("<I", 0xffffffff)

def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items(): z.writestr(name, data)
    return buf.getvalue()

class PipelineTest(unittest.TestCase):
    def test_archives_to_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); site = tmp / "site"; urls = []
            def publish(name, data, md5=None):
                folder = site / (md5 or hashlib.md5(data).hexdigest()); folder.mkdir(parents=True)
                (folder / name).write_bytes(data); urls.append((folder / name).as_uri())
            a, b = recording(2048), recording(2049)
            publish("match one.zip", zipped({"a.rec": a, "inner/more.zip": zipped({"a copy.rec": a, "b.rec": b})}))
            publish("bad.rec", b, md5="0" * 32)
            publish("cast.mp3", b"ID3")
            (tmp / "list.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
            run = lambda: subprocess.run([sys.executable, "-I", str(here / "pipeline.py"), "--out", str(tmp / "out"),
                                          "--list", str(tmp / "list.txt"), "--pause", "0"], capture_output=True, text=True, check=True)
            run()
            rows = [json.loads(l) for l in (tmp / "out/manifest.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([(r["file"], r["status"]) for r in rows], [("match one.zip", "ok"), ("bad.rec", "error"), ("cast.mp3", "skipped")], rows)
            self.assertEqual(sorted(r["status"] for r in rows[0]["recs"]), ["duplicate", "ok", "ok"])
            self.assertIn("MD5", rows[1]["error"])
            self.assertTrue(all(r["parser"] for r in rows[0]["recs"] if r["status"] == "ok"))
            facts = sorted(p.stem for p in (tmp / "out/facts").glob("*.json"))
            self.assertEqual(facts, sorted({hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()}))
            self.assertFalse((tmp / "out/work").exists())
            self.assertIn("0 to go", run().stdout)  # resumed: the error waits for --retry-errors

if __name__ == "__main__":
    unittest.main()
