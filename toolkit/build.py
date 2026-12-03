#!/usr/bin/env python3
"""Narrated Reel: build.py spec.json outbase  → outbase.mp4 (narration + transition whooshes, no music)."""
import json, sys, subprocess, os, numpy as np, soundfile as sf
from kokoro_onnx import Kokoro
HERE = os.path.dirname(os.path.abspath(__file__)); TTS = os.environ.get('TTS_DIR', '/home/claude/tts')
spec, out = sys.argv[1], sys.argv[2]
S = json.load(open(spec)); N = S['narration']; VOICE = S.get('voice', 'am_adam'); speed = S.get('speed', 1.12)
k = Kokoro(f'{TTS}/kokoro-v1.0.int8.onnx', f'{TTS}/voices-v1.0.bin')
def say(t): a, sr = k.create(t, voice=VOICE, speed=speed, lang='en-us'); return a.astype(np.float32), sr
lines = [say(N['intro'])] + [say(t) for t in N['scenes']] + [say(N['outro'])]
SR = lines[0][1]; lead = .25; tail = .55
durs = [max(3.0, len(a) / SR + lead + tail) for a, _ in lines]
S['dur_intro'] = durs[0]; S['dur_outro'] = durs[-1] + .4
for sc, d in zip(S['scenes'], durs[1:-1]): sc['dur'] = max(4.5, d)
tmp = out + '.spec.json'; json.dump(S, open(tmp, 'w'))
subprocess.run([sys.executable, f'{HERE}/render.py', tmp, out], check=True)
total = json.load(open(out + '.json'))['duration']
starts = [0, S['dur_intro']]; 
for sc in S['scenes']: starts.append(starts[-1] + sc['dur'])
mix = np.zeros(int(total * SR) + SR, np.float32)
for (a, _), st in zip(lines, starts):
    i = int((st + lead) * SR); mix[i:i + len(a)] += a
rng = np.random.default_rng(7)
for st in starts[1:]:
    a = int((st - .3) * SR); l = int(.6 * SR)
    if a < 0: continue
    nz = np.convolve(rng.standard_normal(l), np.ones(40) / 40, 'same').astype(np.float32)
    mix[a:a + l] += .35 * nz * np.sin(np.linspace(0, np.pi, l)) ** 2
mix = mix[:int(total * SR)]
# voice at 24k → 44.1k, then duck an original score under it
from scipy.signal import resample_poly
voice = resample_poly(mix, 147, 80).astype(np.float32); VSR = 44100
voice = voice / max(1e-6, np.abs(voice).max()) * .95
subprocess.run([sys.executable, f'{HERE}/music_finale.py', str(total), out + '.music.wav'] + [str(x) for x in starts[1:]], check=True)
mus, _ = sf.read(out + '.music.wav'); mus = mus[:len(voice)]
if len(mus) < len(voice): mus = np.pad(mus, ((0, len(voice) - len(mus)), (0, 0)))
env = np.convolve(np.abs(voice), np.ones(4410) / 4410, 'same'); env = np.clip(env / (env.max() + 1e-9) * 6, 0, 1)
duck = 1 - .55 * env   # about -7 dB under the narrator
final = mus * (.30 * duck)[:, None] + voice[:, None]; sf.write(out + '.voice.wav', voice, VSR)
final /= max(1e-6, np.abs(final).max()); final *= .95
sf.write(out + '.wav', final, VSR)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', out + '.video.mp4', '-i', out + '.wav', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '25', '-maxrate', '3M', '-bufsize', '6M', '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-af', 'loudnorm=I=-14:TP=-1.5', '-shortest', '-movflags', '+faststart', out + '.mp4'], check=True)
print('done', total, [round(d, 2) for d in durs])
