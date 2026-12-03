#!/usr/bin/env python3
"""Print the app's map tile paths a Reel spec needs (JSON list), so a fresh session can fetch only those.
Usage: tiles_needed.py manifest.js spec.json [spec2.json ...]"""
import json, re, sys
man = json.loads(re.search(r'=\s*(\{.*\})', open(sys.argv[1]).read(), re.S).group(1))
need = [f'tiles/{z}/{k}.jpg' for z in ('1', '2', '3') for k in man[z]]
have4 = set(man['4'])
for sp in sys.argv[2:]:
    for sc in json.load(open(sp))['scenes']:
        px, py = (sc['gx'] + 16384) / 2, (16384 - sc['gy']) / 2
        hw, hh = 1080 / 2 / .5 + 600, 1920 / 2 / .5 + 600
        for Y in range(int(py - hh) // 512, int(py + hh) // 512 + 1):
            for X in range(int(px - hw) // 512, int(px + hw) // 512 + 1):
                k = f'{Y}_{X}'
                if k in have4: need.append(f'tiles/4/{k}.jpg')
print(json.dumps(sorted(set(need))))
