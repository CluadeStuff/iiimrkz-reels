#!/usr/bin/env python3
"""One entry point for every iiiMrkz Reel tool. Nothing is replaced: each spec goes to the editor that fits it.

  python3 make_reel.py spec.json out/name     -> out/name.mp4
  python3 make_reel.py tiles spec.json [...]  -> JSON list of map tiles the specs need (fetch them from the GTA VI Countdown artifact)

  spec with "scenes" -> build.py + render.py   (classic house Reel: map flyover, info cards)
  spec with "beats"  -> beast.py               (hook-first edit; uses render.py's map, music_finale.py's score, and optional gameplay clips)
Both share: Kokoro am_adam @1.12, music_finale.py, the iiiMrkz- watermark and the app's map tiles (TILES env)."""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

def tiles(specs):
    scenes = []
    for p in specs:
        S = json.load(open(p))
        for b in S.get('scenes', []) + S.get('beats', []):
            if b.get('gx') is not None: scenes.append({'gx': b['gx'], 'gy': b['gy']})
            for pt in b.get('pan', []): scenes.append({'gx': pt[0], 'gy': pt[1]})
        bg = S.get('title', {}).get('bg') if isinstance(S.get('title'), dict) else None
        if bg: scenes.append({'gx': bg['gx'], 'gy': bg['gy']})
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'scenes': scenes}, f)
    man = os.environ.get('MANIFEST', os.path.join(HERE, 'manifest.js'))
    subprocess.run([sys.executable, os.path.join(HERE, 'tiles_needed.py'), man, f.name], check=True)

if __name__ == '__main__':
    if sys.argv[1] == 'tiles': tiles(sys.argv[2:]); sys.exit()
    spec, out = sys.argv[1], sys.argv[2]
    S = json.load(open(spec))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tool = 'beast.py' if 'beats' in S else 'build.py'
    print('using', tool)
    subprocess.run([sys.executable, os.path.join(HERE, tool), spec, out], check=True)
