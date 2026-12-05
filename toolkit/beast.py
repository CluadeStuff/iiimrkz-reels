#!/usr/bin/env python3
"""iiiMrkz 'Beast' Reel builder: hook-first, high-retention edit on top of the house toolkit.
Usage: TILES=... python3 beast.py spec.json out/name   -> out/name.mp4
Keeps the house rules: Kokoro am_adam @1.12, music_finale.py score ducked under the voice, iiiMrkz- watermark,
full title card on frame 0 (the Reel/TikTok cover). Adds: hook slam, word-by-word captions, whip transitions,
punch-ins, shakes, flashes, SFX, progress bar, money counter, reward reveal, share/follow CTA."""
import json, math, os, re, subprocess, sys
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as R   # house map helpers (tiles, view, pin, grad_text, watermark, vignette)

W, H, FPS = 1080, 1920, 30
SR = 44100
INK, PINK, ORANGE, TEAL, PURPLE = R.INK, R.PINK, R.ORANGE, R.TEAL, R.PURPLE
YEL, RED, GREEN, WHITE, BLK = (255, 214, 0), (255, 40, 60), (60, 235, 120), (255, 255, 255), (0, 0, 0)
FD = '/usr/share/fonts/truetype/google-fonts/ofl/'
def F(name, s): return ImageFont.truetype(FD + name, s)
ANTON = lambda s: F('anton/Anton-Regular.ttf', s)
ARCH = lambda s: F('archivoblack/ArchivoBlack-Regular.ttf', s)
EMOJI_F = ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf', 109)

def clamp(x, a=0., b=1.): return max(a, min(b, x))
def ease_out(t): t = clamp(t); return 1 - (1 - t) ** 3
def ease_io(t): t = clamp(t); return t * t * (3 - 2 * t)
def back_out(t, s=1.9):
    t = clamp(t); t -= 1; return t * t * ((s + 1) * t + s) + 1

# ---------------------------------------------------------------- text & sprite helpers
_cache = {}
def text_img(text, font, fill=WHITE, stroke=10, stroke_fill=BLK, shadow=8, grad=None):
    key = (text, id(font), font.size, fill, stroke, stroke_fill, shadow, grad)
    if key in _cache: return _cache[key]
    d = ImageDraw.Draw(Image.new('L', (1, 1)))
    l, t, r, b = d.textbbox((0, 0), text, font=font, stroke_width=stroke)
    pad = stroke + shadow + 6
    w, h = r - l + 2 * pad, b - t + 2 * pad
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    if shadow:   # hard drop shadow (MrBeast-style depth)
        sh = Image.new('L', (w, h), 0)
        ImageDraw.Draw(sh).text((pad - l + shadow, pad - t + shadow), text, font=font, fill=255, stroke_width=stroke, stroke_fill=255)
        out.paste(Image.new('RGBA', (w, h), (0, 0, 0, 170)), (0, 0), sh)
    ImageDraw.Draw(out).text((pad - l, pad - t), text, font=font, fill=stroke_fill + (255,), stroke_width=stroke, stroke_fill=stroke_fill + (255,))
    if grad:
        m = Image.new('L', (w, h), 0); ImageDraw.Draw(m).text((pad - l, pad - t), text, font=font, fill=255)
        g = Image.new('RGBA', (w, h))
        gd = ImageDraw.Draw(g)
        for y in range(h):   # vertical gradient reads best on thick type
            u = y / max(1, h - 1)
            a, c = (grad[0], grad[1]) if u < .5 else (grad[1], grad[2])
            v = u / .5 if u < .5 else (u - .5) / .5
            gd.line([(0, y), (w, y)], fill=tuple(int(a[i] + (c[i] - a[i]) * v) for i in range(3)) + (255,))
        out.paste(g, (0, 0), m)
    else:
        ImageDraw.Draw(out).text((pad - l, pad - t), text, font=font, fill=fill + (255,))
    _cache[key] = out
    return out

def emoji(ch, size):
    key = ('emoji', ch, size)
    if key in _cache: return _cache[key]
    im = Image.new('RGBA', (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=EMOJI_F, embedded_color=True)
    bb = im.getbbox() or (0, 0, 1, 1)
    im = im.crop(bb)
    s = size / max(im.size); im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    _cache[key] = im
    return im

def glow(img, color, blur=18, strength=2.2):
    pad = blur * 2
    out = Image.new('RGBA', (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    a = Image.new('L', out.size, 0); a.paste(img.getchannel('A'), (pad, pad))
    a = a.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: min(255, int(v * strength)))
    g = Image.new('RGBA', out.size, color + (0,)); g.putalpha(a)
    out.alpha_composite(g); out.alpha_composite(img, (pad, pad))
    return out

def scaled(img, s):
    if abs(s - 1) < 1e-3: return img
    return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.BILINEAR)

def paste_c(fr, img, cx, cy, s=1.0, alpha=1.0):
    im = scaled(img, s)
    if alpha < .999:
        im = im.copy(); im.putalpha(im.getchannel('A').point(lambda v: int(v * alpha)))
    fr.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2))) if True else None

def safe_paste(fr, im, x, y):
    # alpha_composite needs the sprite inside the frame; crop if needed
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(fr.width, x + im.width), min(fr.height, y + im.height)
    if x1 <= x0 or y1 <= y0: return
    fr.alpha_composite(im.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))

def put(fr, img, cx, cy, s=1.0, alpha=1.0):
    im = scaled(img, s)
    if alpha < .999:
        im = im.copy(); im.putalpha(im.getchannel('A').point(lambda v: int(v * alpha)))
    safe_paste(fr, im, int(cx - im.width / 2), int(cy - im.height / 2))

def pill(text, bg, fg=INK, size=50, emo=None, pad=(30, 16), outline=None):
    key = ('pill', text, bg, fg, size, emo, outline)
    if key in _cache: return _cache[key]
    f = ARCH(size); d = ImageDraw.Draw(Image.new('L', (1, 1)))
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    ew = 0; e = None
    if emo: e = emoji(emo, int(size * 1.15)); ew = e.width + 14
    w, h = r - l + 2 * pad[0] + ew, int(size * 1.25) + 2 * pad[1]
    im = Image.new('RGBA', (w + 16, h + 16), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)
    dd.rounded_rectangle((8 + 6, 8 + 8, 8 + w + 6, 8 + h + 8), h // 2, fill=(0, 0, 0, 150))
    dd.rounded_rectangle((8, 8, 8 + w, 8 + h), h // 2, fill=bg + (255,), outline=(outline + (255,)) if outline else None, width=5 if outline else 0)
    x = 8 + pad[0]
    if e: im.alpha_composite(e, (x, 8 + (h - e.height) // 2)); x += ew
    dd.text((x - l, 8 + (h - (b - t)) // 2 - t), text, font=f, fill=fg)
    _cache[key] = im
    return im

# ---------------------------------------------------------------- backgrounds
def rays_set(color, n=12, size=2300):
    base = Image.new('RGBA', (size, size), (0, 0, 0, 0)); d = ImageDraw.Draw(base); c = size / 2
    for k in range(n):
        a0 = 2 * math.pi * k / n; a1 = a0 + math.pi / n * .55
        d.polygon([(c, c), (c + c * 1.5 * math.cos(a0), c + c * 1.5 * math.sin(a0)), (c + c * 1.5 * math.cos(a1), c + c * 1.5 * math.sin(a1))], fill=color + (70,))
    m = Image.new('L', (size, size), 0); ImageDraw.Draw(m).ellipse((0, 0, size, size), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(size // 6))
    base.putalpha(ImageChops.multiply(base.getchannel('A'), m))
    period = 360 / n
    return [base.rotate(period * i / 8, resample=Image.BILINEAR) for i in range(8)]

def radial(color, alpha, rx, ry):
    im = Image.new('RGBA', (W, H), color + (0,))
    m = Image.new('L', (W, H), 0)
    ImageDraw.Draw(m).ellipse((W / 2 - rx, H / 2 - ry, W / 2 + rx, H / 2 + ry), fill=alpha)
    im.putalpha(m.filter(ImageFilter.GaussianBlur(min(rx, ry) // 2)))
    return im

def grain_set(n=6):
    rng = np.random.default_rng(3); out = []
    for _ in range(n):
        g = (rng.standard_normal((H // 2, W // 2)) * 14 + 128).clip(0, 255).astype(np.uint8)
        im = Image.fromarray(g, 'L').resize((W, H), Image.NEAREST)
        out.append(im)
    return out

# ---------------------------------------------------------------- narration + word timing
def syllables(w):
    w = w.lower()
    if re.search(r'\d', w): return 2 + len(re.sub(r'\D', '', w))
    return max(1, len(re.findall(r'[aeiouy]+', w)))

def word_times(audio, sr, words):
    """estimate (start,end) per word: split speech into voiced segments by energy, map punctuation phrases onto them."""
    hop = int(.01 * sr); e = np.sqrt(np.convolve(audio ** 2, np.ones(hop) / hop, 'same'))[::hop]
    thr = e.max() * .04; voiced = e > thr
    idx = np.where(voiced)[0]
    if len(idx) == 0: return [(0, len(audio) / sr)] * len(words)
    s0, s1 = idx[0] * .01, idx[-1] * .01 + .01
    # voiced segments separated by gaps >= 90 ms
    segs, start, gap = [], idx[0], 0
    for i in range(idx[0], idx[-1] + 1):
        if voiced[i]:
            if gap >= 9: segs.append((start * .01, (i - gap) * .01)); start = i
            gap = 0
        else: gap += 1
    segs.append((start * .01, idx[-1] * .01 + .01))
    phrases, cur = [], []
    for k, w in enumerate(words):
        cur.append(k)
        if re.search(r'[,.!?;:…]$', w): phrases.append(cur); cur = []
    if cur: phrases.append(cur)
    out = [None] * len(words)
    def spread(ks, a, b):
        ws = [syllables(words[k]) for k in ks]; tot = sum(ws); t = a
        for k, wt in zip(ks, ws):
            d = (b - a) * wt / tot; out[k] = (t, t + d); t += d
    if len(phrases) == len(segs):
        for ks, (a, b) in zip(phrases, segs): spread(ks, a, b)
    else:
        spread(list(range(len(words))), s0, s1)
    return out

# ---------------------------------------------------------------- SFX (all synthesized)
rng = np.random.default_rng(11)
def _t(d): return np.arange(int(d * SR)) / SR
def env_exp(d, k): return np.exp(-_t(d) * k)
from scipy.signal import butter, sosfilt
def bp(x, lo, hi): return sosfilt(butter(2, [lo / (SR / 2), hi / (SR / 2)], 'band', output='sos'), x)
def lpf(x, fc): return sosfilt(butter(2, fc / (SR / 2), 'low', output='sos'), x)
def hpf(x, fc): return sosfilt(butter(2, fc / (SR / 2), 'high', output='sos'), x)
def sfx_whoosh(d=.42):
    t = _t(d); n = rng.standard_normal(len(t)); u = t / d
    x = np.zeros_like(n)
    for i, (a, b) in enumerate(zip(np.linspace(0, 1, 9)[:-1], np.linspace(0, 1, 9)[1:])):
        sl = slice(int(a * len(t)), int(b * len(t))); fc = 300 + 4200 * math.sin(math.pi * (a + b) / 2)
        x[sl] = bp(n, max(100, fc * .5), min(18000, fc * 1.6))[sl]
    return x * np.sin(np.pi * u) ** 1.5 * .9
def sfx_boom(d=1.6):
    t = _t(d); f = 42 + 110 * np.exp(-t * 9)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.6) + .35 * lpf(rng.standard_normal(len(t)), 300) * np.exp(-t * 6)
    return np.tanh(x * 2.2)
def sfx_hit(d=.35):
    t = _t(d); x = np.sin(2 * np.pi * np.cumsum(70 + 160 * np.exp(-t * 30)) / SR) * np.exp(-t * 11)
    x += .5 * hpf(rng.standard_normal(len(t)), 1800) * np.exp(-t * 40)
    return np.tanh(x * 1.8)
def sfx_pop(d=.09):
    t = _t(d); return np.sin(2 * np.pi * np.cumsum(1300 * np.exp(-t * 30) + 380) / SR) * np.exp(-t * 38)
def sfx_ding():
    t = _t(1.1); x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in ((2093, .5, 4), (2637, .35, 5), (3136, .3, 6), (4186, .2, 8)))
    t2 = _t(.06); click = hpf(rng.standard_normal(len(t2)), 3000) * np.exp(-t2 * 80)
    x[:len(click)] += click * .6
    return x
def sfx_kaching():
    a = sfx_ding(); t = _t(.25); bell = np.sin(2 * np.pi * 1568 * t) * np.exp(-t * 14)
    out = np.zeros(int(1.3 * SR)); out[:len(bell)] += bell * .5; out[int(.09 * SR):int(.09 * SR) + len(a)] += a
    return out
def sfx_tick():
    t = _t(.03); return hpf(rng.standard_normal(len(t)), 2500) * np.exp(-t * 160) * .7
def sfx_beep():
    t = _t(.12); return np.sign(np.sin(2 * np.pi * 1180 * t)) * .35 * (t < .1)
def sfx_heart():
    out = np.zeros(int(.6 * SR))
    for off, g in ((0, 1), (.2, .7)):
        t = _t(.25); th = np.sin(2 * np.pi * np.cumsum(60 + 40 * np.exp(-t * 25)) / SR) * np.exp(-t * 14)
        i = int(off * SR); out[i:i + len(th)] += th * g
    return np.tanh(out * 1.5)
def sfx_shot():
    t = _t(.7); x = hpf(rng.standard_normal(len(t)), 600) * np.exp(-t * 18) + np.sin(2 * np.pi * np.cumsum(55 + 120 * np.exp(-t * 20)) / SR) * np.exp(-t * 6)
    return np.tanh(x * 2.5)
def sfx_ring():
    t = _t(1.4); return np.sin(2 * np.pi * 3400 * t) * np.exp(-t * 2.2) * .25
def sfx_riser(d=1.1):
    t = _t(d); u = t / d
    x = hpf(rng.standard_normal(len(t)), 900) * u ** 2.5 * .5 + np.sin(2 * np.pi * np.cumsum(220 + 1500 * u ** 2) / SR) * u ** 3 * .35
    return x
def sfx_siren(d=1.2):
    t = _t(d); f = 750 + 380 * np.sin(2 * np.pi * 1.6 * t)
    return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * .22 * np.minimum(1, (d - t) * 4) * np.minimum(1, t * 30)
def sfx_coins():
    out = np.zeros(int(1.2 * SR))
    for k in range(14):
        i = int(rng.uniform(0, .8) * SR); t = _t(.12); f = rng.uniform(3000, 6000)
        out[i:i + len(t)] += np.sin(2 * np.pi * f * t) * np.exp(-t * 40) * rng.uniform(.2, .5)
    return out
SFX = {'whoosh': sfx_whoosh, 'boom': sfx_boom, 'hit': sfx_hit, 'pop': sfx_pop, 'ding': sfx_ding, 'kaching': sfx_kaching,
       'tick': sfx_tick, 'beep': sfx_beep, 'heart': sfx_heart, 'shot': sfx_shot, 'ring': sfx_ring, 'riser': sfx_riser,
       'siren': sfx_siren, 'coins': sfx_coins}

# ---------------------------------------------------------------- build
def main(spec_path, out):
    global SPEC_DIR
    S = json.load(open(spec_path)); SPEC_DIR = os.path.dirname(os.path.abspath(spec_path))
    from kokoro_onnx import Kokoro
    TTS = os.environ.get('TTS_DIR', '/home/claude/tts')
    k = Kokoro(f'{TTS}/kokoro-v1.0.int8.onnx', f'{TTS}/voices-v1.0.bin')
    beats = S['beats']
    GAP = S.get('gap', .1)
    cur = 0.0
    voice_parts = []
    for i, b in enumerate(beats):
        a, vsr = k.create(b['say'], voice='am_adam', speed=1.12, lang='en-us'); a = a.astype(np.float32)
        # trim leading silence so the first word lands right on the cut
        e = np.abs(a); nz = np.where(e > e.max() * .02)[0]
        a = a[max(0, nz[0] - int(.02 * vsr)):nz[-1] + int(.05 * vsr)]
        words = b['say'].split()
        wt = word_times(a, vsr, words)
        lead = 0.0 if i == 0 else .06
        b['t0'] = cur; b['words'] = [(w, cur + lead + s, cur + lead + e_) for w, (s, e_) in zip(words, wt)]
        dur = lead + len(a) / vsr + GAP + b.get('hold', 0)
        b['dur'] = dur; voice_parts.append((cur + lead, a, vsr)); cur += dur
    total = cur + S.get('tail', .25)
    print('total', round(total, 2), [round(b['dur'], 2) for b in beats])
    json.dump(S, open(out + '.timeline.json', 'w'), indent=1, default=str)
    # ---- events (sfx + visual fx) collected while laying out beats
    sfx, fx = [], []
    def add_sfx(t, name, g=1.0): sfx.append((t, name, g))
    add_sfx(0, 'boom', .9); add_sfx(0, 'hit', .7)
    if S.get('alert'): add_sfx(0.05, 'siren', .55)
    fx.append((1 / FPS, 'punch', .10)); fx.append((1 / FPS, 'shake', 26)); fx.append((1 / FPS, 'flash', .55))
    for b in beats[1:]:
        add_sfx(b['t0'] - .22, 'whoosh', .65); add_sfx(b['t0'], 'hit', .45)
        fx.append((b['t0'], 'whip', 1)); fx.append((b['t0'], 'punch', .06))
    render_frames(S, beats, total, out, sfx, fx)
    if os.environ.get('STILLS'): return
    mix_audio(S, voice_parts, total, sfx, out, [b['t0'] for b in beats[1:]])
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', out + '.video.mp4', '-i', out + '.wav', '-c:v', 'libx264', '-preset', 'medium', '-crf', '19',
                    '-maxrate', '8M', '-bufsize', '16M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
                    '-af', 'loudnorm=I=-14:TP=-1.2', '-shortest', '-movflags', '+faststart', out + '.mp4'], check=True)
    print('done', out + '.mp4', round(total, 2))

def find_word_time(b, key, default_frac=.3):
    for w, s, e in b['words']:
        if key and key.lower() in w.lower(): return s
    return b['t0'] + b['dur'] * default_frac

# ---------------------------------------------------------------- frames
def render_frames(S, beats, total, out, sfx, fx):
    L3 = R.l3_mosaic()
    WM = R.watermark(); VIG = R.vignette()
    GR = grain_set()
    STATE = ((3300 + 10300) / 2, (2700 + 13700) / 2)
    s_over = min(W / 7400, H / 11400)
    RAYS_G = rays_set((255, 200, 60)); RAYS_P = rays_set((255, 61, 139))
    RED_GLOW = radial(RED, 150, 760, 1100); GOLD_GLOW = radial((255, 190, 40), 120, 700, 900); PINK_GLOW = radial(PINK, 110, 700, 1000)
    DARK = Image.new('RGBA', (W, H), INK + (255,))
    # per-beat prep
    for b in beats:
        if b['type'] == 'map' and b.get('gx') is not None:
            px, py = R.to_px(b['gx'], b['gy']); b['_p'] = (px, py)
            if b.get('clip'): b['_mini'] = minimap(L3, px, py)
            elif b.get('zoom', .58) >= .5:
                r, x0, y0 = R.l4_region(L3, px, py, W / 2 / .5 + 600, H / 2 / .5 + 600); b['_r'] = (r, x0, y0)
        for c in b.get('chips', []):
            c['t'] = find_word_time(b, c.get('on'), c.get('frac', .3))
            sfx.append((c['t'], 'pop', .55))
        if b['type'] == 'title':
            b['_title'] = title_block(S['title'])
        if b['type'] == 'container':
            b['_bg'] = container_bg()
            n = int(b['dur'])
            for s in range(n + 1): sfx.append((b['t0'] + .25 + s, 'beep', .5))
            for s in np.arange(b['t0'] + .1, b['t0'] + b['dur'], .85): sfx.append((s, 'heart', .55))
        if b['type'] == 'fight':
            for sl in b['slams']:
                sl['t'] = find_word_time(b, sl['on'])
                sfx.append((sl['t'], 'shot', .7)); fx.append((sl['t'], 'shake', 30)); fx.append((sl['t'], 'flash', .45)); fx.append((sl['t'], 'punch', .07))
        if b['type'] == 'reward':
            b['_tc0'] = find_word_time(b, b.get('count_on'), .1); b['_tc1'] = b['_tc0'] + b.get('count_dur', 1.1)
            sfx.append((b['_tc0'] - 1.0, 'riser', .5))
            for tt in np.arange(b['_tc0'], b['_tc1'], 2 / FPS): sfx.append((tt, 'tick', .35))
            sfx.append((b['_tc1'], 'kaching', .9)); sfx.append((b['_tc1'], 'coins', .6)); sfx.append((b['_tc1'], 'boom', .55))
            fx.append((b['_tc1'], 'flash', .6)); fx.append((b['_tc1'], 'shake', 22)); fx.append((b['_tc1'], 'punch', .08))
            if b.get('item'):
                b['_ti'] = find_word_time(b, b['item'].get('on'), .7)
                sfx.append((b['_ti'], 'hit', .7)); sfx.append((b['_ti'], 'ding', .35)); fx.append((b['_ti'], 'shake', 18)); fx.append((b['_ti'], 'punch', .06))
        if b.get('ko'):
            b['_tko'] = find_word_time(b, b['ko'])
            sfx.append((b['_tko'], 'boom', .8)); sfx.append((b['_tko'] + .05, 'ring', .7)); fx.append((b['_tko'], 'shake', 34)); fx.append((b['_tko'], 'flash', .8))
        if b['type'] == 'cta':
            sfx.append((b['t0'] + .1, 'pop', .6)); b['_tf'] = find_word_time(b, 'Follow', .7); sfx.append((b['_tf'], 'pop', .7)); sfx.append((b['_tf'], 'ding', .25))
    # captions: groups of up to 3 words, broken at punctuation
    caps = []
    for b in beats:
        if b['type'] == 'title' or b.get('nocap'): continue
        grp = []
        for w, s, e in b['words']:
            grp.append((w, s, e))
            if len(grp) == 3 or re.search(r'[,.!?…]$', w) or (len(grp) == 2 and sum(len(x[0]) for x in grp) > 13):
                caps.append(grp); grp = []
        if grp: caps.append(grp)
    for i, g in enumerate(caps):
        g_end = caps[i + 1][0][1] if i + 1 < len(caps) and caps[i + 1][0][1] - g[-1][2] < .5 else g[-1][2] + .25
        caps[i] = (g, g[0][1], g_end)
    N = int(math.ceil(total * FPS))
    stills = [int(x) for x in os.environ.get('STILLS', '').split(',') if x]
    frames = stills or list(range(N))
    ff = None
    if not stills:
        ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                               '-c:v', 'libx264', '-preset', 'fast', '-crf', '14', '-pix_fmt', 'yuv420p', out + '.video.mp4'], stdin=subprocess.PIPE)
    ctx = dict(L3=L3, VIG=VIG, STATE=STATE, s_over=s_over, RAYS_G=RAYS_G, RAYS_P=RAYS_P, RED_GLOW=RED_GLOW, GOLD_GLOW=GOLD_GLOW, PINK_GLOW=PINK_GLOW, DARK=DARK, S=S)
    nb = len(beats)
    for fi in frames:
        t = fi / FPS
        bi = 0
        while bi + 1 < nb and t >= beats[bi + 1]['t0']: bi += 1
        b = beats[bi]; u = (t - b['t0']) / b['dur']
        fr = DRAW[b['type']](b, t, u, ctx)
        # captions
        for g, gs, ge in caps:
            if gs - .02 <= t < ge:
                draw_caption(fr, g, gs, t, b.get('cap_y', 1260)); break
        # global fx: punch zoom + shake + whip + flash
        zoom, sx, sy, flash, whip = 1.0, 0, 0, 0.0, 0.0
        for (te, kind, amt) in fx:
            dt = t - te
            if dt < 0 or dt > .5: continue
            if kind == 'punch': zoom += amt * math.exp(-dt * 16) * (1 if dt > 0 else 0)
            if kind == 'shake':
                d = amt * math.exp(-dt * 14); sx += d * math.sin(fi * 2.7 + te * 9); sy += d * math.cos(fi * 3.3 + te * 5)
            if kind == 'flash': flash = max(flash, amt * math.exp(-dt * 22))
            if kind == 'whip' and dt < .2: whip = max(whip, 1 - dt / .2)
        if fi == 0: zoom, sx, sy, flash, whip = 1.0, 0, 0, 0, 0   # frame 0 stays a clean cover
        if zoom > 1.001 or abs(sx) > .5 or abs(sy) > .5:
            zoom = max(zoom, 1 + 2.2 * max(abs(sx) / W, abs(sy) / H) + .002)
            cw, ch = W / zoom, H / zoom
            x0 = min(max(0, (W - cw) / 2 - sx), W - cw); y0 = min(max(0, (H - ch) / 2 - sy), H - ch)
            fr = fr.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        if whip > 0:
            dx = 140 * whip; z = 1 + 2 * dx / W + .004; cw, ch = W / z, H / z
            vs = [fr.resize((W, H), Image.BILINEAR, box=((W - cw) / 2 + o / z, (H - ch) / 2, (W - cw) / 2 + o / z + cw, (H - ch) / 2 + ch)) for o in (-dx, 0, dx)]
            fr = Image.blend(Image.blend(vs[0], vs[2], .5), vs[1], .4)
        if flash > .01:
            fr = Image.blend(fr.convert('RGBA'), Image.new('RGBA', (W, H), (255, 255, 255, 255)), min(.9, flash))
        fr = fr.convert('RGBA')
        # grain for a filmic finish
        g = GR[fi % len(GR)]
        fr = Image.composite(fr, ImageChops.add(fr, Image.merge('RGBA', (g, g, g, Image.new('L', (W, H), 255))), 1.0, -128), Image.new('L', (W, H), 235)) if False else fr
        # progress bar (retention cue), watermark
        d = ImageDraw.Draw(fr)
        d.rectangle((0, 0, W, 12), fill=(0, 0, 0, 160))
        pw = int(W * clamp(t / total))
        if pw > 0:
            bar = R.grad_text(' ', ANTON(10)) if False else None
            d.rectangle((0, 0, pw, 12), fill=PINK + (255,)); d.rectangle((max(0, pw - 18), 0, pw, 12), fill=(255, 230, 240, 255))
        fr.alpha_composite(WM, (W - WM.width - 6, 150))
        rgb = fr.convert('RGB')
        if stills: rgb.save(f'{out}.still{fi}.jpg', quality=90); continue
        ff.stdin.write(rgb.tobytes())
        if fi % 90 == 0: print(f'frame {fi}/{N}', flush=True)
    if ff: ff.stdin.close(); ff.wait()
    for r in _readers.values(): r.p.kill()
    _readers.clear()

def draw_caption(fr, g, gs, t, y):
    f = ARCH(88)
    imgs = []
    for w, s, e in g:
        active = s - .03 <= t < e + .02 or (t >= e and w == g[-1][0] and t < e + .3)
        word = w.upper()
        imgs.append(text_img(word, f, fill=YEL if active else WHITE, stroke=11, shadow=7))
    gapx = -14
    tw = sum(i.width for i in imgs) + gapx * (len(imgs) - 1)
    sc = min(1.0, (W - 60) / tw)
    p = (t - gs) / .14
    pop = back_out(p, 2.2) if p < 1 else 1.0
    s = sc * (.55 + .45 * pop)
    x = W / 2 - tw * s / 2
    for im in imgs:
        put(fr, im, x + im.width * s / 2, y, s)
        x += (im.width + gapx) * s


# ---------------------------------------------------------------- gameplay clips (user footage) + minimap inset
SPEC_DIR = '.'
_readers = {}
def clip_path(c): return c['src'] if os.path.isabs(c['src']) else os.path.join(SPEC_DIR, c['src'])
class ClipReader:
    """streams a gameplay clip as 1080x1920 RGB frames (center-cropped to vertical, optional zoom/x focus/speed)."""
    def __init__(self, c, dur):
        sp, z, x = c.get('speed', 1.0), c.get('zoom', 1.0), c.get('x', .5)
        vf = (f"setpts=PTS/{sp},fps={FPS},scale=-2:{int(H * z)}:flags=lanczos,"
              f"crop='min(iw,{W})':{H}:'(iw-min(iw,{W}))*{x}':'(ih-{H})/2',pad={W}:{H}:(ow-iw)/2:(oh-ih)/2")
        self.p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-ss', str(c.get('start', 0)), '-i', clip_path(c), '-t', str(dur * sp + 1), '-an',
                                   '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.idx, self.last = -1, Image.new('RGB', (W, H), (0, 0, 0))
    def frame(self, k):
        while self.idx < k:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3: break   # clip ended: hold the last frame
            self.last = Image.frombytes('RGB', (W, H), buf); self.idx += 1
        return self.last

def clip_bg(key, c, lt, dur, dim=0):
    if key not in _readers: _readers[key] = ClipReader(c, dur)
    fr = _readers[key].frame(int(lt * FPS)).convert('RGBA')
    if dim: fr.alpha_composite(Image.new('RGBA', (W, H), INK + (dim,)))
    return fr

def minimap(L3, px, py, size=290):
    r, x0, y0 = R.l4_region(L3, px, py, 700, 700)
    m = r.crop((int(px - x0 - 520), int(py - y0 - 520), int(px - x0 + 520), int(py - y0 + 520))).resize((size, size), Image.LANCZOS).convert('RGBA')
    mask = Image.new('L', (size, size), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), 46, fill=255)
    out = Image.new('RGBA', (size + 40, size + 40), (0, 0, 0, 0))
    sh = Image.new('L', out.size, 0); ImageDraw.Draw(sh).rounded_rectangle((26, 30, size + 26, size + 30), 46, fill=150)
    out.paste(Image.new('RGBA', out.size, (0, 0, 0, 255)), (0, 0), sh.filter(ImageFilter.GaussianBlur(10)))
    out.paste(m, (20, 20), mask)
    ImageDraw.Draw(out).rounded_rectangle((20, 20, size + 19, size + 19), 46, outline=WHITE + (255,), width=8)
    return out

# ---------------------------------------------------------------- beat renderers
def title_block(T):
    lines = []
    for i, ln in enumerate(T['lines']):
        hi = i in T.get('hi', [])
        f = ANTON(250 if hi else 150)
        im = text_img(ln, f, stroke=14, shadow=12, grad=(YEL, ORANGE, PINK) if hi else None)
        if im.width > W - 40: im = scaled(im, (W - 40) / im.width)
        lines.append(im)
    return lines

def map_bg(ctx, cx, cy, s):
    if s < .5: fr = R.view(ctx['L3'], -4096, -4096, 2, cx, cy, s)
    else: fr = None
    return fr

def draw_title(b, t, u, ctx):
    T = ctx['S']['title']; bg = T.get('bg')
    lt = t - b['t0']
    if T.get('clip'):   # reward-first hook: best gameplay moment behind the title (frame 0 still shows the full title)
        fr = clip_bg('title', T['clip'], lt, b['dur'])
    elif bg:
        px, py = R.to_px(bg['gx'], bg['gy']); s = bg.get('s', .2) * (1 + .05 * lt)
        fr = R.view(ctx['L3'], -4096, -4096, 2, px, py, s).convert('RGBA')
    else:
        fr = R.view(ctx['L3'], -4096, -4096, 2, ctx['STATE'][0], ctx['STATE'][1] + 600, ctx['s_over'] * (1.12 + .05 * lt)).convert('RGBA')
    fr.alpha_composite(ctx['VIG'])
    fr.alpha_composite(Image.new('RGBA', (W, H), INK + (T.get('dim', 120),)))
    if T.get('alert'):
        pulse = .5 + .5 * math.sin(lt * 2 * math.pi * 1.6)
        g = ctx['RED_GLOW'].copy(); g.putalpha(g.getchannel('A').point(lambda v: int(v * (.45 + .55 * pulse)))); fr.alpha_composite(g)
        # red alert frame
        d = ImageDraw.Draw(fr); a = int(120 + 120 * pulse)
        for k in range(4): d.rectangle((k * 6, k * 6, W - 1 - k * 6, H - 1 - k * 6), outline=RED + (max(0, a - k * 40),), width=6)
    lines = b['_title']
    y = T.get('y', 520)
    breathe = 1 + .015 * math.sin(lt * 5)
    for i, im in enumerate(lines):
        wob = 1.0
        if i in T.get('hi', []): wob = 1 + .03 * math.sin(lt * 9)
        put(fr, im, W / 2, y + im.height / 2, breathe * wob)
        y += im.height - 26
    if T.get('kicker'):
        p = pill(T['kicker'], PINK, INK, 50, T.get('kicker_emoji'))
        put(fr, p, W / 2, y + 70, breathe)
        y += 160
    if T.get('side_emoji'):
        e = emoji(T['side_emoji'], 170)
        put(fr, e, 150, 400 + 14 * math.sin(lt * 7), 1, 1); put(fr, e, W - 150, 400 + 14 * math.sin(lt * 7 + 1.5), 1, 1)
    return fr

def draw_tease(b, t, u, ctx):
    lt = t - b['t0']
    fr = clip_bg(id(b), b['clip'], lt, b['dur'], b.get('dim', 165)) if b.get('clip') else ctx['DARK'].copy()
    if not b.get('light'):
        rays = ctx['RAYS_G'][int(lt * 20) % 8]
        fr.alpha_composite(rays, ((W - rays.width) // 2, (H - rays.height) // 2 - 260))
        fr.alpha_composite(ctx['GOLD_GLOW'])
    # mystery reward: blurred money + big question mark
    e = emoji(b.get('emoji', '💰'), 420)
    eb = e.filter(ImageFilter.GaussianBlur(16))
    put(fr, eb, W / 2, 600 + 18 * math.sin(lt * 4), back_out(lt / .3))
    q = text_img('?', ANTON(420), stroke=16, shadow=14, grad=(YEL, ORANGE, PINK))
    put(fr, q, W / 2, 560, back_out((lt - .1) / .3) * (1 + .04 * math.sin(lt * 8)))
    lock = emoji('🔒', 140)
    put(fr, lock, W / 2 + 230, 790, back_out((lt - .25) / .3))
    for i, ln in enumerate(b.get('text', [])):
        im = text_img(ln, ANTON(130), stroke=12, shadow=10, grad=(WHITE, (255, 240, 200), YEL) if i else None)
        put(fr, im, W / 2, 940 + i * 135, back_out((lt - .15 - .12 * i) / .3))
    return fr

def draw_map(b, t, u, ctx):
    lt = t - b['t0']
    zf = b.get('zoom', .58)
    onclip = bool(b.get('clip'))
    if onclip:
        fr = clip_bg(id(b), b['clip'], lt, b['dur'])
    elif '_p' in b:
        px, py = b['_p']
        z = ease_out(lt / .55)
        s = math.exp(math.log(.1) + (math.log(zf) - math.log(.1)) * z) * (1 + .03 * lt)
        cy_view = py + 330 / s
        if s < .5 or '_r' not in b: fr = R.view(ctx['L3'], -4096, -4096, 2, px, cy_view, s)
        else:
            r, x0, y0 = b['_r']; fr = R.view(r, x0, y0, 1, px, cy_view, s)
        fr = fr.convert('RGBA')
    elif 'pan' in b:   # area shot without a pin (camera pan)
        a, c = b['pan'][0], b['pan'][1]
        z = ease_io(lt / max(.8, b['dur'] * .8))
        ax, ay = R.to_px(*a[:2]); cx_, cy_ = R.to_px(*c[:2])
        s = a[2] + (c[2] - a[2]) * z
        fr = R.view(ctx['L3'], -4096, -4096, 2, ax + (cx_ - ax) * z, ay + (cy_ - ay) * z, s).convert('RGBA')
    else:
        fr = ctx['DARK'].copy()
    fr.alpha_composite(ctx['VIG'])
    if onclip and '_mini' in b:   # where-am-I minimap in the corner
        mm = b['_mini']; mx, my = 40 + mm.width / 2 - 20, 190 + mm.height / 2 - 20
        put(fr, mm, mx, my, back_out((lt - .1) / .3))
        if lt > .3: mini_pin(fr, mx, my, t)
    if not onclip and b.get('pin', True) and '_p' in b:
        pa = ease_out((lt - .35) / .2)
        if pa > 0:
            R.pin(fr, W / 2, H / 2 - 330, t)
    if b.get('arrow'):
        put(fr, up_arrow(), W / 2, 560 - 30 * abs(math.sin(lt * 5)), back_out((lt - .2) / .3))
    # place label slam
    if b.get('label'):
        lab = text_img(b['label'], ANTON(110), stroke=12, shadow=10, grad=(WHITE, (255, 236, 200), YEL))
        if lab.width > W - 80: lab = scaled(lab, (W - 80) / lab.width)
        p = (lt - .3) / .25
        if p > 0: put(fr, lab, W / 2, 590 if onclip else 330, back_out(p) * (1 + .01 * math.sin(lt * 6)))
    if b.get('badge'):
        bl, bc = R.BADGE[b['badge']]
        bp_ = pill(bl, bc, INK, 30, pad=(20, 8))
        if lt > .45: put(fr, bp_, W / 2, 700 if onclip else 440, back_out((lt - .45) / .25))
    # info chips stack (left-aligned card feel, centered)
    y = 870
    for c in b.get('chips', []):
        p = (t - c['t']) / .22
        im = pill(c['text'], c.get('bg', WHITE) if isinstance(c.get('bg'), tuple) else tuple(c['bg']) if c.get('bg') else WHITE, INK, 46, c.get('emoji'))
        if p > 0:
            put(fr, im, W / 2, y + im.height / 2, back_out(p, 2.4))
        y += im.height + 8
    if b.get('stamp'):
        st = b['stamp']; ts = find_word_time(b, st.get('on'), .7); p = (t - ts) / .18
        if p > 0:
            im = st.get('_im')
            if im is None:
                im = pill(st['text'], RED, WHITE, 70, st.get('emoji'), outline=WHITE); im = im.rotate(-8, expand=True, resample=Image.BICUBIC); st['_im'] = im
            put(fr, im, W / 2, 1090, 1 + 1.4 * (1 - ease_out(p)) if p < 1 else 1.0, min(1, p * 3))
    if b.get('ko') and t >= b['_tko']:
        k = clamp((t - b['_tko']) / .35)
        dark = Image.new('RGBA', (W, H), (0, 0, 0, int(255 * k)))
        fr = fr.filter(ImageFilter.GaussianBlur(int(12 * k))) if k > .05 else fr
        fr.alpha_composite(dark)
        if k > .1:
            zz = text_img('KNOCKED OUT', ANTON(140), fill=WHITE, stroke=12, shadow=10)
            put(fr, zz, W / 2, 760, back_out((t - b['_tko'] - .05) / .2))
            e = emoji('💫', 170); put(fr, e, W / 2, 560, 1 + .05 * math.sin(t * 20))
    return fr

def mini_pin(fr, x, y, t):
    d = ImageDraw.Draw(fr, 'RGBA'); ph = (t * 1.2) % 1; r = 12 + ph * 40
    d.ellipse((x - r, y - r, x + r, y + r), outline=PINK + (int(230 * (1 - ph)),), width=5)
    d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=INK + (255,)); d.ellipse((x - 10, y - 10, x + 10, y + 10), fill=PINK + (255,))

def up_arrow():
    if 'arrow' in _cache: return _cache['arrow']
    im = Image.new('RGBA', (300, 340), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    pts = [(150, 20), (280, 170), (200, 170), (200, 320), (100, 320), (100, 170), (20, 170)]
    d.polygon([(x + 10, y + 12) for x, y in pts], fill=(0, 0, 0, 160))
    d.polygon(pts, fill=YEL + (255,), outline=BLK + (255,), width=12)
    _cache['arrow'] = glow(im, YEL, 16, 1.2)
    return _cache['arrow']

def container_bg():
    im = Image.new('RGBA', (W, H), (20, 22, 28, 255)); d = ImageDraw.Draw(im)
    for x in range(0, W, 90):   # corrugated container wall
        d.rectangle((x, 0, x + 44, H), fill=(32, 36, 44, 255)); d.rectangle((x + 44, 0, x + 52, H), fill=(52, 58, 70, 255))
    d.rectangle((0, 1500, W, H), fill=(12, 12, 16, 255))
    v = Image.new('RGBA', (W, H), (0, 0, 0, 0)); vd = ImageDraw.Draw(v)
    for i in range(400): vd.rectangle((i, i, W - i, H - i), outline=(0, 0, 0, int(200 * (1 - i / 400) ** 2)))
    im.alpha_composite(v)
    return im

def draw_container(b, t, u, ctx):
    lt = t - b['t0']
    fr = clip_bg(id(b), b['clip'], lt, b['dur'], 120) if b.get('clip') else b['_bg'].copy()
    pulse = (math.sin(lt * 2 * math.pi * 1.0) + 1) / 2
    g = ctx['RED_GLOW'].copy(); g.putalpha(g.getchannel('A').point(lambda v: int(v * (.3 + .7 * pulse)))); fr.alpha_composite(g)
    # countdown timer
    secs = max(0, int(b.get('count_from', 10) - lt))
    tm = text_img(f'0:{secs:02d}', ANTON(300), fill=(255, 60, 70), stroke=14, shadow=12)
    tm = glow(tm, RED, 26, 1.8) if True else tm
    put(fr, tm, W / 2, 560, back_out(lt / .25) * (1 + .06 * pulse))
    bomb = emoji('💣', 210); put(fr, bomb, W / 2 - 330, 330 + 10 * math.sin(lt * 12), back_out((lt - .1) / .3))
    chain = emoji('⛓️', 190); put(fr, chain, W / 2 + 330, 330 + 10 * math.sin(lt * 12 + 1), back_out((lt - .2) / .3))
    y = 870
    for c in b.get('chips', []):
        p = (t - c['t']) / .22
        im = pill(c['text'], tuple(c.get('bg', WHITE)), INK, 52, c.get('emoji'))
        if p > 0: put(fr, im, W / 2, y + im.height / 2, back_out(p, 2.4))
        y += im.height + 10
    return fr

def draw_fight(b, t, u, ctx):
    lt = t - b['t0']
    fr = clip_bg(id(b), b['clip'], lt, b['dur'], b.get('dim', 110)) if b.get('clip') else Image.new('RGBA', (W, H), (26, 4, 10, 255))
    if not b.get('light'):
        rays = ctx['RAYS_P'][int(lt * 30) % 8]; fr.alpha_composite(rays, ((W - rays.width) // 2, (H - rays.height) // 2 - 200))
        fr.alpha_composite(ctx['RED_GLOW'])
    cur = None
    for sl in b['slams']:
        if t >= sl['t']: cur = sl
    # crosshair
    d = ImageDraw.Draw(fr)
    cx, cy, r = W / 2 + 40 * math.sin(lt * 3), 640 + 30 * math.cos(lt * 2.3), 230
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 230), width=10)
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=RED + (255,))
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        d.line((cx + dx * (r - 70), cy + dy * (r - 70), cx + dx * (r + 70), cy + dy * (r + 70)), fill=(255, 255, 255, 230), width=12)
    if cur:
        p = (t - cur['t']) / .16
        im = cur.get('_im') or text_img(cur['text'], ANTON(170), stroke=14, shadow=12, grad=(WHITE, (255, 236, 200), YEL))
        cur['_im'] = im
        if im.width > W - 60: im = scaled(im, (W - 60) / im.width)
        put(fr, im, W / 2, 1000, 1 + 1.2 * (1 - ease_out(p)) if p < 1 else 1.0, min(1, p * 4))
        if cur.get('emoji'):
            e = emoji(cur['emoji'], 200); put(fr, e, cx, cy, back_out(p))
    return fr

def draw_reward(b, t, u, ctx):
    lt = t - b['t0']
    fr = clip_bg(id(b), b['clip'], lt, b['dur'], b.get('dim', 165)) if b.get('clip') else ctx['DARK'].copy()
    if not b.get('light'):
        rays = ctx['RAYS_G'][int(lt * 24) % 8]
        fr.alpha_composite(rays, ((W - rays.width) // 2, (H - rays.height) // 2 - 300))
        fr.alpha_composite(ctx['GOLD_GLOW'])
    # header
    hd = text_img(b.get('head', 'THE REWARD'), ANTON(120), stroke=12, shadow=10)
    put(fr, hd, W / 2, 300, back_out(lt / .25))
    # money counter
    c0, c1 = b['_tc0'], b['_tc1']; amt = b['amount']
    v = 0 if t < c0 else amt if t >= c1 else int(amt * ease_out((t - c0) / (c1 - c0)))
    pulse = 1 + (.12 * math.exp(-(t - c1) * 6) if t >= c1 else .02 * math.sin(t * 40))
    m = text_img('$???' if t < c0 else f'${v:,}', ANTON(260), stroke=16, shadow=14, grad=((180, 255, 160), GREEN, (20, 160, 80)))
    if t >= c1: m = glow(m, (255, 210, 60), 30, 1.6)
    put(fr, m, W / 2, 640, (back_out(lt / .3)) * pulse)
    if b.get('money_note') and t >= c1:
        n = text_img(b['money_note'], ARCH(46), stroke=8, shadow=5)
        put(fr, n, W / 2, 820, back_out((t - c1) / .25))
    # confetti burst at c1
    if t >= c1:
        draw_confetti(fr, t - c1)
    it = b.get('item')
    if it and t >= b['_ti']:
        p = (t - b['_ti']) / .2
        im = it.get('_im')
        if im is None:
            im = pill(it['text'], YEL, INK, 62, it.get('emoji'), outline=WHITE); it['_im'] = im
        if im.width > W - 60: im = scaled(im, (W - 60) / im.width)
        put(fr, im, W / 2, 980, 1 + 1.0 * (1 - ease_out(p)) if p < 1 else 1 + .02 * math.sin(t * 6), min(1, p * 3))
        if it.get('sub'):
            sub = text_img(it['sub'], ARCH(44), stroke=8, shadow=5)
            put(fr, sub, W / 2, 1090, back_out((t - b['_ti'] - .15) / .25))
    return fr

_conf = None
def draw_confetti(fr, dt):
    global _conf
    if _conf is None:
        r = np.random.default_rng(5); n = 140
        _conf = dict(x=r.uniform(-120, 120, n) + W / 2, y=r.uniform(-40, 40, n) + 640, vx=r.uniform(-1100, 1100, n), vy=r.uniform(-1900, -500, n),
                     rot=r.uniform(0, 6.28, n), vr=r.uniform(-12, 12, n), c=r.integers(0, 6, n), s=r.uniform(14, 26, n))
    C = _conf; cols = [YEL, PINK, TEAL, ORANGE, GREEN, WHITE]
    d = ImageDraw.Draw(fr)
    for i in range(len(C['x'])):
        x = C['x'][i] + C['vx'][i] * dt * math.exp(-dt * .8)
        y = C['y'][i] + C['vy'][i] * dt + 1500 * dt * dt
        if y > H + 40 or x < -40 or x > W + 40: continue
        a = C['rot'][i] + C['vr'][i] * dt; s = C['s'][i]
        pts = [(x + s * math.cos(a + k * math.pi / 2) * (1 if k % 2 == 0 else .45), y + s * math.sin(a + k * math.pi / 2) * (1 if k % 2 == 0 else .45)) for k in range(4)]
        d.polygon(pts, fill=cols[C['c'][i]] + (255,))

def draw_cta(b, t, u, ctx):
    lt = t - b['t0']
    if b.get('clip'): fr = clip_bg(id(b), b['clip'], lt, b['dur'], b.get('dim', 150))
    else:
        fr = R.view(ctx['L3'], -4096, -4096, 2, ctx['STATE'][0], ctx['STATE'][1] + 600, ctx['s_over'] * (1.15 - .04 * lt)).convert('RGBA')
        fr.alpha_composite(ctx['VIG']); fr.alpha_composite(Image.new('RGBA', (W, H), INK + (150,)))
    fr.alpha_composite(ctx['PINK_GLOW'])
    # share card: paper plane icon (Instagram's share symbol) + text
    d_icon = paper_plane(230)
    put(fr, glow(d_icon, PINK, 20, 1.5), W / 2, 420 + 12 * math.sin(lt * 6), back_out(lt / .3))
    s1 = text_img(b.get('share', 'SEND THIS'), ANTON(150), stroke=14, shadow=12, grad=(WHITE, (255, 236, 200), YEL))
    put(fr, s1, W / 2, 680, back_out((lt - .1) / .3))
    s2 = text_img(b.get('share2', 'TO A FRIEND'), ANTON(120), stroke=12, shadow=10)
    put(fr, s2, W / 2, 820, back_out((lt - .2) / .3))
    if t >= b['_tf']:
        p = (t - b['_tf']) / .2
        fb = pill('FOLLOW @iiimrkz', PINK, WHITE, 64, '➕', outline=WHITE)
        put(fr, fb, W / 2, 1040, back_out(p) * (1 + .04 * math.sin(t * 9)))
        sub = text_img(b.get('follow_why', 'NEW GTA 6 SECRETS EVERY DAY'), ARCH(44), stroke=8, shadow=5)
        put(fr, sub, W / 2, 1150, back_out((t - b['_tf'] - .1) / .25))
    # tiny, faint map credit (user asked for it small and nearly transparent)
    cf = ARCH(20); ct = 'Map: GTADB.org community map (CC BY 4.0)'
    d = ImageDraw.Draw(fr); d.text(((W - d.textlength(ct, font=cf)) / 2, 1440), ct, font=cf, fill=(255, 255, 255, 60))
    return fr

def paper_plane(size):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0)); d = ImageDraw.Draw(im); s = size
    outer = [(s * .08, s * .30), (s * .92, s * .08), (s * .62, s * .92), (s * .45, s * .55)]
    d.polygon(outer, outline=WHITE + (255,), width=int(s * .07))
    d.line([(s * .45, s * .55), (s * .92, s * .08)], fill=WHITE + (255,), width=int(s * .07))
    d.line([(s * .08, s * .30), (s * .45, s * .55)], fill=WHITE + (255,), width=int(s * .07))
    return im

DRAW = {'title': draw_title, 'tease': draw_tease, 'map': draw_map, 'container': draw_container, 'fight': draw_fight, 'reward': draw_reward, 'cta': draw_cta}

# ---------------------------------------------------------------- audio
def mix_audio(S, voice_parts, total, sfx, out, cuts):
    from scipy.signal import resample_poly
    n = int(total * SR) + SR
    voice = np.zeros(n, np.float32)
    for st, a, vsr in voice_parts:
        a44 = resample_poly(a, 147, 80).astype(np.float32) if vsr == 24000 else a
        i = int(st * SR); voice[i:i + len(a44)] += a44[:max(0, n - i)]
    voice = voice / max(1e-6, np.abs(voice).max()) * .95
    fxbus = np.zeros(n, np.float32)
    for t, name, g in sfx:
        x = SFX[name]().astype(np.float32)
        i = int(t * SR)
        if i < 0: x = x[-i:]; i = 0
        m = min(len(x), n - i)
        if m > 0: fxbus[i:i + m] += g * x[:m]
    fxbus = np.tanh(fxbus * .9) * .55
    game = np.zeros(n, np.float32)   # gameplay sound from user clips (speed 1 only), kept low under the narrator
    clips = [(b['t0'], b['dur'], b['clip']) for b in S['beats'] if b.get('clip')]
    if S['title'].get('clip'): clips.append((0, S['beats'][0]['dur'], S['title']['clip']))
    for t0, dur, c in clips:
        if c.get('audio', .35) <= 0 or c.get('speed', 1) != 1: continue
        tmp = out + '.clip.wav'
        r = subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', str(c.get('start', 0)), '-i', clip_path(c), '-t', str(dur), '-vn', '-ac', '1', '-ar', str(SR), tmp])
        if r.returncode or not os.path.exists(tmp): continue
        try: g, _ = sf.read(tmp)
        except Exception: continue
        if len(g) == 0: continue
        g = g / max(1e-6, np.abs(g).max()) * c.get('audio', .35)
        i = int(t0 * SR); m = min(len(g), n - i); game[i:i + m] += g[:m].astype(np.float32)
    subprocess.run([sys.executable, f'{HERE}/music_finale.py', str(total + 1), out + '.music.wav'] + [str(c) for c in cuts], check=True)
    mus, _ = sf.read(out + '.music.wav'); mus = mus[:n]
    if len(mus) < n: mus = np.pad(mus, ((0, n - len(mus)), (0, 0)))
    env = np.convolve(np.abs(voice), np.ones(4410) / 4410, 'same'); env = np.clip(env / (env.max() + 1e-9) * 6, 0, 1)
    duck = 1 - .55 * env
    final = mus * (.30 * duck)[:, None] + voice[:, None] + fxbus[:, None] * (1 - .35 * env)[:, None] + (game * duck)[:, None]
    final = final[:int(total * SR)]
    final /= max(1e-6, np.abs(final).max()); final *= .95
    sf.write(out + '.wav', final, SR)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
