"""When each recording was made: python -I dates.py  ->  dates.json ({recording sha256: "YYYY-MM-DD"})

Recordings hold no date. TribesArchive's demo list (https://tribesarchive.org/t1/demos/) gives one per recording;
a recording is found there by its file name, and by its recorder when the name is listed more than once. Failing
that, a date in the file name is used ("(TWL-2003-03-27)", "4-30-2000_s3", "(01-31-02)"), read month first.
Recordings with neither stay out of the file; build.py leaves their games out of the ratings only.
"""
import collections, datetime, html, json, re, sys, urllib.request
from pathlib import Path

LIST = "https://tribesarchive.org/t1/demos/"
here = Path(__file__).resolve().parent

def listed(page):
    """{file name, lowercase: [(recorder, date or ""), ...]} from the demo list's rows."""
    cell = lambda c: html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
    out = collections.defaultdict(list)
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        c = [cell(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)][-4:]  # name, recorder, server, date
        if len(c) == 4: out[c[0].lower()].append((c[1], c[3] if re.fullmatch(r"\d{4}-\d\d-\d\d", c[3]) else ""))
    return out

def valid(y, m, d):
    y = y + 2000 if y < 50 else y + 1900 if y < 100 else y
    try: return datetime.date(y, m, d).isoformat() if 1998 <= y <= 2015 else None
    except ValueError: return None

def from_name(name):
    if m := re.search(r"(?<!\d)((?:19|20)\d\d)[-_.](\d\d)[-_.](\d\d)(?!\d)", name): return valid(int(m[1]), int(m[2]), int(m[3]))
    for i in range(len(name)):  # month first, day first if that can't be; overlapping tries ("pt1-1-25-08")
        if m := re.match(r"(?<!\d)(\d{1,2})([-_.])(\d{1,2})\2(\d{4}|\d\d)(?!\d)", name[i:]):
            if i and name[i - 1].isdigit(): continue
            a, b, y = int(m[1]), int(m[3]), int(m[4])
            if d := valid(y, a, b) or valid(y, b, a): return d
    return None

def main():
    with urllib.request.urlopen(urllib.request.Request(LIST, headers={"User-Agent": "t1-stats-pipeline"}), timeout=120) as r:
        by_name = listed(r.read().decode("utf-8", errors="replace"))
    dates, how = {}, collections.Counter()
    for line in open(here / "manifest.jsonl", encoding="utf-8"):
        row = json.loads(line)
        for x in row.get("recs", []):
            f = here / "facts" / f"{x['sha256']}.json"
            if x.get("status") != "ok" or x["sha256"] in dates or not f.exists(): continue
            name = x["path"].replace("\\", "/").rsplit("/", 1)[-1]
            if name == "download.rec": name = row["file"]  # a bare recording: its own file name
            cands = by_name.get(name.lower(), [])
            recorder = json.loads(f.read_text(encoding="utf-8")).get("Recorder", "")
            got = {d for who, d in cands if who == recorder and d} or {d for _, d in cands if d}
            got = {d for d in got if d <= "2015"}  # later ones are upload dates ("pj-pt1-1-25-08.zip": 2025-01-01)
            if len(got) == 1: dates[x["sha256"]] = got.pop(); how["TribesArchive"] += 1
            elif d := from_name(name) or from_name(row["file"]): dates[x["sha256"]] = d; how["file name"] += 1
            else: how["none"] += 1
    (here / "dates.json").write_text(json.dumps(dict(sorted(dates.items())), indent=0), encoding="utf-8")
    print(dict(how))

if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        assert from_name("(TWL-2003-03-27)-LordKermit-KoV_W-DX-1.rec") == "2003-03-27"
        assert from_name("4-30-2000_s3_NuTz_SB_sepultura.rec") == "2000-04-30"
        assert from_name("(scrim-1-20-03)KoVvsW-CC-Kerm.rec") == "2003-01-20"
        assert from_name("(2011-04-03 19_25)-hurlz(2_37)_D-dx-lt.rec") == "2011-04-03"
        assert from_name("16-1-05-SpSvsELF-SC-HoF-grailer.rec") == "2005-01-16"  # day first: no month 16
        assert from_name("marv chase rv vs rt sh map3 (12.12.2010).rec") == "2010-12-12"
        assert from_name("Pach_PUB_4_5_00.rec") == "2000-04-05"
        assert from_name("PJ-pt1-1-25-08.rec") == "2008-01-25"
        assert from_name("5150_OGL_Sticks.rec") is None and from_name("13-45-99.rec") is None
        row = '<tr><td></td><td><a>KBDvsR2-dbx.rec</a></td><td><a>{KBD}dbx</a></td><td>Combat</td><td>1999-02-04</td></tr>'
        assert listed(row) == {"kbdvsr2-dbx.rec": [("{KBD}dbx", "1999-02-04")]}
        print("ok")
    else: main()
