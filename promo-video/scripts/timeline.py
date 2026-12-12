#!/usr/bin/env python3
"""원본 소리를 그대로 쓰는 편집 — 계획서(timeline.json) 한 장 → 세로 홍보 영상.

원리
  · 소리 = 원본 녹화(aroll)의 구간들을 이어 붙인 것. 구간 경계는 박에 맞춰 자른다 (헤드 → 솔로 → 엔딩 '시간 이동').
  · 화면 = 기본은 원본 녹화의 '같은 시각' 장면 (소리와 늘 맞음).
  · cutaways = 소리는 그대로 흐르는 동안 다른 화면(기능 장면 등)을 잠깐 끼운다. speed: 2·3이면 그 화면만 빨리 감기. 끝나면 원본의 그 시각 장면으로 돌아온다.
  · end = 마지막 음이 울리는 동안 끝 카드가 떠오르고, 소리가 끝나면 영상도 끝난다 (+ hold 초).

  python3 timeline.py timeline.json --lang ko --out promo_ko.mp4
  python3 timeline.py timeline.json --lang ko --plan-only     # 소리 분석·박 맞춤 결과(구간·템포)만 보기
  python3 timeline.py timeline.json --lang en --stills 3 12.5 # 출력 시각(초) 몇 곳의 정지 화면만
"""
import argparse, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R
import music_map as M


def analyze(src, a, b):
    """구간 앞뒤 여유를 두고 박을 찾는다 → (박 시각 목록(원본 기준), 템포)."""
    pad = 3.0; s0 = max(0.0, a - pad)
    y = M.load(src, s0, (b - a) + 2 * pad)
    f, t, S = M.spectro(y); fps = M.SR / M.HOP; env = M.onset_env(S)
    bpm, conf = M.tempo(env, fps)
    beats = [s0 + x for x in M.beats(env, fps, bpm)]
    return beats, bpm, conf


def snap_to(beats, t, tol):
    if not beats: return t
    b = min(beats, key=lambda x: abs(x - t)); return b if abs(b - t) <= tol else t


def build_segments(P, plan, verbose=True):
    ar = plan['aroll']; src = P.path(ar['src']); out = []; ot = 0.0
    for i, sg in enumerate(ar['segments']):
        beats, bpm, conf = analyze(src, sg['from'], sg['to'])
        beat_len = 60 / bpm if bpm else 0.5
        a = snap_to(beats, sg['from'], beat_len / 2) if ar.get('snap', True) else sg['from']
        b = snap_to(beats, sg['to'], beat_len / 2) if ar.get('snap', True) and not sg.get('to_end') else sg['to']
        out.append(dict(i=i, label=sg.get('label', ''), src_from=round(a, 3), src_to=round(b, 3), out_from=round(ot, 3),
                        out_to=round(ot + b - a, 3), bpm=round(bpm, 1) if bpm else None, conf=round(conf, 2)))
        ot += b - a
        if verbose: print(f"구간 {i + 1} {sg.get('label', ''):6s} 원본 {a:7.2f}~{b:7.2f}s → 출력 {out[-1]['out_from']:6.2f}~{out[-1]['out_to']:6.2f}s · 템포 약 {out[-1]['bpm']} (확신 {conf:.2f})")
    return out, ot


def src_time(segs, t):
    """출력 시각 → 원본 녹화 시각 (aroll 화면을 소리와 맞추기)."""
    for s in reversed(segs):  # 경계 시각은 '다음' 구간의 시작으로 (12/12 버그: 앞 구간 끝을 이어 보여 줌)
        if s['out_from'] - 1e-6 <= t < s['out_to']: return s['src_from'] + max(0.0, t - s['out_from'])
    s = segs[-1]; return s['src_to']


def pieces(segs, cutaways, total):
    """출력 시간축을 화면 조각으로 나눈다: aroll 조각(구간 경계에서 끊김)과 cutaway 조각."""
    marks = {0.0, total}
    for s in segs: marks |= {s['out_from'], s['out_to']}
    for c in cutaways: marks |= {c['at'], min(total, c['at'] + c['dur'])}
    marks = sorted(m for m in marks if 0 <= m <= total)
    out = []
    for a, b in zip(marks, marks[1:]):
        if b - a < 1 / 30: continue
        cw = next((c for c in cutaways if c['at'] - 1e-6 <= a and b <= c['at'] + c['dur'] + 1e-6), None)
        out.append(dict(a=a, b=b, cut=cw))
    return out


def masks_for(masks, pc, s_src, s0, sp, dur, src_default, P):
    """이 조각에 걸리는 가림 상자 → [(x,y,w,h,sigma,a,b)] (조각 안 시각).
    출력 시각(at/to) 또는 원본 시각(src_from/src_to, src 생략 시 aroll 녹화)으로 지정."""
    out = []
    for m in masks or []:
        x, y, w, h = [int(v) for v in m['box']]
        if 'at' in m:
            a0, b0 = m['at'] - pc['a'], m['to'] - pc['a']
        else:
            msrc = P.path(m.get('src')) or src_default
            if os.path.abspath(msrc) != os.path.abspath(s_src): continue
            a0, b0 = (m['src_from'] - s0) / sp, (m['src_to'] - s0) / sp
        a0, b0 = max(0.0, a0), min(dur, b0)
        if b0 - a0 > 1e-3: out.append((x, y, w, h, float(m.get('sigma', 28)), a0, b0, m.get('style', 'blur')))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan'); ap.add_argument('--lang', default='ko'); ap.add_argument('--out')
    ap.add_argument('--plan-only', action='store_true'); ap.add_argument('--stills', nargs='*', type=float)
    a = ap.parse_args()
    P = R.Plan(a.plan, a.lang); p = P.p; ar = p['aroll']; src = P.path(ar['src'])
    tmp = tempfile.mkdtemp(prefix='tl_')
    segs, total_audio = build_segments(P, p)
    end = p.get('end') or {}; hold = float(end.get('hold', 1.0)); overlap = float(end.get('overlap', 2.5))
    total = total_audio + hold
    if a.plan_only:
        json.dump(segs, open(os.path.splitext(a.out or 'timeline')[0] + '_segments.json', 'w'), ensure_ascii=False, indent=1); return

    # ── 소리: 구간을 잘라 짧게 페이드 → 이어 붙이기 → 끝에 hold만큼 무음 → 음량 맞춤
    xf = float(ar.get('xfade', 0.04)); parts = []
    for s in segs:
        pth = f"{tmp}/a{s['i']}.wav"; d = s['src_to'] - s['src_from']
        last = s is segs[-1]
        af = f"afade=t=in:d={xf}" + (f",afade=t=out:st={d - xf}:d={xf}" if not last else f",afade=t=out:st={max(0, d - float(end.get('fade', 1.2)))}:d={float(end.get('fade', 1.2))}")
        R.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(s['src_from']), '-t', str(d), '-i', src, '-vn', '-af', af, '-ar', '48000', '-ac', '2', pth]); parts.append(pth)
    with open(f'{tmp}/al.txt', 'w') as fp:
        for x in parts: fp.write(f"file '{x}'\n")
    R.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', f'{tmp}/al.txt', '-af', f"apad=pad_dur={hold},loudnorm=I={ar.get('loudness', -14)}:TP=-1.5", '-ar', '48000', f'{tmp}/audio.wav'])

    # ── 음악 자막: 목록이면 그대로, "auto"면 이어 붙인 소리를 분석한 제안
    mcaps = (p.get('music') or {}).get('captions') or []
    if mcaps == 'auto':
        R.run([sys.executable, f'{os.path.dirname(R.__file__)}/music_map.py', f'{tmp}/audio.wav', '--dur', str(total_audio), '--out', f'{tmp}/mm.json'])
        mcaps = json.load(open(f'{tmp}/mm.json', encoding='utf-8'))['captions']

    # ── 겹쳐 그릴 그림들 (출력 시각 기준)
    layers = []  # (png, a, b)
    cta = P.t(p.get('cta'))
    if cta: R.cta_png(P, cta, f'{tmp}/cta.png'); layers.append((f'{tmp}/cta.png', 0, total_audio - overlap))
    tc = p.get('title_card')
    if tc: R.title_png(P, P.t(tc['lines']), P.t(tc.get('tag')), f'{tmp}/title.png'); layers.append((f'{tmp}/title.png', tc.get('at', 0), tc.get('to', 5)))
    for k, c in enumerate(p.get('captions', [])):
        pth = f'{tmp}/cap{k}.png'; R.caption_png(P, P.t(c['text']), pth); layers.append((pth, c['at'], c['to']))
    for k, c in enumerate(mcaps):
        if P.t(c): pth = f'{tmp}/mus{k}.png'; R.music_png(P, P.t(c), pth); layers.append((pth, c['at'], min(c['to'], total_audio - overlap)))
    for k, c in enumerate(p.get('cutaways', [])):
        if c.get('big'):
            pth = f'{tmp}/big{k}.png'; R.big_png(P, P.t(c['big']['num']), P.t(c['big']['label']), pth); layers.append((pth, c['at'] + 0.25, c['at'] + c['dur']))
    th = p.get('theme')
    if end:
        (R.themed_end_png(P, end, th, f'{tmp}/end.png') if th else R.end_png(P, end, f'{tmp}/end.png')); end_at = total_audio - overlap
    it = p.get('intro')  # 인트로 카드: 음악이 흐르는 동안 처음 몇 초를 덮고 서서히 사라짐 (맨 위에 그림)
    if it and th:
        R.themed_intro_png(P, it, th, f'{tmp}/intro.png'); layers.append((f'{tmp}/intro.png', 0, float(it.get('dur', 3.0))))
        if a.out and not a.stills: import shutil; shutil.copy(f'{tmp}/intro.png', os.path.splitext(a.out)[0] + '_cover.png')  # 릴스 커버용

    # ── 화면 조각마다 인코딩
    cuts = p.get('cutaways', []); files = []
    pcs = pieces(segs, cuts, total)
    want = a.stills
    for n, pc in enumerate(pcs):
        dur = pc['b'] - pc['a']
        if pc['cut']:
            c = pc['cut']; s_src = P.path(c.get('src') or src); sp = float(c.get('speed', 1)); s0 = c['start'] + (pc['a'] - c['at']) * sp; yo = c.get('y', ar.get('y', 140)); zoom = c.get('zoom', 0.05)
        else:
            s_src = src; s0 = src_time(segs, pc['a']); yo = ar.get('y', 140); zoom = 0.0; sp = 1.0
            if pc['a'] >= total_audio - 1e-6: s0 = segs[-1]['src_to'] - 1 / 30  # hold: 마지막 장면 멈춤
        ly = [(pth, max(0, la - pc['a']), lb - pc['a']) for pth, la, lb in layers if lb > pc['a'] and la < pc['b']]
        if end and pc['b'] > end_at: ly.append((f'{tmp}/end.png', max(0, end_at - pc['a']), dur + 1))
        z = (('' if sp == 1 else f"setpts=PTS/{sp},") + f"crop={P.W}:{P.H}:0:{yo},scale=w='trunc({P.W}*(1+{zoom}*t/{dur})/2)*2':h=-2:eval=frame,"
             f"crop={P.W}:{P.H}:(iw-{P.W})/2:(ih-{P.H})/2,setsar=1,fps=30,scale=in_color_matrix=bt709:in_range=tv,format=gbrp")
        hold_piece = bool(pc['a'] >= total_audio - 1e-6 and end)
        if hold_piece:  # 소리가 끝난 뒤: 끝 카드만 (바탕 자체가 끝 카드)
            z = f"scale={P.W}:{P.H},setsar=1,fps=30,format=gbrp"; ly = [x for x in ly if not x[0].endswith('end.png')]
        fcx = f'[0:v]{z}[v0]'; last = 'v0'
        if not hold_piece:  # 관리자 화면·개인정보 등 가림 (흐림 또는 모자이크) — 자막·카드는 그 위에 얹힘
            for q, (mx, my, mw, mh, sg, ma, mb, st) in enumerate(masks_for(p.get('masks'), pc, s_src, s0, sp, dur, src, P)):
                eff = f"gblur=sigma={sg}" if st == 'blur' else f"scale={max(2, mw // 24)}:{max(2, mh // 24)},scale={mw}:{mh}:flags=neighbor"
                fcx += (f";[{last}]split[mA{q}][mB{q}];[mB{q}]crop={mw}:{mh}:{mx}:{my},{eff}[mC{q}]"
                        f";[mA{q}][mC{q}]overlay={mx}:{my}:enable='between(t,{ma:.3f},{mb:.3f})'[mv{q}]"); last = f'mv{q}'
        for k, (pth, la, lb) in enumerate(ly):
            if pth.endswith('intro.png'):  # 인트로는 끝에서 0.5초 동안 서서히 사라짐
                fo = float(it.get('dur', 3.0)) - 0.5 - pc['a']
                fcx += f";[{k + 1}:v]format=rgba,fade=t=out:st={max(0.0, fo):.3f}:d=0.5:alpha=1[i{k}];[{last}][i{k}]overlay=0:0:format=gbrp:enable='lt(t,{lb:.3f})'[v{k + 1}]"
            elif pth.endswith('end.png'):  # 끝 카드는 서서히 (이미 다 떠오른 뒤의 조각이면 그대로)
                if end_at < pc['a'] - 0.05: fcx += f";[{last}][{k + 1}:v]overlay=0:0:format=gbrp[v{k + 1}]"
                else: fcx += f";[{k + 1}:v]format=rgba,fade=t=in:st={la:.3f}:d=0.9:alpha=1[e{k}];[{last}][e{k}]overlay=0:0:format=gbrp[v{k + 1}]"
            else:
                fcx += f";[{last}][{k + 1}:v]overlay=0:0:format=gbrp:enable='between(t,{la:.3f},{lb:.3f})'[v{k + 1}]"
            last = f'v{k + 1}'
        if n == 0 and not p.get('intro'): fcx += f";[{last}]fade=t=in:st=0:d=0.3[vf]"; last = 'vf'   # 인트로 카드가 있으면 첫 장면을 검은색에서 시작하지 않는다 (인스타가 첫 장면을 커버로 씀)
        fcx += f";[{last}]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[vo]"; last = 'vo'
        ins = ['-framerate', '30', '-loop', '1', '-t', f'{dur:.3f}', '-i', f'{tmp}/end.png'] if hold_piece else ['-ss', f'{s0:.3f}', '-t', f'{dur * sp:.3f}', '-i', s_src]
        # 빨리 감기(speed)는 화면만 — 소리는 늘 원본 속도
        for pth, _, _ in ly: ins += ['-loop', '1', '-t', f'{dur:.3f}', '-i', pth]
        if want is not None:
            for w in want:
                if pc['a'] <= w < pc['b']:
                    o = f"{os.path.splitext(a.out or 'still')[0]}_{a.lang}_{w}.jpg"
                    R.run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', fcx, '-map', f'[{last}]', '-ss', f'{w - pc["a"]:.3f}', '-frames:v', '1', o]); print(o)
            continue
        part = f'{tmp}/p{n:03d}.tmp.mp4'
        R.run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', fcx, '-map', f'[{last}]', '-t', f'{dur:.3f}', *R.ENC, '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', part])
        os.replace(part, f'{tmp}/p{n:03d}.mp4'); files.append(f'{tmp}/p{n:03d}.mp4')
        print(f"조각 {n + 1}/{len(pcs)} {'끼움' if pc['cut'] else '원본'} {pc['a']:.2f}~{pc['b']:.2f}s", flush=True)
    if want is not None: return
    with open(f'{tmp}/vl.txt', 'w') as fp:
        for x in files: fp.write(f"file '{x}'\n")
    R.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', f'{tmp}/vl.txt', '-c', 'copy', f'{tmp}/video.mp4'])
    out = a.out or f'promo_{a.lang}.mp4'
    R.run(['ffmpeg', '-v', 'error', '-y', '-i', f'{tmp}/video.mp4', '-i', f'{tmp}/audio.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', out])
    json.dump(segs, open(os.path.splitext(out)[0] + '_segments.json', 'w'), ensure_ascii=False, indent=1)
    print(f'완료 {out} · {total:.1f}초 (소리 {total_audio:.1f}초 + 끝 {hold}초)')


if __name__ == '__main__':
    main()
