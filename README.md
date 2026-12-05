# T1Stats

Historical Tribes 1 stats from the demos on [TribesArchive](https://tribesarchive.org/t1/), built with
[T1DemoStudio](https://github.com/shadoh420/T1DemoStuff)'s `--facts` export.

- `pipeline.py`: downloads each file in TribesArchive's bulk list one at a time, extracts it, writes
  `facts/<sha256>.json` for each recording, deletes the files and records the archive in `manifest.jsonl`. It resumes
  where it stopped. Needs Python 3.9+, the .NET 8 runtime, 7-Zip and a Release build of T1DemoStuff next to this repo.
- `facts/`: one JSON per distinct recording (schema in T1DemoStuff's `Program.cs`, `DemoFacts`).
- `manifest.jsonl`: one line per archive: URL, MD5/SHA-256, status, and each recording's hash, status and parser
  version.

```
python -I pipeline.py --limit 50
```
