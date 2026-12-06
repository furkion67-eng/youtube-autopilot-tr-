# YouTube analysis tools

The six helper utilities are installed as runnable Python scripts. They use only Python's standard library (Python 3.10+ recommended).

## Commands

```bash
python tools/yt-script/hookscore.py --hook "Your opening line goes here"
python tools/yt-package/title.py --title "A specific YouTube title" --thumb "THUMB TEXT"
python tools/yt-edit/deadair.py transcript.srt
python tools/yt-chapters/chapters.py transcript.srt
python tools/yt-retention/retention.py retention.csv
python tools/yt-viral/swipe.py collected.json --min 2.0
```

Add `--json` to each command for machine-readable output where supported. Chapter generation imports the shared SRT/VTT/Whisper parser from `tools/yt-edit/deadair.py`.

## Input formats

- Chapters/edit: SRT, VTT, or Whisper JSON segments
- Retention: CSV export from YouTube Studio (at least 8 numeric data points)
- Viral swipe: JSON list of public video records with `channel`, `title`, `views`, and optional `url`; each channel needs at least four videos for a meaningful median

These tools analyze and draft. They do not edit video files, scrape logged-in accounts, or publish content. The hook score and title score are heuristics, not performance predictions.
