# T1Stats

Historical Tribes 1 stats from the demos on [TribesArchive](https://tribesarchive.org/t1/), built with
[T1DemoStudio](https://github.com/shadoh420/T1DemoStuff)'s `--facts` export.

- `pipeline.py`: downloads each file in TribesArchive's bulk list one at a time, extracts it, writes
  `facts/<sha256>.json` for each recording, deletes the files and records the archive in `manifest.jsonl`. It resumes
  where it stopped. About half the listed archives are gone (404); for those it downloads the recordings from their
  demo pages' own links instead. Needs Python 3.9+, the .NET 8 runtime, 7-Zip and a Release build of T1DemoStuff next to this repo.
- `facts/`: one JSON per distinct recording (schema in T1DemoStuff's `Program.cs`, `DemoFacts`).
- `manifest.jsonl`: one line per archive: URL, MD5/SHA-256, status, and each recording's hash, status and parser
  version. A retried URL gets a new line; its last line counts.
- `failed.md`: the files that still fail (the error and a link), rebuilt after each run.
- `review.py`: groups player names that may be one person (clan tags, spacing, case stripped) with the evidence for
  each pair (reconnects, playing at the same time, clan switches), plus learned clan tags and name themes. Writes
  `duplicates.md` and `candidates.json` (not committed); merges nothing. `test_review.py` pins its tag rules and how
  answers apply.
- `review_server.py` + `review.html`: the review page. Each group's names get letters (same letter, same person),
  pre-filled from the evidence; Enter saves, S all one person, D all different, arrows skip. Answers are appended to
  `decisions.jsonl`, which `review.py` applies on its next run (a later answer replaces an earlier one; conflicts are
  listed). Add aliases no name rule finds by hand, as one line: ``{"people": [["av0n`", "justin`"]], "by": "...", "note": "..."}``.

```
python -I review.py
python -I review_server.py      # then open http://127.0.0.1:8765/
```

```
python -I pipeline.py --limit 50
```
