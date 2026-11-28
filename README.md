# oddcosmos-fact-videos

Turns a data file of true, sourced "weirdest facts in the universe" (animals, planets, space and more) into vertical 1080x1920 short videos. Each video opens with a hook in the first second, then states the fact over open-license footage of the thing it talks about, with a free AI voice and handwriting-style text that writes itself in the lower part of the screen. English (default) and Arabic with `--lang ar`. Free tools only, no API keys.

## How a video is built

1. **Hook** (first 3 seconds): a quick flash and zoom punch, a category tag, and the hook line written out. Three hook styles per fact: `question`, `number`, `contradiction`.
2. **Fact lines**: one short sentence per scene over NASA, Wikimedia or other open-license images and video, with a slow Ken Burns move.
3. **Outro**: the source name and a follow line.

The text is drawn with Pillow and libraqm, so Arabic letters join and run right to left correctly.

## Quick start

```bash
pip install -r requirements.txt      # Pillow, edge-tts. Also needs ffmpeg
python scripts/check_facts.py        # every fact needs a source URL, a check date, licensed media
python scripts/fetch_assets.py       # fonts and media into assets/
python build_video.py venus-day-longer-than-year --hook contradiction   # English; add --lang ar for Arabic
```

The MP4 lands in `out/`. About 35 seconds of video takes under two minutes on one CPU core.

You can also run it in GitHub Actions: Actions, "Render a weird-facts short", Run workflow. The MP4 is attached as an artifact. Nothing is posted anywhere.

## Add a fact

Add an entry to `data/facts.json`: category, hooks (each language), `lines` per language, `claims` (exactly what the source supports), `source` with URL and `checked` date, and `media` with credit, license and page. Then run `python scripts/check_facts.py` and `python scripts/make_sources.py`.

Rules the checker enforces: no fact without a source URL and a check date, re-verify after 365 days, media license must be public domain, CC0, CC BY, CC BY-SA, Pexels or Pixabay. Do not add a fact you have not read in its source. Where a number depends on a definition, say so in `claims` (for example Venus: the 243 day figure is one full rotation).

## Included sample facts

| id | category | source |
| --- | --- | --- |
| venus-day-longer-than-year | planets | NASA Science |
| octopus-three-hearts | animals | Smithsonian Ocean |
| neutron-star-teaspoon | space | NASA Science |

Credits for every image, clip and font are in [SOURCES.md](SOURCES.md).

## Known limits

- Voice uses Microsoft Edge online voices through `edge-tts`. It is free and needs no key, but it is an unofficial route, so check Microsoft's terms before monetizing. If it fails, the script retries and falls back to a second voice.
- Footage is only as good as what open archives hold for a topic. Some clips are low resolution or dark.
- No background music yet.

## License

MIT, see [LICENSE](LICENSE). Media and fonts keep their own licenses, listed in SOURCES.md.
