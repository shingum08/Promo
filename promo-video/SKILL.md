---
name: promo-video
description: 앱 화면 녹화로 1분 내외 세로 홍보 영상(한글·영문)을 만들 때 쓴다. 계획서 한 장만 쓰고 고정된 렌더러로 뽑으며, 소리를 분석해 음악 흐름 자막(템포·베이스·고조 등)을 단다.
---

# 홍보 영상 — 계획서 한 장 + 고정 렌더러

영상을 만들 때마다 편집 코드를 새로 짜지 않는다. **바꾸는 건 계획서(plan.json)뿐**이고,
`scripts/render.py`가 계획서를 읽어 영상을 뽑는다. 같은 계획서로 `--lang ko`, `--lang en` 두 번 돌리면 한글판·영문판이 나온다.

## 순서

1. **소재 보기** — 화면 녹화(소스)와 레퍼런스 영상의 장면을 타임스탬프 붙은 모음 그림으로 본다.
   ```bash
   ffmpeg -i src.mp4 -vf "fps=1/4,scale=180:-1,drawtext=fontfile=<글꼴>:text='%{pts\:hms}':x=4:y=40:fontsize=22:fontcolor=yellow:box=1:boxcolor=black,tile=14x3" -frames:v 2 idx_%d.jpg
   ```
   쓸 구간을 고를 때 **관리자 화면(예: "비교 스위치 (관리자)", "회원 관리")·개인정보가 보이는 구간은 빼고**, 고른 구간은 0.5~1초 간격으로 다시 확인한다.
2. **배경음 고르기** — 홍보용은 **85~95 BPM의 느긋한 템포**가 기본 (130 BPM은 너무 빠르다는 운영자 판단, 12/12).
   화면 녹화 속 반주가 빠르면 EzImprovJazz 앱 반주를 원하는 템포로 따로 뽑는다:
   ```bash
   JAZZ=<재즈 저장소> SONG=it-had-to-be-you BPM=88 SEC=92 OUT=music.raw NODE_PATH=$(npm root -g) node scripts/app_music.cjs
   # 앞쪽 무음 길이가 매번 다르다 → 첫 소리 시각(예 7.1초)을 찾아 그 직전부터 자르기
   ffmpeg -f s16le -ar 48000 -ac 2 -i music.raw -ss 7.0 -t 60 music.wav
   ```
   시간을 늘려 느리게 하는(atempo) 방법은 소리가 뭉개지므로 쓰지 않는다.
3. **음악 지도** — 배경음으로 쓸 구간을 분석한다 (몇 초면 끝남, AI 사용 0).
   ```bash
   python3 scripts/music_map.py src.mp4 --start 200 --dur 58 --out music_map.json
   ```
   템포(BPM), 박 위치, 소리가 바뀌는 구간(베이스가 앞으로 / 멜로디가 위로 / 고조 / 숨 고르기 / 촘촘해짐 / 템포 변화)과 한·영 **제안 자막**이 나온다.
4. **계획서 쓰기** — `examples/ezimprovjazz/plan.json`을 복사해 장면·자막·음악 자막을 고친다.
   음악 자막은 제안을 그대로 쓰지 말고 **화면 정보(곡 이름, 화면에 보이는 템포, 지금 나오는 파트)로 다듬는다.**
   예: 제안 "♪ 베이스가 앞으로" + 화면에 베이스 워킹 악보 → "♪ 베이스 워킹 라인이 걸어 들어와요".
   그대로 쓰려면 `"captions": "auto"`.
5. **정지 화면 확인** — 글자가 가장 많은 장면 몇 개만 빠르게 뽑아 본다.
   ```bash
   python3 scripts/render.py plan.json --lang en --out st.jpg --stills 0 5 11
   ```
6. **렌더** — 언어마다 한 번 (1분 영상 약 1분).
   ```bash
   python3 scripts/render.py plan.json --lang ko --out promo_ko.mp4
   python3 scripts/render.py plan.json --lang en --out promo_en.mp4
   ```
7. **전체 훑기** — 0.5초 간격 모음 그림으로 관리자 화면·잘린 글자가 없는지 마지막으로 본다.

## 먼저 확인: 녹화가 실제 속도인가 (12/12 실수)

화면 녹화 파일이 **배속으로 저장된 경우**가 있다 (홍보자료_1.mp4: 영상 5분 23초 동안 상태 표시줄 시계가 11분 흐름 = 2배속, 소리도 2배속).
- 영상 길이와 상태 표시줄 시계(처음·끝)를 비교한다. 다르면 그 파일의 소리는 쓰지 않는다 — 원본 속도 녹화를 다시 받는다.
- 템포 측정은 반/두 배로 틀릴 수 있다 (2배속 260을 129로 잼). `bpm_alternatives`를 화면에 적힌 BPM과 맞춰 본다.
- 빨리 감기는 **화면만** (`cutaways[].speed` 2·3). 소리는 언제나 원본 속도.

## 원본 소리를 그대로 쓰는 편집 (timeline.py) — 연주 녹화가 있을 때의 기본

앱에서 곡 하나를 **카운트부터 엔딩까지 한 번에** 녹화(소리 포함)한 영상이 있으면 이 방식을 쓴다.
- 소리는 원본 그대로. 구간(헤드 → 솔로 → 엔딩)을 골라 잇고, 경계는 **원본 소리를 분석한 박**에 맞춰 자른다 (곡마다 템포가 달라서 매번 잰다).
- 화면은 원본의 **같은 시각** 장면. `cutaways`로 다른 화면(기능 장면)을 끼우면 소리는 계속 흐르고, 끝나면 원본의 그 시각으로 돌아온다.
- 엔딩 마지막 음이 울리는 동안 끝 카드가 서서히 떠오르고(`end.overlap`), 소리가 끝나면 `hold`초 뒤 영상도 끝난다.
- 구간 시각은 원본에서 마디 하이라이트를 보고 프레이즈 첫 박 근처로 고른다 (마디 길이 = 4 × 60 ÷ BPM).

```bash
python3 scripts/timeline.py timeline.json --plan-only --out t      # 구간·템포·박 맞춤 결과만
python3 scripts/timeline.py timeline.json --lang ko --stills 2 17 41  # 출력 시각(초) 정지 화면
python3 scripts/timeline.py timeline.json --lang ko --out promo_ko.mp4
```
- **인트로·엔딩 카드는 녹화 화면의 앱 스킨 색으로** (`theme`: bg·ink·accent·muted·serif — 앱 template.html의 `html[data-theme=…]` 값을 가져온다). `intro`는 로고·머리글·곡 제목 두 줄(둘째 줄 포인트색)·알약 꼬리표·아래 오선, 음악이 흐르는 처음 몇 초를 덮고 사라진다. `end`는 로고·브랜드·한 줄 소개·테두리 알약 주소·안내·오선.
- **가리기(`masks`)**: 관리자 화면·개인정보가 보이는 부분은 먼저 그 구간을 빼는 게 원칙이고, 장면은 쓰고 싶은데 일부만 문제면 상자를 흐리게(`"style": "blur"`, `sigma` 기본 28) 또는 모자이크(`"pixelate"`)로 가린다. **기본은 흐림** — 운영자 선호(12/13), 모자이크는 따로 요청할 때만.
  `{"box": [x, y, w, h], "src_from": 55.5, "src_to": 60.5}` — 상자는 **출력 화면(1080×1920) 좌표**, 시간은 원본 녹화 시각(그 장면이 aroll이든 끼운 장면이든 따라감, 다른 파일이면 `"src"`). 출력 시각으로 지정하려면 `"at"`, `"to"`.
  가린 장면은 `zoom: 0`으로 두면 상자가 밀리지 않는다. 정지 화면으로 글자가 안 읽히는지 꼭 확인. 자막·카드는 가림 위에 얹힌다. 예시 `examples/mask_test/timeline.json`.
- 겹치는 그림은 RGB에서 합성하고 마지막에 BT.709로 한 번만 바꾼다 (조각마다 색이 달라지지 않게).
- 엔딩 연결: 태그는 곡의 마지막 두 마디를 반복하므로, 솔로를 **30마디 끝**에서 끊고 엔딩으로 넘어가면 화성이 이어진다. 헤드 아웃 조각을 끼우지 않는다.

예시: `examples/rose_room/timeline.json` (12/12 운영자 OK 판) · `examples/timeline_test/timeline.json` (aroll.segments · captions(출력 시각) · cutaways{at,dur,start,y,big} · end{overlap,hold,fade}).

## 계획서 항목 (render.py — 장면을 이어 붙이는 방식)

| 항목 | 뜻 |
|---|---|
| `size`, `accent` | 크기(기본 1080×1920), 포인트색 |
| `fonts.bold/title/brand` | 글꼴 파일. 없으면 Noto Sans/Serif CJK로 대신함 |
| `source` | 기본 화면 녹화 파일 (장면마다 `src`로 바꿀 수 있음) |
| `music` | `src`, `start`(초), `loudness`(기본 −14 LUFS), `beat_snap`(장면 경계를 박에 맞춤, 기본 true), `captions`(목록 / "auto" / false) |
| `title_card` | 처음 장면들(`scenes`)에 뜨는 제목 카드 `lines`, `tag` |
| `cta` | 화면 아래 주소 단추 문구 |
| `scenes[]` | `start`(소스 초), `dur`, `y`(세로 자르기 시작점), `zoom`(기본 0.05), `caps[]`({text, at, to}), `big`({num, label} — 큰 숫자 장면) |
| `end` | 끝 카드: `dur`, `logo`, `brand`, `lines`, `button`, `url`, `note` |

글자는 모두 `"문구"` 또는 `{"ko": "...", "en": "..."}`. 영문이 길면 렌더러가 글자 크기를 줄여 넘치지 않게 한다.

## 지킬 것

- EzImprovJazz 홍보 문구에 **"AI", "generate/생성기"를 쓰지 않는다** (결제사 심사 오해).
- 화면 녹화의 앱 소리를 배경음으로 쓴다. 남의 음악을 넣지 않는다.
- 음악 자막은 소리 분석 '제안'을 사람이 다듬은 것이다 — 소리만으로는 악기 이름을 확신할 수 없으니, 화면에 근거가 없으면 "베이스가 앞으로"처럼 들리는 변화만 적는다.
- 토큰을 재려면 작업 직전·직후에 사용량을 읽어 뺀다.
