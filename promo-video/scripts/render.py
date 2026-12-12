#!/usr/bin/env python3
"""계획서(plan.json) 한 장 → 세로 홍보 영상. 편집 코드는 고정이고, 영상마다 바뀌는 건 계획서뿐이다.

  python3 render.py plan.json --lang ko --out promo_ko.mp4
  python3 render.py plan.json --lang en --out promo_en.mp4
  python3 render.py plan.json --lang ko --stills 0 5 9      # 장면별 확인용 정지 화면만 (빠름)

계획서 글자는 "문구" 또는 {"ko": "...", "en": "..."}. 음악 자막은 music.captions:
  "auto" → music_map.py로 소리를 분석해 제안 자막을 쓴다 / 목록 → 그대로 쓴다 / 없음·false → 끈다
장면 컷은 music.beat_snap(기본 true)이면 가까운 박에 맞춘다.
"""
import argparse, json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ENC = ['-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-r', '30']


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit('ffmpeg 실패:\n' + r.stderr[-1500:])
    return r.stdout


def fc(pattern):
    try: return subprocess.run(['fc-match', pattern, '-f', '%{file}'], capture_output=True, text=True).stdout.strip() or None
    except FileNotFoundError: return None


class Plan:
    def __init__(self, path, lang):
        self.dir = os.path.dirname(os.path.abspath(path))
        self.p = json.load(open(path, encoding='utf-8')); self.lang = lang
        self.W, self.H = self.p.get('size', [1080, 1920])
        fonts = self.p.get('fonts', {})
        pick = lambda k, fb: next((f for f in [self.path(fonts.get(k)), fc(fb)] if f and os.path.exists(f)), None)
        self.f_bold = pick('bold', 'Noto Sans CJK KR:bold'); self.f_title = pick('title', 'Noto Sans CJK KR:black')
        self.f_brand = pick('brand', 'Noto Serif CJK KR:bold') or self.f_title
        self.accent = tuple(int(self.p.get('accent', '#E9BE5C')[i:i + 2], 16) for i in (1, 3, 5))

    def path(self, p):
        if not p: return None
        return p if os.path.isabs(p) else os.path.join(self.dir, p)

    def t(self, v):
        if v is None: return None
        if isinstance(v, dict): return v.get(self.lang) or v.get('ko') or next(iter(v.values()))
        return v


def font(path, size, idx=0):
    try: return ImageFont.truetype(path, size, index=idx)
    except Exception: return ImageFont.truetype(path, size)


def fit(d, text, path, size, maxw, minsize=28):
    """문구가 maxw 안에 들도록 글자 크기를 줄인다 (영문이 길어도 넘치지 않게)."""
    while size > minsize:
        f = font(path, size)
        if d.textlength(text, font=f) <= maxw: return f
        size -= 2
    return font(path, minsize)


def blank(P): return Image.new('RGBA', (P.W, P.H), (0, 0, 0, 0))


def shadow_box(P, box, r, alpha, blur):
    sh = blank(P); ImageDraw.Draw(sh).rounded_rectangle(box, r, fill=(0, 0, 0, alpha)); return sh.filter(ImageFilter.GaussianBlur(blur))


def caption_png(P, text, path, y=1190):
    im = blank(P); d = ImageDraw.Draw(im)
    f = fit(d, text, P.f_bold, 92 if len(text) <= 12 else 76, P.W - 140)
    tw = d.textlength(text, font=f); x = (P.W - tw) / 2; hh = f.size * 1.4
    im = Image.alpha_composite(shadow_box(P, (x - 40, y - 26, x + tw + 40, y + hh), 30, 120, 18), im); d = ImageDraw.Draw(im)
    d.text((x, y), text, font=f, fill='white', stroke_width=max(6, f.size // 10), stroke_fill='black')
    im.save(path)


def note_icon(d, x, y, s, color):
    """♪ 글리프가 없는 글꼴이 많아 음표를 직접 그린다."""
    d.ellipse((x, y + s * 0.62, x + s * 0.42, y + s * 0.95), fill=color)
    d.rectangle((x + s * 0.34, y + s * 0.08, x + s * 0.42, y + s * 0.8), fill=color)
    d.polygon([(x + s * 0.42, y + s * 0.08), (x + s * 0.72, y + s * 0.3), (x + s * 0.72, y + s * 0.44), (x + s * 0.42, y + s * 0.24)], fill=color)


def music_png(P, text, path, y=1462):
    text = text.lstrip('♪').strip()
    im = blank(P); d = ImageDraw.Draw(im)
    f = fit(d, text, P.f_bold, 40, P.W - 260, 26)
    tw = d.textlength(text, font=f); bw = tw + 120; x0 = (P.W - bw) / 2
    d.rounded_rectangle((x0, y, x0 + bw, y + 72), 36, fill=(10, 12, 20, 190), outline=P.accent + (230,), width=3)
    note_icon(d, x0 + 30, y + 16, 40, P.accent + (255,))
    d.text((x0 + 84, y + 36 - f.size * 0.62), text, font=f, fill=(250, 247, 238))
    im.save(path)


def cta_png(P, text, path, y=1585):
    im = blank(P); d = ImageDraw.Draw(im)
    f = fit(d, text, P.f_bold, 50, P.W - 300); tw = d.textlength(text, font=f)
    bw = tw + 150; x0 = (P.W - bw) / 2
    d.rounded_rectangle((x0, y, x0 + bw, y + 104), 52, fill=(255, 255, 255, 245))
    cx, cy = x0 + 62, y + 52
    d.rounded_rectangle((cx - 26, cy - 16, cx + 6, cy + 4), 10, outline=(37, 99, 235), width=6)
    d.rounded_rectangle((cx - 6, cy - 4, cx + 26, cy + 16), 10, outline=(37, 99, 235), width=6)
    d.text((x0 + 108, y + 52 - f.size * 0.62), text, font=f, fill=(15, 18, 28))
    im.save(path)


def title_png(P, lines, tag, path):
    im = blank(P); d = ImageDraw.Draw(im)
    f0 = min((fit(d, l, P.f_title, 82, 680) for l in lines), key=lambda f: f.size)
    w = max(d.textlength(l, font=f0) for l in lines) + 120
    x0, y0 = (P.W - w) / 2, 170; x1, y1 = x0 + w, y0 + 70 + len(lines) * f0.size * 1.36
    im = Image.alpha_composite(im, shadow_box(P, (x0, y0 + 12, x1, y1 + 12), 34, 150, 16)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((x0, y0, x1, y1), 34, fill=(250, 247, 238, 255))
    for i, l in enumerate(lines):
        tw = d.textlength(l, font=f0); d.text(((P.W - tw) / 2, y0 + 34 + i * f0.size * 1.36), l, font=f0, fill=(14, 18, 30))
    if tag:
        ft = fit(d, tag, P.f_bold, 40, 600); tw = d.textlength(tag, font=ft)
        d.rounded_rectangle(((P.W - tw) / 2 - 26, y1 - 22, (P.W + tw) / 2 + 26, y1 + 48), 18, fill=P.accent)
        d.text(((P.W - tw) / 2, y1 + 13 - ft.size * 0.62), tag, font=ft, fill=(20, 16, 8))
    im.save(path)


def big_png(P, num, label, path):
    im = blank(P); px = im.load()
    for yy in range(0, 900):
        a = int(225 * (1 - yy / 900) ** 1.2)
        for xx in range(P.W): px[xx, yy] = (8, 11, 20, a)
    d = ImageDraw.Draw(im)
    f = fit(d, num, P.f_title, 260 if len(num) <= 3 else 210, P.W - 120, 120); tw = d.textlength(num, font=f)
    d.text(((P.W - tw) / 2, 150), num, font=f, fill=P.accent, stroke_width=4, stroke_fill=(60, 44, 10))
    fl = fit(d, label, P.f_bold, 92, P.W - 120); tw = d.textlength(label, font=fl)
    d.text(((P.W - tw) / 2, 500), label, font=fl, fill='white', stroke_width=7, stroke_fill='black')
    im.save(path)


def end_png(P, e, path):
    W, H = P.W, P.H
    im = Image.new('RGBA', (W, H), tuple(int(e.get('bg', '#0C111E')[i:i + 2], 16) for i in (1, 3, 5)) + (255,))
    g = blank(P); ImageDraw.Draw(g).ellipse((140, 420, 940, 1220), fill=P.accent + (60,))
    im = Image.alpha_composite(im, g.filter(ImageFilter.GaussianBlur(120)))
    if e.get('logo'):
        m = Image.open(P.path(e['logo'])).convert('RGBA').resize((260, 260)); im.alpha_composite(m, ((W - 260) // 2, 520))
    d = ImageDraw.Draw(im)
    rows = [(P.t(e.get('brand')), P.f_brand, 104, 830, (250, 247, 238))]
    for i, l in enumerate(P.t(e.get('lines')) or []):
        rows.append((l, P.f_bold, 58 if i == 0 else 42, 1000 + i * 90, (230, 232, 240) if i == 0 else (160, 168, 186)))
    for t, fp, sz, y, c in rows:
        if not t: continue
        f = fit(d, t, fp, sz, W - 120); tw = d.textlength(t, font=f); d.text(((W - tw) / 2, y), t, font=f, fill=c)
    b = P.t(e.get('button'))
    if b:
        f = fit(d, b, P.f_bold, 54, W - 260); tw = d.textlength(b, font=f)
        d.rounded_rectangle(((W - tw) / 2 - 60, 1300, (W + tw) / 2 + 60, 1420), 60, fill=P.accent)
        d.text(((W - tw) / 2, 1360 - f.size * 0.62), b, font=f, fill=(20, 16, 8))
    for t, sz, y, c in [(P.t(e.get('url')), 50, 1480, (250, 247, 238)), (P.t(e.get('note')), 36, 1570, (160, 168, 186))]:
        if t: f = fit(d, t, P.f_bold, sz, W - 120); tw = d.textlength(t, font=f); d.text(((W - tw) / 2, y), t, font=f, fill=c)
    im.convert('RGB').save(path, quality=95)


def music_track(P, total, tmp):
    m = P.p.get('music') or {}
    if not m.get('src'): return None
    out = f'{tmp}/music.wav'
    run(['ffmpeg', '-v', 'error', '-y', '-ss', str(m.get('start', 0)), '-t', str(total), '-i', P.path(m['src']), '-vn',
         '-af', f"afade=t=in:d=0.4,afade=t=out:st={total - 2}:d=2,loudnorm=I={m.get('loudness', -14)}:TP=-1.5", '-ar', '48000', out])
    return out


def music_analysis(P, total, tmp):
    m = P.p.get('music') or {}
    if not m.get('src') or not (m.get('captions') == 'auto' or m.get('beat_snap', True)): return None
    out = f'{tmp}/music_map.json'
    run([sys.executable, f'{HERE}/music_map.py', P.path(m['src']), '--start', str(m.get('start', 0)), '--dur', str(total + 1), '--out', out])
    return json.load(open(out, encoding='utf-8'))


def snap(durs, beats, tol=0.3):
    """장면 경계를 가까운 박으로 옮긴다 (전체 길이는 거의 그대로)."""
    if not beats: return durs
    cuts, t = [], 0
    for d in durs[:-1]:
        t += d; b = min(beats, key=lambda x: abs(x - t)); cuts.append(b if abs(b - t) <= tol else t)
    edges = [0] + cuts + [sum(durs)]
    return [round(b - a, 3) for a, b in zip(edges, edges[1:])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan'); ap.add_argument('--lang', default='ko'); ap.add_argument('--out')
    ap.add_argument('--stills', nargs='*', type=int); ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    P = Plan(a.plan, a.lang); p = P.p
    tmp = tempfile.mkdtemp(prefix='promo_')
    scenes = p['scenes']; end = p.get('end') or {}; end_dur = float(end.get('dur', 0))
    durs = [float(s['dur']) for s in scenes]; total = sum(durs) + end_dur
    mm = music_analysis(P, total, tmp)
    if mm and (p.get('music') or {}).get('beat_snap', True): durs = snap(durs, mm['beats'])
    mcaps = (p.get('music') or {}).get('captions')
    if mcaps == 'auto': mcaps = (mm or {}).get('captions', [])
    if not mcaps: mcaps = []
    cta = P.t(p.get('cta')); tc = p.get('title_card') or {}
    if cta: cta_png(P, cta, f'{tmp}/cta.png')
    starts = [sum(durs[:i]) for i in range(len(durs))]
    files = []
    for i, s in enumerate(scenes):
        dur, st0 = durs[i], starts[i]
        layers = []
        if i in tc.get('scenes', []):
            title_png(P, P.t(tc['lines']), P.t(tc.get('tag')), f'{tmp}/title.png'); layers.append((f'{tmp}/title.png', 0, dur))
        if s.get('big'):
            big_png(P, P.t(s['big']['num']), P.t(s['big']['label']), f'{tmp}/big{i}.png'); layers.append((f'{tmp}/big{i}.png', 0.25, dur))
        for k, c in enumerate(s.get('caps', [])):
            caption_png(P, P.t(c['text']), f'{tmp}/cap{i}_{k}.png'); layers.append((f'{tmp}/cap{i}_{k}.png', c.get('at', 0), c.get('to', dur)))
        for k, c in enumerate(mcaps):  # 음악 자막은 전체 시간축 기준 → 이 장면 안의 몫만
            a0, b0 = max(c['at'], st0), min(c['to'], st0 + dur)
            if b0 - a0 > 0.2 and P.t(c):
                pth = f'{tmp}/mus{i}_{k}.png'; music_png(P, P.t(c), pth); layers.append((pth, a0 - st0, b0 - st0))
        if cta: layers.append((f'{tmp}/cta.png', 0, dur))
        src = P.path(s.get('src') or p['source']); zoom = s.get('zoom', 0.05); yo = s.get('y', 140)
        z = (f"crop={P.W}:{P.H}:0:{yo},scale=w='trunc({P.W}*(1+{zoom}*t/{dur})/2)*2':h=-2:eval=frame,"
             f"crop={P.W}:{P.H}:(iw-{P.W})/2:(ih-{P.H})/2,setsar=1,fps=30")
        fcx = f'[0:v]{z}[v0]'; last = 'v0'
        for k, (pth, a1, b1) in enumerate(layers):
            fcx += f";[{last}][{k + 1}:v]overlay=0:0:enable='between(t,{a1:.3f},{b1:.3f})'[v{k + 1}]"; last = f'v{k + 1}'
        if i == 0: fcx += f";[{last}]fade=t=in:st=0:d=0.3[vf]"; last = 'vf'
        ins = ['-ss', str(s['start']), '-t', str(dur), '-i', src]
        for pth, _, _ in layers: ins += ['-loop', '1', '-t', str(dur), '-i', pth]
        if a.stills is not None:
            if i in a.stills:
                o = f"{os.path.splitext(a.out or 'still')[0]}_{a.lang}_{i}.jpg"
                run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', fcx, '-map', f'[{last}]', '-ss', str(dur * 0.75), '-frames:v', '1', o]); print(o)
            continue
        part = f'{tmp}/s{i:02d}.tmp.mp4'
        run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', fcx, '-map', f'[{last}]', '-t', str(dur), *ENC, part])
        os.replace(part, f'{tmp}/s{i:02d}.mp4'); files.append(f'{tmp}/s{i:02d}.mp4'); print(f'장면 {i + 1}/{len(scenes)}', flush=True)
    if a.stills is not None: return
    if end_dur:
        end_png(P, end, f'{tmp}/end.png')
        run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', f'{tmp}/end.png', '-vf',
             f'format=yuv420p,loop=-1:1,trim=duration={end_dur},fade=t=in:st=0:d=0.4,fade=t=out:st={end_dur - 0.6}:d=0.6', *ENC, f'{tmp}/end.mp4'])
        files.append(f'{tmp}/end.mp4')
    with open(f'{tmp}/list.txt', 'w') as fp:
        for f in files: fp.write(f"file '{f}'\n")
    run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', f'{tmp}/list.txt', '-c', 'copy', f'{tmp}/video.mp4'])
    out = a.out or f'promo_{a.lang}.mp4'
    mus = music_track(P, total, tmp)
    if mus: run(['ffmpeg', '-v', 'error', '-y', '-i', f'{tmp}/video.mp4', '-i', mus, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', out])
    else: os.replace(f'{tmp}/video.mp4', out)
    if mm: json.dump({k: mm[k] for k in ('bpm', 'bpm_confidence', 'sections', 'captions')}, open(os.path.splitext(out)[0] + '_music_map.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'완료 {out} · {total:.1f}초' + (f" · 템포 약 {mm['bpm']} BPM" if mm else ''))


if __name__ == '__main__':
    main()


# ── 테마 카드 (앱 스킨 색으로 만든 인트로·엔딩 화면) ───────────────────────────────
def _hex(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _staff(d, P, th, y0=1592, gap=26):
    for k in range(5): d.line((0, y0 + k * gap, P.W, y0 + k * gap), fill=_hex(th['accent']) + (150,), width=3)


def _logo(im, P, path, y, size=260):
    if path and os.path.exists(path):
        m = Image.open(path).convert('RGBA').resize((size, size)); im.alpha_composite(m, ((P.W - size) // 2, y))


def themed_intro_png(P, it, th, path):
    """인트로: 로고 · 작은 머리글 · 곡 제목 두 줄(둘째 줄 포인트색) · 알약 꼬리표 · 아래 오선."""
    im = Image.new('RGBA', (P.W, P.H), _hex(th['bg']) + (255,)); d = ImageDraw.Draw(im)
    _logo(im, P, P.path(it.get('logo')), 530, 180); d = ImageDraw.Draw(im)
    eb = P.t(it.get('eyebrow'))
    if eb: f = fit(d, eb, P.f_bold, 40, P.W - 160); tw = d.textlength(eb, font=f); d.text(((P.W - tw) / 2, 750), eb, font=f, fill=_hex(th['muted']))
    lines = P.t(it['title']); serif = P.path(th.get('serif')) or P.f_brand
    f = min((fit(d, l, serif, 150, P.W - 120, 70) for l in lines), key=lambda x: x.size)
    for i, l in enumerate(lines):
        tw = d.textlength(l, font=f); d.text(((P.W - tw) / 2, 830 + i * f.size * 1.08), l, font=f, fill=_hex(th['ink'] if i == 0 else th['accent']))
    pill = P.t(it.get('pill'))
    if pill:
        y = 830 + len(lines) * f.size * 1.08 + 50; fp = fit(d, pill, P.f_bold, 40, P.W - 240); tw = d.textlength(pill, font=fp)
        d.rounded_rectangle(((P.W - tw) / 2 - 34, y, (P.W + tw) / 2 + 34, y + 72), 36, fill=_hex(th['accent']))
        d.text(((P.W - tw) / 2, y + 36 - fp.size * 0.62), pill, font=fp, fill=_hex(th.get('on_accent', '#FFFFFF')))
    _staff(d, P, th); im.convert('RGB').save(path)


def themed_end_png(P, e, th, path):
    """엔딩: 로고 · 브랜드 이름 · 한 줄 소개 · 테두리 알약 주소 · 작은 안내 · 아래 오선."""
    im = Image.new('RGBA', (P.W, P.H), _hex(th['bg']) + (255,))
    _logo(im, P, P.path(e.get('logo')), 600, 260); d = ImageDraw.Draw(im)
    serif = P.path(th.get('serif')) or P.f_brand
    b = P.t(e.get('brand')); y = 930
    if b:
        f = fit(d, b, serif, 124, P.W - 160); tw = d.textlength(b, font=f); d.text(((P.W - tw) / 2, y), b, font=f, fill=_hex(th['ink']))
        y = d.textbbox(((P.W - tw) / 2, y), b, font=f)[3] + 34   # 글자 실제 아래 끝 기준으로 다음 줄
    tg = P.t(e.get('tagline'))
    if tg: f = fit(d, tg, P.f_bold, 50, P.W - 160); tw = d.textlength(tg, font=f); d.text(((P.W - tw) / 2, y), tg, font=f, fill=_hex(th['muted']))
    y += 50 + 60
    u = P.t(e.get('url'))
    if u:
        f = fit(d, u, serif, 66, P.W - 300); tw = d.textlength(u, font=f)
        d.rounded_rectangle(((P.W - tw) / 2 - 46, y, (P.W + tw) / 2 + 46, y + 104), 52, outline=_hex(th['accent']), width=4)
        d.text(((P.W - tw) / 2, y + 52 - f.size * 0.66), u, font=f, fill=_hex(th['accent'])); y += 104 + 56
    n = P.t(e.get('note'))
    if n: f = fit(d, n, P.f_bold, 38, P.W - 160); tw = d.textlength(n, font=f); d.text(((P.W - tw) / 2, y), n, font=f, fill=_hex(th['muted']))
    _staff(d, P, th); im.convert('RGB').save(path)
