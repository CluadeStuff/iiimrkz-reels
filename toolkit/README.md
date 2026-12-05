# iiiMrkz Reel toolkit (all tools, working together)

Nothing here replaces anything. The classic house editor and the new hook-first editor live side by side, share the same
map, voice, score and watermark, and `make_reel.py` sends each spec to the right one. Add new tools next to these.

| File | What it does |
|---|---|
| `make_reel.py` | One entry point. `make_reel.py spec.json out/name` picks the editor; `make_reel.py tiles spec.json` lists map tiles needed. |
| `render.py` + `build.py` | Classic house Reel (approved Nov 20, 2026): map flyover per scene, info cards, intro/outro. Spec uses `scenes`. |
| `beast.py` | Hook-first "MrBeast-style" edit (Dec 3, 2026). Spec uses `beats`. Imports `render.py` for the map and runs `music_finale.py` for the score. |
| `music_finale.py` | Original "final mission" score, used by both editors. |
| `tiles_needed.py` | Map tiles a classic spec needs (`make_reel.py tiles` wraps it for both spec kinds). |
| `specs/` | `example_spec.json` (classic Reel #1), `hunted.json` + `dominator.json` (first beast Reels), `gameplay_example.json` (beast on the user's own clips). |

## Shared house rules
Kokoro voice **am_adam** at speed 1.12 · `music_finale.py` ducked under the voice · watermark `iiiMrkz-` top right ·
full title card on frame 0 (it becomes the Instagram/TikTok cover) · facts only from the GTA VI Countdown Guide · no story spoilers ·
no map credit in captions (a tiny, faint one in the video is fine).

## beast.py at a glance
- Beat types: `title` (hook slam, siren/alert, frame 0 = cover), `tease` (mystery reward, open loop), `map` (pin fly-in, label, chips, stamp, optional knockout `ko`),
  `container` (countdown + beeps), `fight` (text slams with shots), `reward` (`$???` counter → amount, confetti, item reveal), `cta` (send-to-a-friend + follow).
- Every beat gets word-by-word pop captions (`nocap` to turn off), whip transitions, punch-ins, shakes, flashes and synced SFX; a progress bar runs on top.
- **Gameplay mode:** add `"clip": {"src": "clips/x.mp4", "start": 0, "speed": 1, "x": 0.5, "zoom": 1, "audio": 0.35}` to any beat (or to `title` for a reward-first hook).
  The clip fills the screen (center-cropped to 9:16), map beats show a corner minimap with the pin, and game sound plays low under the narrator.
  Paths are relative to the spec file.
- Optional per beat (Dec 5, 2026): `"dim": 0-255` sets how dark the gameplay is under that beat, and `"light": true` drops the rays/glow so the gameplay stays visible (tease, fight, reward). `title` also takes `"dim"`. Defaults are unchanged.
- Screen recordings of an already-edited video: build a clean 9:16 "plate" first (crop the gameplay band above the old captions, blurred copy behind it), then point every clip at the plate with `"audio": 0`. See `specs/fast_furious_gameplay.json`.

## Setup (fresh session)
1. `pip install kokoro-onnx soundfile --break-system-packages`; download `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin` from
   `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/` into `/home/claude/tts` (or set `TTS_DIR`).
2. Get `tiles/manifest.js` from the GTA VI Countdown artifact, run `MANIFEST=manifest.js python3 make_reel.py tiles spec.json`, fetch those tiles from the artifact, set `TILES` to the folder holding `1..4/`.
3. `TILES=... python3 make_reel.py spec.json out/name`. Check frame 0 (`ffmpeg -i out/name.mp4 -frames:v 1 f0.png`) and a few stills before using it.
   For quick looks: `STILLS=0,120,300 TILES=... python3 beast.py spec.json out/name` writes JPG stills only.
