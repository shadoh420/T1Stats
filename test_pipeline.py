"""pipeline.py against a local HTTP server: a nested archive with a duplicate recording, an MD5 mismatch, a skipped
mp3, a gone archive (404) found through its demo page, and a resumed run that has nothing left to do. Needs 7-Zip and
the T1DemoStuff Release build.

Run: python -m unittest test_pipeline
"""
import functools, hashlib, http.server, io, json, struct, subprocess, sys, tempfile, threading, unittest, zipfile
from pathlib import Path

here = Path(__file__).resolve().parent

def recording(pov):
    packet = bytes([4])  # an empty packet: the parser refuses a recording with none
    return struct.pack("<II", pov, 0) + struct.pack("<IBH", 100, 255, len(packet)) + packet + struct.pack("<I", 0xffffffff)

def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name); info.external_attr = 1  # DOS read-only: 7-Zip keeps it, as from a rar
            z.writestr(info, data)
    return buf.getvalue()

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

class PipelineTest(unittest.TestCase):
    def test_archives_to_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); site = tmp / "site"; site.mkdir(); urls = []
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            root = f"http://127.0.0.1:{server.server_port}"
            def put(kind, name, data, md5=None, listed=True):
                folder = f"{kind}/{md5 or hashlib.md5(data).hexdigest()}"
                if data is not None: (site / folder).mkdir(parents=True); (site / folder / name).write_bytes(data)
                if listed: urls.append(f"{root}/{folder}/{name}")
                return f"{root}/{folder}/{name}"
            def page(path, html):
                (site / path).mkdir(parents=True, exist_ok=True); (site / path / "index.html").write_text(html, encoding="utf-8")
            try:
                a, b, c, d = (recording(n) for n in (2048, 2049, 2050, 2051))
                t2 = b"\x11Tribes2 Recording\x04\x00" + bytes(40)  # TribalWar's archive mixes in Tribes 2 demos
                put("demos-archive", "match one.zip", zipped({"a.rec": a, "inner/more.zip": zipped({"a copy.rec": a, "b.rec": b}),
                                                              "katabatic.rec": t2,
                                                              "readme.txt": b"skipped", "notes": b"tried, not a recording"}))
                put("demos-archive", "bad.rec", b, md5="0" * 32)
                e = recording(2052)
                put("demos-archive", "bare #1.zip", e)  # a recording named .zip, and a "#" in the name
                put("demos-archive", "cast.mp3", b"ID3")
                gone = put("demos-archive", "gone & lost.zip", None, md5="1" * 32)
                c_link = put("demos-recs", "gone & lost.rec", c, listed=False)
                d_link = put("demos-recs", "gone & lost.rec", d, listed=False)
                page("t1/demos", '<a href="/t1/demos/x/">gone &amp; lost.rec</a> <a href="/t1/demos/y/">gone &amp; lost.rec</a>')
                page("t1/demos/x", f'<a href="{c_link.replace("&", "&amp;")}">rec</a> <a href="{gone.replace("&", "&amp;")}">zip</a>')
                page("t1/demos/y", f'<a href="{d_link}">rec</a> <a href="{root}/demos-archive/{"2" * 32}/gone.zip">zip</a>')
                (tmp / "list.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
                run = lambda: subprocess.run([sys.executable, "-I", str(here / "pipeline.py"), "--out", str(tmp / "out"), "--site", root,
                                              "--list", str(tmp / "list.txt"), "--pause", "0"], capture_output=True, text=True, check=True)
                run()
                rows = [json.loads(l) for l in (tmp / "out/manifest.jsonl").read_text(encoding="utf-8").splitlines()]
                self.assertEqual([(r["file"], r["status"]) for r in rows],
                                 [("match one.zip", "ok"), ("bad.rec", "error"), ("bare #1.zip", "ok"), ("cast.mp3", "skipped"),
                                  ("gone & lost.zip", "ok")], rows)
                self.assertEqual(([r["status"] for r in rows[2]["recs"]], rows[2].get("not_archive")), (["ok"], True))
                rows = rows[:2] + rows[3:]
                self.assertEqual(sorted(r["status"] for r in rows[0]["recs"]), ["duplicate", "ok", "ok", "tribes2"])
                self.assertTrue(all(r["parser"] for r in rows[0]["recs"] if r["status"] == "ok"))
                self.assertEqual([Path(p).name for p in rows[0]["not_recs"]], ["notes"])
                self.assertIn("MD5", rows[1]["error"])
                self.assertEqual(rows[3]["from"], [c_link])  # not the other demo page's recording
                self.assertEqual([r["sha256"] for r in rows[3]["recs"]], [hashlib.sha256(c).hexdigest()])
                facts = sorted(p.stem for p in (tmp / "out/facts").glob("*.json"))
                self.assertEqual(facts, sorted(hashlib.sha256(x).hexdigest() for x in (a, b, c, e)))
                self.assertFalse((tmp / "out/work").exists())
                failed = (tmp / "out/failed.md").read_text(encoding="utf-8")
                self.assertIn("| bad.rec | ValueError: MD5", failed); self.assertIn("1 failed.", failed)
                self.assertIn("0 to go", run().stdout)  # resumed: the error waits for --retry-errors
            finally:
                server.shutdown(); server.server_close()

if __name__ == "__main__":
    unittest.main()
