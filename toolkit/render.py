#!/usr/bin/env python3
"""Vertical Reel renderer for the GTA VI Countdown app.
Usage: python3 render.py spec.json out.mp4
Spec: {"title": [...lines], "kicker": str, "scenes": [{"gx","gy","num","head","body","badge","src","dur"}], "outro": [...], "dur_intro": s, "dur_outro": s}
Map: GTADB community map (CC BY 4.0) tiles from the app.
"""
import json, math, subprocess, sys, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

TILES = os.environ.get('TILES', '/tmp/claude-0/-home-claude/6e0dc2a9-55a4-5864-acfa-8a5e03bcab90/scratchpad/artifact-files/d3929f19-4adf-4a8c-ba9d-d2f9c402e254/tiles')
W, H, FPS = 1080, 1920, 30
OCEAN = (44, 103, 164)
PINK, ORANGE, TEAL, PURPLE, INK = (255, 61, 139), (255, 179, 71), (61, 224, 208), (180, 107, 255), (18, 6, 31)
F = '/usr/share/fonts/truetype/google-fonts/ofl/'
def font(name, size): return ImageFont.truetype(F + name, size)
ANTON = lambda s: font('anton/Anton-Regular.ttf', s)
BLACK = lambda s: font('firasans/FiraSans-Black.ttf', s)
XB = lambda s: font('firasans/FiraSans-ExtraBold.ttf', s)
SB = lambda s: font('firasans/FiraSans-SemiBold.ttf', s)

def to_px(gx, gy): return ((gx + 16384) / 2, (16384 - gy) / 2)   # level-4 px

def load(z, Y, X):
    p = f'{TILES}/{z}/{Y}_{X}.jpg'
    return Image.open(p).convert('RGB') if os.path.exists(p) else None

# ---------- map mosaics ----------
def l3_mosaic():
    M = 2048   # ocean margin so wide shots never run off the image
    im = Image.new('RGB', (13 * 512 + 2 * M, 13 * 512 + 2 * M), OCEAN)
    for Y in range(13):
        for X in range(13):
            t = load(3, Y, X)
            if t: im.paste(t, (X * 512 + M, Y * 512 + M))
    return im   # 1 px = 2 level-4 px, origin at (-4096,-4096) level-4 px

def l4_region(L3, cx, cy, half_w, half_h):
    """level-4 mosaic around (cx,cy) in level-4 px; L3 upscaled underneath, L4 tiles on top."""
    x0, y0 = int(cx - half_w) // 512 * 512, int(cy - half_h) // 512 * 512
    x1, y1 = (int(cx + half_w) // 512 + 1) * 512, (int(cy + half_h) // 512 + 1) * 512
    base = L3.crop((x0 // 2 + 2048, y0 // 2 + 2048, x1 // 2 + 2048, y1 // 2 + 2048)).resize((x1 - x0, y1 - y0), Image.BICUBIC)
    for Y in range(y0 // 512, y1 // 512):
        for X in range(x0 // 512, x1 // 512):
            t = load(4, Y, X)
            if t: base.paste(t, (X * 512 - x0, Y * 512 - y0))
    return base, x0, y0

def view(src, ox, oy, k, cx, cy, s):
    """src image where 1 src px = k level-4 px, origin (ox,oy) in L4 px. Return WxH frame centred on (cx,cy) at s screen px per L4 px."""
    hw, hh = W / 2 / s, H / 2 / s
    box = ((cx - hw - ox) / k, (cy - hh - oy) / k, (cx + hw - ox) / k, (cy + hh - oy) / k)
    if box[0] < 0 or box[1] < 0 or box[2] > src.width or box[3] > src.height:
        ix0, iy0 = math.floor(box[0]), math.floor(box[1]); ix1, iy1 = math.ceil(box[2]), math.ceil(box[3])
        tmp = Image.new('RGB', (ix1 - ix0, iy1 - iy0), OCEAN)
        cx0, cy0, cx1, cy1 = max(0, ix0), max(0, iy0), min(src.width, ix1), min(src.height, iy1)
        if cx1 > cx0 and cy1 > cy0: tmp.paste(src.crop((cx0, cy0, cx1, cy1)), (cx0 - ix0, cy0 - iy0))
        src, box = tmp, (box[0] - ix0, box[1] - iy0, box[2] - ix0, box[3] - iy0)
    return src.resize((W, H), Image.BILINEAR, box=box, reducing_gap=2.0)

# ---------- overlay helpers ----------
def grad_text(text, f, colors=(ORANGE, PINK, PURPLE), stroke=0):
    d = ImageDraw.Draw(Image.new('L', (1, 1)))
    l, t, r, b = d.textbbox((0, 0), text, font=f, stroke_width=stroke)
    w, h = r - l + 8, b - t + 8
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).text((4 - l, 4 - t), text, font=f, fill=255)
    g = Image.new('RGBA', (w, h))
    gd = ImageDraw.Draw(g)
    for x in range(w):
        u = x / max(1, w - 1)
        if u < .55: a, c, v = colors[0], colors[1], u / .55
        else: a, c, v = colors[1], colors[2], (u - .55) / .45
        gd.line([(x, 0), (x, h)], fill=tuple(int(a[i] + (c[i] - a[i]) * v) for i in range(3)) + (255,))
    g.putalpha(mask)
    return g

def shadowed(layer, blur=14, alpha=200):
    """add a dark soft shadow under an RGBA layer"""
    pad = blur * 2
    out = Image.new('RGBA', (layer.width + pad * 2, layer.height + pad * 2), (0, 0, 0, 0))
    sh = Image.new('RGBA', out.size, INK + (0,))
    a = Image.new('L', out.size, 0); a.paste(layer.getchannel('A'), (pad, pad))
    sh.putalpha(a.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: min(255, v * alpha // 255 * 2)))
    out.alpha_composite(sh); out.alpha_composite(layer, (pad, pad))
    return out, pad

def wrap(text, f, maxw, d):
    words, lines, cur = text.split(), [], ''
    for w_ in words:
        t = (cur + ' ' + w_).strip()
        if d.textlength(t, font=f) <= maxw: cur = t
        else: lines.append(cur); cur = w_
    if cur: lines.append(cur)
    return lines

BADGE = {'off': ('OFFICIAL', TEAL), 'rep': ('REPORTED', ORANGE), 'rum': ('RUMOR', (255, 122, 174)), 'tip': ('STRATEGY', (211, 166, 255))}

def card(scene, total):
    """bottom info card for a scene → RGBA"""
    cw = 900
    img = Image.new('RGBA', (cw, 900), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 34
    # number chip + badge
    chip = f"#{scene['num']} OF {total}"
    fchip = BLACK(34)
    tw = d.textlength(chip, font=fchip)
    d.rounded_rectangle((40, y, 40 + tw + 40, y + 58), 14, fill=PINK)
    d.text((60, y + 8), chip, font=fchip, fill=INK)
    bl, bc = BADGE.get(scene.get('badge', 'rep'))
    fb = BLACK(26)
    bw = d.textlength(bl, font=fb)
    bx = 40 + tw + 60
    d.rounded_rectangle((bx, y + 6, bx + bw + 28, y + 52), 10, fill=bc + (50,), outline=bc + (255,), width=3)
    d.text((bx + 14, y + 13), bl, font=fb, fill=bc)
    if scene.get('tag'):
        ft = SB(28); d.text((bx + bw + 50, y + 13), scene['tag'], font=ft, fill=(230, 210, 230))
    y += 84
    head = grad_text(scene['head'], ANTON(96))
    if head.width > cw - 80: head = head.resize((cw - 80, int(head.height * (cw - 80) / head.width)), Image.LANCZOS)
    img.alpha_composite(head, (36, y)); y += head.height + 14
    fbody = SB(44)
    for ln in wrap(scene['body'], fbody, cw - 90, d):
        d.text((42, y), ln, font=fbody, fill=(255, 244, 248)); y += 58
    if scene.get('src'):
        y += 8; d.text((42, y), 'Source: ' + scene['src'], font=SB(28), fill=(201, 169, 201)); y += 40
    h = y + 34
    bg = Image.new('RGBA', (cw, h), (0, 0, 0, 0))
    ImageDraw.Draw(bg).rounded_rectangle((0, 0, cw - 1, h - 1), 36, fill=(18, 6, 31, 225), outline=(255, 61, 139, 160), width=3)
    bg.alpha_composite(img.crop((0, 0, cw, h)))
    return bg

def watermark():
    f = ANTON(58)
    t = grad_text('iiiMrkz-', f, (TEAL, PINK, ORANGE))
    glow = Image.new('RGBA', (t.width + 60, t.height + 60), (0, 0, 0, 0))
    g2 = Image.new('RGBA', glow.size, PINK + (0,)); a = Image.new('L', glow.size, 0); a.paste(t.getchannel('A'), (30, 30))
    g2.putalpha(a.filter(ImageFilter.GaussianBlur(12)).point(lambda v: v * 3 // 4))
    glow.alpha_composite(g2); glow.alpha_composite(t, (30, 30))
    return glow

def vignette():
    v = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(v)
    for i in range(520):   # top fade
        d.line([(0, i), (W, i)], fill=INK + (int(235 * (1 - i / 520) ** 1.6),))
    for i in range(1050):  # bottom fade
        d.line([(0, H - 1 - i), (W, H - 1 - i)], fill=INK + (int(245 * (1 - i / 1050) ** 1.3),))
    return v

def ease(t): return t * t * (3 - 2 * t)
def ease_out(t): return 1 - (1 - t) ** 3

def pin(frame, x, y, t):
    d = ImageDraw.Draw(frame, 'RGBA')
    for k in range(2):
        ph = (t * 1.1 + k * .5) % 1
        r = 24 + ph * 90
        d.ellipse((x - r, y - r, x + r, y + r), outline=PINK + (int(220 * (1 - ph)),), width=6)
    d.ellipse((x - 26, y - 26, x + 26, y + 26), fill=INK + (255,))
    d.ellipse((x - 20, y - 20, x + 20, y + 20), fill=PINK + (255,))
    d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(255, 255, 255, 255))

def main(spec_path, out):
    S = json.load(open(spec_path))
    L3 = l3_mosaic()
    VIG, WM = vignette(), watermark()

    scenes = S['scenes']; n = len(scenes)
    regions = []
    for sc in scenes:
        px, py = to_px(sc['gx'], sc['gy'])
        r, x0, y0 = l4_region(L3, px, py, W / 2 / .5 + 600, H / 2 / .5 + 600)
        regions.append((px, py, r, x0, y0, card(sc, n)))
    # overview: whole state
    STATE = ((3300 + 10300) / 2, (2700 + 13700) / 2)
    s_over = min(W / 7400, H / 11400)
    # title block
    tl = Image.new('RGBA', (W, 760), (0, 0, 0, 0))
    y = 0
    for i, line in enumerate(S['title']):
        g = grad_text(line, ANTON(150 if i else 120))
        if g.width > W - 80: g = g.resize((W - 80, int(g.height * (W - 80) / g.width)), Image.LANCZOS)
        tl.alpha_composite(g, ((W - g.width) // 2, y)); y += g.height + 6
    if S.get('kicker'):
        f = BLACK(46); d = ImageDraw.Draw(tl); tw = d.textlength(S['kicker'], font=f)
        d.rounded_rectangle(((W - tw) / 2 - 26, y + 20, (W + tw) / 2 + 26, y + 96), 20, fill=PINK)
        d.text(((W - tw) / 2, y + 32), S['kicker'], font=f, fill=INK); y += 110
    title, tpad = shadowed(tl.crop((0, 0, W, y + 10)))
    # outro block
    ol = Image.new('RGBA', (W, 1200), (0, 0, 0, 0)); d = ImageDraw.Draw(ol); y = 0
    for i, line in enumerate(S['outro']):
        if i == 0:
            g = grad_text(line, ANTON(120)); g = g if g.width <= W - 80 else g.resize((W - 80, int(g.height * (W - 80) / g.width)), Image.LANCZOS)
            ol.alpha_composite(g, ((W - g.width) // 2, y)); y += g.height + 30
        else:
            f = SB(50)
            for ln in wrap(line, f, W - 140, d):
                tw = d.textlength(ln, font=f); d.text(((W - tw) / 2, y), ln, font=f, fill=(255, 244, 248)); y += 66
            y += 24
    outro, opad = shadowed(ol.crop((0, 0, W, y + 10)))

    di, do, ds = S.get('dur_intro', 4), S.get('dur_outro', 4.5), [sc.get('dur', 6) for sc in scenes]
    total = di + sum(ds) + do
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', str(FPS), out + '.video.mp4'], stdin=subprocess.PIPE)
    N = int(round(total * FPS))
    stills = [int(x) for x in os.environ.get('STILLS', '').split(',') if x]
    for i in (stills or range(N)):
        t = i / FPS
        if t < di:   # intro: slow push-in on the whole state
            u = t / di
            fr = view(L3, -4096, -4096, 2, STATE[0], STATE[1] + 600, s_over * (1.05 + .12 * u)).convert('RGBA')
            fr.alpha_composite(VIG)
            a = ease_out(min(1, t / .6))
            tt = title.copy(); tt.putalpha(tt.getchannel('A').point(lambda v: int(v * a)))
            fr.alpha_composite(tt, (-tpad, int(260 - tpad + (1 - a) * -60)))
        elif t < di + sum(ds):
            k, acc = 0, di
            while t >= acc + ds[k]: acc += ds[k]; k += 1
            u = (t - acc) / ds[k]
            px, py, r, x0, y0, cd = regions[k]
            # fly: start wide (s=.16) offset from target, push to s=.62
            z = ease(min(1, u / .55))
            s = math.exp(math.log(.16) + (math.log(.62) - math.log(.16)) * z) * (1 + .05 * u)
            cx, cy = px, py + (1 - z) * 900 + 260 / s * 0
            cy_view = py + 330 / s   # keep the pin in the upper-middle of the frame
            if s < .5: fr = view(L3, -4096, -4096, 2, cx, cy_view, s)
            else: fr = view(r, x0, y0, 1, cx, cy_view, s)
            fr = fr.convert('RGBA'); fr.alpha_composite(VIG)
            pin(fr, W / 2, H / 2 - 330, t)
            a = ease_out(min(1, max(0, (u - .12) / .25)))
            if a > 0:
                c = cd.copy(); c.putalpha(c.getchannel('A').point(lambda v: int(v * a)))
                fr.alpha_composite(c, (40, int(H - cd.height - 410 + (1 - a) * 120)))
            # small persistent header
            hdr = S.get('header')
            if hdr:
                g = grad_text(hdr, ANTON(64)); fr.alpha_composite(g, ((W - g.width) // 2, 80))
        else:
            u = (t - di - sum(ds)) / do
            fr = view(L3, -4096, -4096, 2, STATE[0], STATE[1] + 600, s_over * (1.17 - .1 * u)).convert('RGBA')
            fr.alpha_composite(VIG)
            dark = Image.new('RGBA', (W, H), INK + (int(150 * min(1, u / .3)),)); fr.alpha_composite(dark)
            a = ease_out(min(1, u / .3))
            oo = outro.copy(); oo.putalpha(oo.getchannel('A').point(lambda v: int(v * a)))
            fr.alpha_composite(oo, (-opad, (H - outro.height) // 2 - 80))
            # small, faint map credit under the outro text (user asked for it tiny and nearly transparent)
            cf = SB(22); ct = 'Map: GTADB.org community map (CC BY 4.0)'
            cl = Image.new('RGBA', (W, 40), (0, 0, 0, 0)); cd_ = ImageDraw.Draw(cl)
            cd_.text(((W - cd_.textlength(ct, font=cf)) / 2, 6), ct, font=cf, fill=(255, 255, 255, int(70 * a)))
            fr.alpha_composite(cl, (0, (H - outro.height) // 2 - 80 + outro.height - opad + 6))
        fr.alpha_composite(WM, (W - WM.width - 6, 150))
        if stills: fr.convert('RGB').save(f'{out}.still{i}.jpg', quality=88); continue
        ff.stdin.write(fr.convert('RGB').tobytes())
        if i % 150 == 0: print(f'frame {i}/{N}', flush=True)
    ff.stdin.close(); ff.wait()
    return total

if __name__ == '__main__':
    total = main(sys.argv[1], sys.argv[2])
    json.dump({'duration': total}, open(sys.argv[2] + '.json', 'w'))
