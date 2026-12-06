# T1Stats

Stats from old Tribes 1 games, read out of the demo recordings on [TribesArchive](https://tribesarchive.org/t1/) by
[T1DemoStudio](https://github.com/shadoh420/T1DemoStuff).

## Help sort out who's who

**[Open the review page](https://shadoh420.github.io/T1Stats/)**: no account or install needed.

Back in the day the same player often went by several names: with a clan tag, without one, spaced out differently,
or with a new tag after switching clans. The computer grouped names that *might* be the same person, but it needs
people who were there to say yes or no. On the page:

1. Type your name at the top.
2. Each name has a letter. Same letter = same person, different letters = different people. The computer has filled
   in its best guess.
3. Guess right? Press Enter (or click Save). Wrong? Click a letter and pick another. Don't know some of the names?
   Set those to "? not sure" and save the rest. Don't know any? Skip it.
4. When you're done, click **Download my answers** and send the file to whoever sent you the link.

Splitting the work? Each person takes a range of letters with "Names from ... to ...".

To save time, a group nobody has answered is assumed to be one person when every name is tied to the others by a
strong clue (a reconnect, a clan switch, the same name and tag) and no two of them played at the same time. A matching
name alone isn't enough. Those groups are hidden; "Show: assumed one person" lists them to check or correct. "Show: review later" lists
groups answered as one person where two names still played at the same time (often an impostor: I, l and 1 look
alike in the game's font).

## For whoever collects the answers

- Put the answer files friends send you into the `answers/` folder, as they are.
- Run `python -I review.py`, then commit `answers/`, `candidates.json` and `duplicates.md`. The page then shows those
  groups as answered for everyone.
- Everyone's answers count the same, yours included: where people disagree, the majority decides, a tie stays
  undecided, and `duplicates.md` lists it under "People disagree". To answer on your own PC (saving into
  `decisions.jsonl`, which counts like any other answer file), run `python -I review_server.py` and open
  http://127.0.0.1:8765/.
- Aliases no name rule could find go in `decisions.jsonl` by hand, one line each:
  ``{"people": [["av0n`", "justin`"]], "by": "your name", "note": "how you know"}``.

## What's here

- `facts/`: one file per distinct recording: players, teams, kills, flag caps, chat and so on (schema in
  T1DemoStuff's `Program.cs`, `DemoFacts`).
- `pipeline.py`: downloads every file in TribesArchive's bulk list one at a time, unpacks it, writes the facts and
  deletes the download. It resumes where it stopped, and for archives that are gone from the server it fetches the
  recordings from their demo pages. Needs Python 3.9+, the .NET 8 runtime, 7-Zip and a Release build of T1DemoStuff
  next to this folder. `python -I pipeline.py --limit 50`
- `manifest.jsonl`: one line per downloaded file and what came of it. `failed.md`: the files that still fail, with links.
- `review.py`: finds names that may be one person and the clues for each pair (reconnects, playing at the same time,
  clan switches), learns clan tags and name themes, and applies the answers. Writes `duplicates.md` (the full list)
  and `candidates.json` (what the page shows). It never merges anything on its own.
- `index.html`: the review page. `review_server.py`: the same page on your own PC, saving answers straight to the repo.
- `build.py`: the stats site (`python -I build.py` writes `site/`, with the stats pages in `site/stats/` and the review
  page at the root). Names count as one player when answered same or assumed one person; one game recorded by several
  people counts once; matches with fewer than two players on teams are left out. Glicko-2 ratings per mod, a month at
  a time, from team results. `stats.css`: its look.
- `dates.py`: when each recording was made, from TribesArchive's demo list or the file name, into `dates.json`
  (`python -I dates.py` after new recordings; build.py only reads the file).
- `test_pipeline.py`, `test_review.py`, `test_build.py`: checks, run with `python -m unittest`.
