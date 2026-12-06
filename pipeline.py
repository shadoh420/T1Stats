"""Phase 2 pipeline: TribesArchive's files to --facts JSON, one archive at a time (T1DemoStuff PLAN.md, "Phase 2").

For each URL in the archive's bulk list (https://tribesarchive.org/about/, "Bulk Downloads"), in list order:
download it and check its MD5 against the URL's hash folder, extract it with 7-Zip into an empty folder (archives
inside it too), run T1DemoStudio's `--facts` on each .rec, save facts/<sha256>.json (a recording already saved is a
duplicate), delete the files, and append a line to manifest.jsonl. The disk holds one archive at a time.

A listed archive that is gone (404) falls back to its recordings' own links on the site's demo pages (rec_links).

Every extracted file that isn't an archive or a known non-demo type is tried: some recordings have no .rec extension.
One of those that doesn't parse, or has no players, is listed under not_recs rather than failing the archive.

Resumable: a URL with a manifest line is skipped; --retry-errors tries failed ones, and archives that gave no
recordings, again (a URL's last line counts).
Audio (.mp3 shoutcasts) is recorded as skipped without downloading. Tribes 2 recordings (in TribalWar's archive) are
recorded with status "tribes2" and not parsed.

Usage: python -I pipeline.py [--out .] [--limit N] [--cap-gb 2] [--pause 3] [--retry-errors]
                             [--list URL-or-file] [--dll path] [--7z path]

The second source, the TribalWar demo archive rehosted by groove (https://twdemos.iateyourbaby.com/demos/; he agreed
to separate batches): --list tw-list.txt, its 548 files that TribesArchive lacks or holds at another size. The listing
quotes links with ', so names holding an apostrophe were missed at first; the last 4 lines were added by hand (2026-12-06).
Smaller finds: --list other-list.txt, files on files.nastyhobbit.org and the Junkyard whose names nobody else has.
"""
import argparse, datetime, hashlib, html, json, os, re, shutil, stat, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

LIST = "https://tribesarchive.org/download/tribesarchive-t1-files.txt"
SITE = "https://tribesarchive.org"
AGENT = "t1-stats-pipeline"
ARCHIVES = {".zip", ".rar", ".7z"}
# Not recordings. Anything else extracted is tried: some recordings have no .rec extension ("0wNaGe", "AJvsFTM").
OTHER = {".txt", ".nfo", ".doc", ".rtf", ".htm", ".html", ".url", ".ini", ".cfg", ".cs", ".dll", ".exe", ".bat", ".jpg",
         ".jpeg", ".gif", ".png", ".bmp", ".ico", ".wav", ".mp3", ".vol", ".mis", ".dts", ".ted", ".bik", ".avi", ".mpg"}
here = Path(__file__).resolve().parent

def fetch(url, timeout=120):
    parts = urllib.parse.urlsplit(url, allow_fragments=False)  # "#" is part of some file names ("tricked#2.zip")
    if parts.scheme in ("http", "https"):  # file names hold spaces, "&", "$" and literal "%"
        url = urllib.parse.urlunsplit(parts._replace(path=urllib.parse.quote(parts.path, safe="/")))
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=timeout)

def download(url, target):
    md5, sha, size = hashlib.md5(), hashlib.sha256(), 0
    with fetch(url) as r, open(target, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk); md5.update(chunk); sha.update(chunk); size += len(chunk)
    return md5.hexdigest(), sha.hexdigest(), size

def extract(seven, archive, into):
    """Extract an archive and any archives inside it (3 levels). Returns 7-Zip's complaints, if any."""
    notes, todo = [], [archive]
    for depth in range(3):
        found = []
        for n, a in enumerate(todo):
            out = into / f"x{depth}-{n}"
            p = subprocess.run([seven, "x", "-y", "-bd", "-o" + str(out), str(a)], capture_output=True, text=True, errors="replace")
            if p.returncode: notes.append(f"7z exit {p.returncode} on {a.name}: " + (p.stderr.strip().splitlines() or ["?"])[-1][:200])
            if a != archive: os.chmod(a, stat.S_IWRITE); a.unlink()  # extracted, so maybe read-only
            found += [q for q in out.rglob("*") if q.is_file() and q.suffix.lower() in ARCHIVES]
        if not (todo := found): break
    return notes

def remove(folder):
    """Delete the work folder; files extracted from rars can be read-only, which rmtree can't delete on Windows."""
    def writable(func, path, exc): os.chmod(path, stat.S_IWRITE); func(path)
    if folder.exists(): shutil.rmtree(folder, onexc=writable)

def rec_links(site, url, name, demos, pause):
    """Some listed archives are gone (404) while the site still serves their recordings under demos-recs/<md5>/.
    Finds them on the demo pages whose recording has the archive's name and whose Source File is this archive."""
    if not demos:  # the demo listing, fetched once: recording name (no extension) -> demo pages
        with fetch(site + "/t1/demos/") as r: page = r.read().decode("utf-8")
        for href, text in re.findall(r'<a href="(/t1/demos/[^"]*/)"[^>]*>\s*([^<]+?)\s*</a>', page):
            demos.setdefault(Path(html.unescape(text)).stem.lower(), []).append(href)
    links = []
    for href in demos.get(Path(name).stem.lower(), []):
        time.sleep(pause)
        with fetch(site + href) as r: page = r.read().decode("utf-8")
        found = [html.unescape(h) for h in re.findall(r'href="([^"]*/demos-(?:archive|recs)/[0-9a-f]{32}/[^"]*)"', page)]
        if any("/demos-archive/" in h and urllib.parse.unquote(h) == urllib.parse.unquote(url) for h in found):
            links += [h for h in found if "/demos-recs/" in h and h not in links]
    return links

def facts_for(dll, rec, facts_dir):
    data = rec.read_bytes(); sha = hashlib.sha256(data).hexdigest()
    entry = {"sha256": sha, "bytes": len(data)}
    if b"Tribes2 Recording" in data[:32]: return entry | {"status": "tribes2"}  # another game: TribalWar's archive has both
    target = facts_dir / f"{sha}.json"
    if target.exists(): return entry | {"status": "duplicate"}
    p = subprocess.run(["dotnet", str(dll), "--facts", str(rec)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    if p.returncode:  # the exception's message, not its stack trace
        lines = [l.strip() for l in p.stderr.splitlines() if l.strip() and not l.strip().startswith("at ")]
        return entry | {"status": "error", "error": (lines or ["?"])[0][:300]}
    facts = json.loads(p.stdout)  # refuse to save anything that doesn't parse
    if rec.suffix.lower() != ".rec" and not facts.get("Players"):  # a file that only happens to parse
        return entry | {"status": "error", "error": "no players"}
    tmp = target.with_suffix(".tmp"); tmp.write_text(p.stdout, encoding="utf-8"); tmp.replace(target)
    return entry | {"status": "ok", "parser": facts.get("Parser"), "warning": facts.get("Warning")}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(here)); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--cap-gb", type=float, default=2.0); ap.add_argument("--pause", type=float, default=3.0)
    ap.add_argument("--retry-errors", action="store_true"); ap.add_argument("--list", default=LIST)
    ap.add_argument("--site", default=SITE)
    ap.add_argument("--dll", default=str(here.parent / "T1DemoStuff/bin/Release/net8.0/T1DemoStudio.dll"))
    ap.add_argument("--7z", dest="seven", default=r"C:\Program Files\7-Zip\7z.exe")
    a = ap.parse_args()
    out = Path(a.out); facts_dir = out / "facts"; work = out / "work"; manifest = out / "manifest.jsonl"
    facts_dir.mkdir(parents=True, exist_ok=True)
    remove(work)  # a run stopped mid-archive leaves its files here

    if re.match(r"https?://", a.list):
        with fetch(a.list) as r: text = r.read().decode("utf-8")
        (out / "list.txt").write_text(text, encoding="utf-8")
    else:
        text = Path(a.list).read_text(encoding="utf-8")
    urls = [u.strip() for u in text.splitlines() if u.strip()]
    done = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            row = json.loads(line); done[row["url"]] = "empty" if row.get("note") == "no recordings" else row["status"]
    todo = [u for u in urls if u not in done or (a.retry_errors and done[u] in ("error", "empty"))]
    print(f"{len(urls)} in the list, {len(urls) - len(todo)} done, {len(todo)} to go", flush=True)

    downloaded = archives = 0; demos = {}
    for url in todo:
        if a.limit and archives >= a.limit: break
        if downloaded >= a.cap_gb * 2**30: print("download cap reached", flush=True); break
        name = urllib.parse.unquote(url.rsplit("/", 1)[-1]); ext = Path(name).suffix.lower()
        folder = url.rsplit("/", 2)[-2]
        row = {"url": url, "file": name, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        if ext == ".mp3":
            row["status"] = "skipped"; row["note"] = "audio"
        else:
            archives += 1
            work.mkdir(parents=True)
            try:
                if archives > 1: time.sleep(a.pause)
                target = work / ("download" + ext)
                try:
                    md5, sha, size = download(url, target)
                    downloaded += size
                    row |= {"md5": md5, "sha256": sha, "bytes": size}
                    if re.fullmatch(r"[0-9a-f]{32}", folder) and folder != md5:
                        raise ValueError(f"MD5 {md5} doesn't match the URL's {folder}")
                    if ext in ARCHIVES:
                        notes = extract(a.seven, target, work)
                        if any("Is not archive" in n and target.name in n for n in notes):
                            # A bare recording named .zip ("me-SS.zip"): read as a recording below; an error if it isn't.
                            notes = [n for n in notes if target.name not in n]; row["not_archive"] = True
                            target.rename(work / (Path(name).stem + ".rec"))
                        else: target.unlink()
                        if notes: row["notes"] = notes
                except urllib.error.HTTPError as e:
                    # Only TribesArchive's links (in an MD5 folder) have demo pages to fall back on.
                    if e.code != 404 or not re.fullmatch(r"[0-9a-f]{32}", folder) \
                            or not (links := rec_links(a.site, url, name, demos, a.pause)): raise
                    row |= {"gone": True, "from": links, "bytes": 0}
                    for n, link in enumerate(links):
                        time.sleep(a.pause)
                        (work / f"r{n}").mkdir()
                        md5, _, size = download(link, work / f"r{n}" / urllib.parse.unquote(link.rsplit("/", 1)[-1]))
                        downloaded += size; row["bytes"] += size
                        if md5 != link.rsplit("/", 2)[-2]: raise ValueError(f"MD5 {md5} doesn't match {link}")
                found = sorted(p for p in work.rglob("*") if p.is_file() and p.suffix.lower() not in ARCHIVES | OTHER)
                row["recs"], others = [], []
                for p in found:
                    r = {"path": str(p.relative_to(work))} | facts_for(a.dll, p, facts_dir)
                    if r["status"] == "error" and p.suffix.lower() != ".rec": others.append(r["path"])  # not a recording
                    else: row["recs"].append(r)
                if others: row["not_recs"] = others
                recs = row["recs"]
                # An error: a recording that failed, or an archive 7-Zip couldn't read that gave no recordings.
                failed = any(r["status"] == "error" for r in row["recs"]) or (not recs and "notes" in row)
                row["status"] = "error" if failed else "ok"
                if not recs: row["note"] = "no recordings"
            except Exception as e:  # recorded, the run goes on; --retry-errors tries again
                row["status"] = "error"; row["error"] = f"{type(e).__name__}: {e}"[:300]
            finally:
                remove(work)
        with open(manifest, "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        recs = row.get("recs", [])
        print(f"[{archives}] {row['status']}: {name} ({row.get('bytes', 0) / 2**20:.1f} MB, {len(recs)} recs, "
              f"{sum(r['status'] == 'ok' for r in recs)} new)" + (f" {row.get('error', '')}" if row["status"] == "error" else ""), flush=True)
    print(f"done: {archives} archives, {downloaded / 2**20:.0f} MB downloaded", flush=True)
    write_failed(manifest, out / "failed.md")

def write_failed(manifest, target):
    """failed.md: every URL whose last manifest line is an error, to look into by hand."""
    last = {}
    for line in manifest.read_text(encoding="utf-8").splitlines() if manifest.exists() else []:
        row = json.loads(line); last[row["url"]] = row
    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    lines = ["# Failed downloads", "", "Rebuilt by pipeline.py from manifest.jsonl after each run. `--retry-errors` tries these again.", "",
             "| File | Error | Link |", "|---|---|---|"]
    for row in last.values():
        if row["status"] != "error": continue
        err = row.get("error") or "; ".join(f"{r['path']}: {r['error']}" for r in row.get("recs", []) if r["status"] == "error") \
              or "; ".join(row.get("notes", []))
        lines.append(f"| {cell(row['file'])} | {cell(err)} | [link]({urllib.parse.quote(row['url'], safe=':/')}) |")
    target.write_text("\n".join(lines) + f"\n\n{len(lines) - 6} failed.\n", encoding="utf-8")

if __name__ == "__main__":
    sys.exit(main())
