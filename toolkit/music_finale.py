#!/usr/bin/env python3
"""Original 'final mission' score, synthesized from scratch (no samples, no existing songs).
Usage: music_finale.py seconds out.wav [scene_cut_times...]   → 44.1 kHz stereo WAV.
D minor, 140 BPM: 16th-note bass ostinato, supersaw pads, brass-like stabs, big drums, risers into cuts, impacts on cuts."""
import sys, numpy as np, wave
from scipy.signal import butter, sosfilt
SR = 44100
dur = float(sys.argv[1]); out = sys.argv[2]; cuts = [float(c) for c in sys.argv[3:]]
n = int(dur * SR); rng = np.random.default_rng(1337)
L = np.zeros(n); R = np.zeros(n)
bpm = 140; beat = 60 / bpm; bar = 4 * beat; s16 = beat / 4
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
def saw(f, t, det=0.0): return 2 * ((t * f * (1 + det)) % 1) - 1
def lp(x, fc, order=2): return sosfilt(butter(order, min(fc, SR / 2 - 100) / (SR / 2), 'low', output='sos'), x)
def hp(x, fc): return sosfilt(butter(2, fc / (SR / 2), 'high', output='sos'), x)
def add(buf, i, x, g=1.0):
    if i >= n: return
    if i < 0: x = x[-i:]; i = 0
    m = min(len(x), n - i); buf[i:i + m] += g * x[:m]
def both(i, x, g=1.0, pan=0.0): add(L, i, x, g * (1 - max(0, pan))); add(R, i, x, g * (1 + min(0, pan)))
def adsr(m, a, d, s, r):
    e = np.full(m, s, float); ai, di, ri = int(a * SR), int(d * SR), int(r * SR)
    e[:ai] = np.linspace(0, 1, max(1, ai))[:len(e[:ai])]
    e[ai:ai + di] = np.linspace(1, s, max(1, di))[:len(e[ai:ai + di])]
    if ri: e[-ri:] *= np.linspace(1, 0, ri)
    return e
# progression: Dm Bb C A  (i VI VII V)
chords = [[62, 65, 69], [58, 62, 65], [60, 64, 67], [57, 61, 64]]
roots = [38, 34, 36, 33]
intro_bars = 1   # pad + riser only, drums drop in after
nbars = int(dur / bar) + 2
for b in range(nbars):
    s0 = int(b * bar * SR)
    if s0 >= n: break
    ch, rt = chords[b % 4], roots[b % 4]
    m = int(bar * SR); t = np.arange(m) / SR
    # supersaw pad, filter opens over each 4-bar phrase
    pad = sum(saw(hz(x + 12 * o), t, d) for x in ch for o in (0, 1) for d in (-.006, 0, .007)) / 18
    pad = lp(pad, 1200 + 2600 * ((b % 4) / 3)) * adsr(m, .05, .3, .8, .25)
    both(s0, pad, .16, -.3); both(s0, np.roll(pad, 300), .16, .3)
    if b < intro_bars: continue
    # 16th-note bass ostinato with octave jumps
    pat = [0, 0, 12, 0, 0, 12, 0, 7, 0, 0, 12, 0, 0, 12, 10, 7]
    for k in range(16):
        l = int(s16 * SR * .92); tb = np.arange(l) / SR; f = hz(rt + pat[k])
        x = lp(saw(f, tb) + .6 * saw(f, tb, .01), 900 + 500 * (k % 4 == 0)) * adsr(l, .002, .06, .55, .03)
        both(s0 + int(k * s16 * SR), x, .30)
    # brass-like stabs on syncopated hits
    for pos in (0, 3, 6, 10, 12):
        l = int(s16 * SR * (2.5 if pos in (0, 12) else 1.6)); tb = np.arange(l) / SR
        x = sum(saw(hz(c), tb, d) for c in ch for d in (-.004, .004)) / 6
        x = lp(x, 2600) * adsr(l, .008, .12, .45, .06)
        both(s0 + int(pos * s16 * SR), x, .17, .15 if pos % 2 else -.15)
    # high arp on the second half of each phrase
    if b % 4 >= 2:
        for k in range(16):
            l = int(s16 * SR); tb = np.arange(l) / SR; m2 = ch[k % 3] + 24
            x = np.sign(np.sin(2 * np.pi * hz(m2) * tb)) * np.exp(-tb * 22)
            both(s0 + int(k * s16 * SR), lp(x, 5000), .045, .5 if k % 2 else -.5)
# drums
start = intro_bars * bar
k = 0
while start + k * beat < dur:
    i = int((start + k * beat) * SR)
    l = int(.45 * SR); tb = np.arange(l) / SR
    kick = np.sin(2 * np.pi * np.cumsum(45 + 140 * np.exp(-tb * 28)) / SR) * np.exp(-tb * 7)
    both(i, np.tanh(kick * 2.2), .55)
    if k % 4 == 0:   # taiko-ish boom on the downbeat
        boom = np.sin(2 * np.pi * np.cumsum(70 + 60 * np.exp(-tb * 10)) / SR) * np.exp(-tb * 4)
        both(i, lp(boom + .3 * rng.standard_normal(l) * np.exp(-tb * 30), 900), .35)
    if k % 2 == 1:   # snare with tail
        l2 = int(.6 * SR); t2 = np.arange(l2) / SR
        sn = hp(rng.standard_normal(l2), 900) * (np.exp(-t2 * 16) + .12 * np.exp(-t2 * 4)) + .5 * np.sin(2 * np.pi * 190 * t2) * np.exp(-t2 * 25)
        both(i, sn, .28)
    for h in range(2):   # 8th hats
        hl = int(.05 * SR); hh = hp(rng.standard_normal(hl), 7000) * np.exp(-np.arange(hl) / SR * 70)
        both(i + int(h * beat / 2 * SR), hh, .09 if h else .06, .3)
    k += 1
# risers into each cut, impact + tom fill on each cut
for c in cuts:
    rl = int(1.6 * SR); a = int((c - 1.6) * SR); tr = np.linspace(0, 1, rl)
    rise = hp(rng.standard_normal(rl), 800) * tr ** 2.5
    sweep = saw(1, np.cumsum(200 + 1800 * tr ** 2) / SR) * tr ** 3 * .3
    both(a, rise * .22 + sweep * .25)
    il = int(1.8 * SR); ti = np.arange(il) / SR
    imp = np.sin(2 * np.pi * np.cumsum(55 + 90 * np.exp(-ti * 6)) / SR) * np.exp(-ti * 2.2) + .25 * lp(rng.standard_normal(il), 400) * np.exp(-ti * 3)
    both(int(c * SR), np.tanh(imp * 1.8), .55)
    for j, f in enumerate((180, 150, 120, 95)):   # tom fill leading in
        tl = int(.25 * SR); tt = np.arange(tl) / SR
        both(int((c - beat + j * s16) * SR), np.sin(2 * np.pi * f * tt) * np.exp(-tt * 14), .3, (j - 1.5) / 3)
# master
st = np.stack([L, R], 1)
fi, fo = int(.5 * SR), int(2.0 * SR)
st[:fi] *= np.linspace(0, 1, fi)[:, None]; st[-fo:] *= np.linspace(1, 0, fo)[:, None]
st = np.tanh(st * 1.6); st /= np.abs(st).max(); st *= .89
with wave.open(out, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((st * 32767).astype(np.int16).tobytes())
