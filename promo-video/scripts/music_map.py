#!/usr/bin/env python3
"""음악 흐름 지도 — 소리만 듣고 템포·구간·악기 변화(베이스/멜로디/세기/촘촘함)를 찾아
한글·영문 '음악 자막' 제안을 만든다. numpy·scipy·ffmpeg만 쓴다 (librosa 불필요).

  python3 music_map.py <오디오나 영상> [--start 초] [--dur 초] [--out map.json] [--min-sec 4]

결과 JSON: bpm, beats(박 시각), windows(0.5초 특징), sections(구간과 설명), captions(제안 자막 ko/en)
자막은 '제안'이다. 영상 장면(무슨 화면인지)은 소리로 알 수 없으니, 계획서에서 사람이/Claude가 다듬는다.
"""
import argparse, json, subprocess, sys
import numpy as np
from scipy.signal import stft, find_peaks
from scipy.ndimage import uniform_filter1d, median_filter

SR = 22050; HOP = 512; WIN = 0.5  # 특징 창 0.5초


def load(path, start=None, dur=None):
    cmd = ['ffmpeg', '-v', 'error']
    if start is not None: cmd += ['-ss', str(start)]
    if dur is not None: cmd += ['-t', str(dur)]
    cmd += ['-i', path, '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def spectro(y):
    f, t, Z = stft(y, fs=SR, nperseg=2048, noverlap=2048 - HOP, boundary=None)
    return f, t, np.abs(Z)


def onset_env(S):
    L = np.log1p(100 * S)
    flux = np.maximum(0, np.diff(L, axis=1)).sum(axis=0)
    flux = np.concatenate([[0], flux])
    flux -= uniform_filter1d(flux, 16)  # 느린 변화 빼기
    return np.maximum(flux, 0)


def tempo(env, fps, lo=70, hi=200, prior=120):
    """자기상관으로 박 주기 찾기. 사람 귀에 흔한 템포(약 120) 쪽을 조금 더 믿는다."""
    e = env - env.mean()
    ac = np.correlate(e, e, 'full')[len(e) - 1:]
    lags = np.arange(len(ac)) / fps
    ok = (lags >= 60 / hi) & (lags <= 60 / lo)
    if not ok.any() or ac[0] <= 0: return None, 0.0
    bpms = 60 / lags[ok]; score = ac[ok] / ac[0]
    w = np.exp(-0.5 * (np.log2(bpms / prior) / 0.9) ** 2)
    i = int(np.argmax(score * w)); bpm = float(bpms[i])
    # 다듬기: 한 박 지연은 프레임 단위라 거칠다 → 16박(가능하면) 지연의 봉우리로 다시 잰다
    for nb in (16, 8, 4):
        lag = nb * 60 / bpm * fps
        if lag * 1.06 >= len(ac): continue
        lo, hi = int(lag * 0.97), int(lag * 1.03) + 1
        k = lo + int(np.argmax(ac[lo:hi]))
        if k > 0: bpm = 60 * nb / (k / fps); break
    return bpm, float(score[i])


def beats(env, fps, bpm):
    if not bpm: return []
    period = fps * 60 / bpm
    pk, _ = find_peaks(env, distance=max(1, int(period * 0.6)))
    # 가장 잘 맞는 시작점(위상)을 찾아 박 격자를 깐다
    best, ph = -1, 0
    for p in np.linspace(0, period, 24, endpoint=False):
        idx = (np.arange(p, len(env), period)).astype(int)
        s = env[idx[idx < len(env)]].sum()
        if s > best: best, ph = s, p
    return [round(float(i / fps), 3) for i in np.arange(ph, len(env), period)]


def features(y, f, S, fps):
    n = int(len(y) / SR / WIN)
    hop_per_win = max(1, int(round(WIN * fps)))
    P = S ** 2
    band = lambda a, b: P[(f >= a) & (f < b)].sum(axis=0)
    low, mid, high = band(40, 250), band(250, 2000), band(2000, 8000)
    tot = low + mid + high + 1e-12
    cent = (f[:, None] * P).sum(axis=0) / (P.sum(axis=0) + 1e-12)
    env = onset_env(S)
    out = []
    for k in range(n):
        a, b = k * hop_per_win, min((k + 1) * hop_per_win, P.shape[1])
        if a >= b: break
        seg = y[int(k * WIN * SR):int((k + 1) * WIN * SR)]
        rms = float(np.sqrt(np.mean(seg ** 2)) + 1e-9)
        pk, _ = find_peaks(env[a:b], height=np.percentile(env, 75))
        out.append(dict(t=round(k * WIN, 2), db=round(20 * np.log10(rms), 2),
                        low=float(low[a:b].sum() / tot[a:b].sum()), mid=float(mid[a:b].sum() / tot[a:b].sum()),
                        high=float(high[a:b].sum() / tot[a:b].sum()), bright=float(np.median(cent[a:b])),
                        dens=len(pk) / WIN))
    return out


def sections(W, min_sec):
    """특징이 크게 바뀌는 곳에서 자른다 (앞뒤 2초 평균 비교 = 새로움 곡선)."""
    keys = ['db', 'low', 'mid', 'bright', 'dens']
    X = np.array([[w[k] for k in keys] for w in W], dtype=float)
    X = median_filter(X, size=(3, 1))
    X = (X - X.mean(0)) / (X.std(0) + 1e-9)
    h = int(2 / WIN); nov = np.zeros(len(X))
    for i in range(h, len(X) - h):
        nov[i] = np.linalg.norm(X[i:i + h].mean(0) - X[i - h:i].mean(0))
    minw = int(min_sec / WIN)
    pk, _ = find_peaks(nov, distance=minw, height=max(1.0, np.percentile(nov, 80)))
    cuts = [0] + [int(p) for p in pk if minw <= p <= len(X) - minw] + [len(X)]
    secs = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a < 2: continue
        seg = W[a:b]; m = lambda k: float(np.mean([w[k] for w in seg]))
        secs.append(dict(start=W[a]['t'], end=round(W[b - 1]['t'] + WIN, 2), db=m('db'), low=m('low'), mid=m('mid'),
                         high=m('high'), bright=m('bright'), dens=m('dens'), novelty=float(nov[a]) if a else 0.0))
    return secs


def describe(secs, bpm_all, y, fps_fn):
    """구간마다 앞 구간과 비교해 '무엇이 바뀌었는지'를 한·영 문장으로."""
    caps = []
    dbs = np.array([s['db'] for s in secs]); lows = np.array([s['low'] for s in secs]); dens = np.array([s['dens'] for s in secs])
    for i, s in enumerate(secs):
        tags = []
        s['bpm'] = s.get('bpm')
        if i == 0:
            ko = '반주 시작' + (f' · 약 {round(bpm_all)} BPM' if bpm_all else '')
            en = 'Groove kicks in' + (f' · ~{round(bpm_all)} BPM' if bpm_all else '')
            tags.append('start')
        else:
            p = secs[i - 1]; ko_parts, en_parts = [], []
            if s['low'] - p['low'] > 0.12 and s['mid'] < p['mid']:
                ko_parts.append('베이스가 앞으로'); en_parts.append('Bass steps forward'); tags.append('bass_up')
            elif p['low'] - s['low'] > 0.12:
                ko_parts.append('멜로디가 위로 올라와요'); en_parts.append('Melody takes the lead'); tags.append('melody_up')
            if s['db'] - p['db'] > 2.5:
                ko_parts.append('소리가 커지며 고조'); en_parts.append('Building up'); tags.append('louder')
            elif p['db'] - s['db'] > 2.5:
                ko_parts.append('잠시 숨 고르기'); en_parts.append('Easing off'); tags.append('softer')
            if s['dens'] > p['dens'] * 1.35 and s['dens'] - p['dens'] > 0.6:
                ko_parts.append('음이 촘촘해져요'); en_parts.append('Busier lines'); tags.append('denser')
            elif p['dens'] > s['dens'] * 1.35 and p['dens'] - s['dens'] > 0.6:
                ko_parts.append('여유 있게 띄엄띄엄'); en_parts.append('More space'); tags.append('sparser')
            if s.get('bpm') and p.get('bpm') and abs(s['bpm'] - p['bpm']) / p['bpm'] > 0.08:
                up = s['bpm'] > p['bpm']
                ko_parts.append(f"템포 {'↑' if up else '↓'} 약 {round(s['bpm'])}"); en_parts.append(f"Tempo {'up' if up else 'down'} ~{round(s['bpm'])}"); tags.append('tempo')
            if not ko_parts:
                ko_parts, en_parts = ['같은 흐름으로 계속'], ['Same groove rolls on']; tags.append('same')
            ko, en = ' · '.join(ko_parts[:2]), ' · '.join(en_parts[:2])
        s['tags'] = tags
        if tags == ['same'] and caps:  # 바뀐 게 없으면 앞 자막을 늘린다
            caps[-1]['to'] = s['end']; continue
        caps.append(dict(at=s['start'], to=s['end'], ko='♪ ' + ko, en='♪ ' + en, tags=tags))
    return caps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('--start', type=float); ap.add_argument('--dur', type=float)
    ap.add_argument('--out', default='music_map.json'); ap.add_argument('--min-sec', type=float, default=4.0)
    a = ap.parse_args()
    y = load(a.src, a.start, a.dur)
    if len(y) < SR: sys.exit('소리가 1초보다 짧습니다')
    f, t, S = spectro(y); fps = SR / HOP
    env = onset_env(S)
    bpm, conf = tempo(env, fps)
    W = features(y, f, S, fps)
    secs = sections(W, a.min_sec)
    for s in secs:  # 구간별 템포 (8초 이상일 때만 믿는다)
        a0, b0 = int(s['start'] * fps), int(s['end'] * fps)
        s['bpm'] = tempo(env[a0:b0], fps)[0] if s['end'] - s['start'] >= 8 else None
    caps = describe(secs, bpm, y, fps)
    alt = sorted({round(bpm * k, 1) for k in (0.5, 2)}) if bpm else []
    res = dict(bpm_alternatives=alt, source=a.src, start=a.start or 0, duration=round(len(y) / SR, 2), bpm=round(bpm, 1) if bpm else None,
               bpm_confidence=round(conf, 2), beats=beats(env, fps, bpm), sections=secs, captions=caps, windows=W)
    with open(a.out, 'w', encoding='utf-8') as fp: json.dump(res, fp, ensure_ascii=False, indent=1)
    print(f"템포 약 {res['bpm']} BPM (확신 {res['bpm_confidence']}) · 구간 {len(secs)}개 · 반/두 배일 수도: {alt} → 화면에 적힌 BPM과 녹화 속도(상태 표시줄 시계)로 확인")
    for c in caps: print(f"  {c['at']:6.1f}~{c['to']:6.1f}s  {c['ko']}  |  {c['en']}")


if __name__ == '__main__':
    main()
