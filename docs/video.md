# The learning video

`tools/video/` makes the video "How an AI learned to play football" in Python only: no video editor. It replays matches
with the real engine, draws every frame with Pillow (the look of the web game, `web/game/render.js`), draws the Elo charts with
matplotlib and writes an H.264 MP4 with the ffmpeg that comes with `imageio-ffmpeg`. Your voiceover is mixed in from audio files,
one per scene, in English and in Italian.

## Install (once)

```
.venv/bin/pip install pillow matplotlib imageio imageio-ffmpeg     # or: pip install -e '.[video]' in the main checkout
```

## Make it

```
python3 tools/video/make_video.py --list                  # scenes, start times, lengths, what is not trained yet
python3 tools/video/make_video.py --sheet rl_1v1          # 12 frames of one scene as a PNG (quick look)
python3 tools/video/make_video.py --only rl --preview     # one chapter (or scene ids, comma-separated), 960x540 at 15 fps
python3 tools/video/make_video.py                         # the whole video in English: local/video/learning_en.mp4
python3 tools/video/make_video.py --lang it               # in Italian: learning_it.mp4
```

Everything it writes is in `local/video/` (never pushed): the videos, a `.srt` subtitle file next to each, `narration_<lang>.md`
(the text to read per scene with the time it has) and `cache/` (the replayed matches; delete it to replay them).
1080p renders at about 7 times real time on this Mac, so the whole video takes a few minutes.

## Record the voice

1. Open `local/video/narration_en.md` (and `_it.md`). Every scene has an id, its time and a first draft of what to say. The draft
   is in `tools/video/storyboard.json` (`say.en` / `say.it`); rewrite it there, in your own words, and run again.
2. Record one file per scene: `local/video/voice/en/<scene id>.m4a` (also `.mp3`, `.wav`), and the same under `voice/it/`. Any
   recorder works (QuickTime: File > New Audio Recording). A scene without a voice file stays silent.
3. Run `make_video.py` again: every scene lasts as long as its voice (plus 0.4 s before and after) and at least its `seconds`,
   so the video grows to fit the narration (about 15 min of pictures now; about 20 with the voice).

## The storyboard

`tools/video/storyboard.json`: chapters of scenes, played in order. Each scene has an `id` (also the voice file's name), a
`type`, `seconds` (the least it lasts), texts as `{"en": ..., "it": ...}` and the voice draft `say`. The types:

| type | shows | main fields |
|---|---|---|
| `title` | a chapter card | `tag`, `title`, `sub` |
| `text` | a heading and bullets appearing one by one | `title`, `bullets` |
| `match` | a match replayed by the engine | `home`, `away` (brains), `size`, `start` (`kickoff` or `puzzle`: rounds from a random layout that end at the first goal), `seed`, `want_goal` (try seeds until the home side scores), `home_team` (its shirt), `chart` (Elo curve beside it: `runs`, `labels`) |
| `grid` | up to 6 brains on the same puzzle at the same time | `cells` [{`home`, `label`}], `away`, `size`, `seed` |
| `recording` | one of your matches (`local/recordings`), a ring and "YOU" on the player you control | `pick` ({`won`, `margin`, `index`: -1 newest, `opponent`} or {`file`}), `goal` (start `lead` s before your n-th goal) or `at` (seconds) |
| `elo_curve` | estimated Elo over training, drawing itself | `runs`, `labels`, `concat` (stages one after the other) |
| `ranking` | player Elo bars of one size (one scale only) | `entries` [{`brain`, `label`, `color`}], `size` |

Brains (`tools/video/sim.py`): `ckpt:<name>` (out_5v5/ckpt), `best:<run>`, `model:<path>`, `random:<like>[:<seed>]` (a never
trained net in the shape of `<like>`: update 0), `team:<id>` (a team with its own players), `none` (an empty half: 1v0).

**Training not finished?** A scene whose net does not exist yet is drawn as a "coming soon" card (`--list` shows them as
MISSING). When the run is done, run `make_video.py` again and the match is there. To add a later generation, add a scene with
`"home": "best:<new run>"` (and an entry in `better_ranking`).

## What the numbers mean

The badges and charts read this machine's lab read-only (`tools/video/sources.py`): `estimated Elo` of a checkpoint during its
run (`local/lab.db`, at the run's own team size and protocol: compare within one run), `Elo` of a player and `Team Elo` of a team
(`local/elo.db`, the newest ratings; two separate scales, AGENTS.md "Judge correctly"). The ranking scene shows player Elo of one
size only. Ratings move as more matches are played: re-render before publishing to show the current ones.

## Files

- `tools/video/make_video.py`: the command line; voice, narration, subtitles, the MP4.
- `tools/video/storyboard.json`: the scenes and the texts.
- `tools/video/scenes.py`: the scene types; `draw.py`: pitch, players, captions; `charts.py`: the Elo curves.
- `tools/video/sim.py`: brains, replayed matches (cached), your recordings; `sources.py`: the ratings and estimates.
