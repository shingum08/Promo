# Promo — 홍보 영상 스킬 (`promo-video`)

앱 화면 녹화 한 편으로 1분 내외 세로 홍보 영상(한글·영문)을 만드는 Claude 스킬입니다.
영상마다 바뀌는 것은 **계획서(JSON) 한 장**뿐이고, 편집은 고정된 프로그램이 합니다.

## 무엇을 하나

- **원본 소리를 그대로** 쓰면서 헤드 → 솔로 → 엔딩 구간을 골라 잇습니다. 자르는 자리는 녹화 소리를 분석해 찾은 **박**에 맞춥니다 (곡마다 템포가 달라 매번 잼).
- 화면은 소리와 **같은 시각**의 원본 장면이 기본이고, 기능 장면을 끼워 넣어도 소리는 계속 흐르다가 원본으로 돌아옵니다 (끼운 화면만 2·3배 빨리 감기 가능).
- 관리자 화면·개인정보가 보이는 부분은 **흐림 또는 모자이크로 가릴** 수 있습니다 (`masks`).
- 소리 변화(템포·베이스·고조·숨 고르기)를 찾아 **음악 흐름 자막**을 제안합니다.
- 인트로·엔딩 카드는 녹화에 쓴 **앱 테마 색**으로 그리고, 릴스 커버 그림(`_cover.png`)도 함께 만듭니다.

## 구성

```
promo-video/
├── SKILL.md                 # 작업 순서와 지킬 것 (Claude가 읽는 안내서)
├── scripts/
│   ├── timeline.py          # 원본 소리 그대로 편집 (기본)
│   ├── render.py            # 장면 이어 붙이기 방식 + 카드 그리기
│   ├── music_map.py         # 템포·박·구간·음악 자막 제안 (numpy/scipy)
│   └── app_music.cjs        # (선택) EzImprovJazz 앱 반주를 원하는 템포로 뽑기 — 재즈 앱 저장소 필요
└── examples/
    ├── rose_room/timeline.json      # 실제 사용한 계획서 (Rose Room · 133 BPM)
    ├── timeline_test/timeline.json  # 기능 시험용
    ├── mask_test/timeline.json      # 가리기(흐림·모자이크) 예시
    └── ezimprovjazz/                # 장면 이어 붙이기 방식 예시 + 로고
```

## 필요한 것

- Python 3 (Pillow, numpy, scipy), ffmpeg
- 글꼴: 계획서의 `fonts` 경로가 없으면 Noto Sans/Serif CJK로 대신합니다.

## 쓰는 법

```bash
python3 promo-video/scripts/music_map.py 녹화.mp4 --start 68 --dur 190        # 템포·박 확인
python3 promo-video/scripts/timeline.py 계획서.json --plan-only --out t         # 구간·박 맞춤 결과만
python3 promo-video/scripts/timeline.py 계획서.json --lang ko --stills 2 17 41  # 정지 화면 확인
python3 promo-video/scripts/timeline.py 계획서.json --lang ko --out promo_ko.mp4
python3 promo-video/scripts/timeline.py 계획서.json --lang en --out promo_en.mp4
```

계획서 항목과 작업 순서는 `promo-video/SKILL.md`에 있습니다.

## Claude에 스킬로 올리기

`promo-video` 폴더를 ZIP으로 묶어 claude.ai의 Customize → Skills → "+" → Upload a skill로 올립니다.

```bash
zip -r promo-video.zip promo-video -x "*/__pycache__/*"
```
