# 제주부동산 25시 AI 자동화 영상 제작 파이프라인

> **무편집 로우(RAW) 촬영 클립 + 매물 메모**만으로 방송국급 **16:9 롱폼 본편 + 9:16 유튜브 쇼츠 + 16:9 썸네일 + 구글 어스 3D 급강하 컷**을 원스톱으로 재현하는 오픈소스 자동 제작 파이프라인입니다.

🌐 **인터랙티브 쇼케이스 웹페이지**: https://kingspledu.github.io/jeju-realestate-video-pipeline/

### 완성 마스터 영상 바로 다운로드 (GitHub Release v1.0.0)
- **최종 롱폼 마스터 (16:9 · 3분 52초 · 492MB)**: https://github.com/kingspledu/jeju-realestate-video-pipeline/releases/download/v1.0.0/0791_longform_final.mp4
- **홍보용 쇼츠 (9:16 · 60초 · 58MB)**: https://github.com/kingspledu/jeju-realestate-video-pipeline/releases/download/v1.0.0/0791_shorts.mp4
- **구글 어스 3D 급강하 단독 컷 (7초 · 3.7MB)**: https://github.com/kingspledu/jeju-realestate-video-pipeline/releases/download/v1.0.0/0791_earth_flyin.mp4
- **전체 릴리즈 페이지**: https://github.com/kingspledu/jeju-realestate-video-pipeline/releases/tag/v1.0.0

---

## 핵심 구현 기능 (End-to-End 8단계)

1. **원본 로우 클립 자동 검수 (`scripts/review_clips.py`)**: FFmpeg 메타데이터 분석, 4×3 컨택트 시트 생성, `faster-whisper` 한국어 대사 추출
2. **밸런스 유튜브 점프컷 (`scripts/analyze_jumpcuts.py`)**: 단어 단위 타임스탬프로 버벅임·말더듬·긴 공백·중복 설명 약 20~25% 자동 압축 + 자막·강조 팝업 자동 재싱크
3. **김소장님 10년 동안 초자연 뷰티 보정 (`scripts/test_face_retouch.py`)**: 주파수 분리(Frequency Separation) + 주름 밸리 리프팅 + 눈·안경테·머리카락 100% 선명도 보호 마스크
4. **구글 어스 3D 매물 급강하 컷 (`scripts/build_earth_flyin.py`)**: 제주도 전체 상공 → 3D 틸트 스피드램프 급강하 → 네온 토지 경계선 + 지역/평수 배지 + Whoosh/Chime SFX 합성 (`7초`, `1920×1080`)
5. **지번 100% 비공개 위성 땅 모양 카드**: 네이버 위성지도에서 지번·핀·도로명을 완전 제거하고 토지 경계 폴리곤만 시각화
6. **3-레이어 입체 오디오 믹싱 (`scripts/swap_adobe_audio.py`, `scripts/build_0791_master_v2.py`)**:
   - **Layer 1**: 어도비 팟캐스트(Adobe Podcast Enhance Speech v2) 스튜디오 보이스 (`-16 LUFS`)
   - **Layer 2**: 원본 촬영 현장음 미세 복원 앰비언스 (`highpass=180Hz, lowpass=4500Hz`, `-30 dB` 위상 동기 블렌딩)
   - **Layer 3**: 저작권 프리 앰비언트 BGM 자동 덕킹 + 구글 어스 SFX
7. **방송급 컬러 그레이딩 (`scripts/apply_color_grade.py`)**: S-커브 콘트라스트 + 제주 하늘/초록 식생 색감 보정 + 자연 피부톤 + 미세 샤프닝
8. **이중 자막 & 원스톱 파생 (`scripts/build_shorts.py`, `scripts/build_0791_suite.py`)**: 하단 검은 박스 말자막(`.ass`/`.srt`) + 중앙 초록 체크(`✅`) 핵심 강조 팝업 + 9:16 쇼츠 + 16:9 썸네일 동시 생성

---

## 디렉터리 구조

```text
jeju-realestate-video-pipeline/
├── docs/                           # GitHub Pages 공개 쇼케이스 웹페이지
│   ├── index.html                  # 인터랙티브 결과물·재현 가이드 웹페이지
│   └── media/                      # 검수 프리뷰, Before/After, 3D 구글어스 MP4
├── scripts/
│   ├── review_clips.py             # 로우 클립 스펙·컨택트 시트·Whisper 분석
│   ├── analyze_jumpcuts.py         # 단어 단위 타임스탬프 추출
│   ├── test_face_retouch.py        # 10년 동안 초자연 뷰티 Before/After 테스트
│   ├── build_earth_flyin.py        # 구글 어스 3D 급강하 + Whoosh/Chime SFX
│   ├── build_0791_master_v2.py     # 최종 마스터 롱폼 통합 렌더링 엔진
│   ├── build_0791_suite.py         # 롱폼 + 쇼츠 + 썸네일 원스톱 생성기
│   ├── build_shorts.py             # 유튜브 원본 → 9:16 쇼츠 변환기
│   ├── swap_adobe_audio.py         # 어도비 팟캐스트 보정 음성 무손실(-c:v copy) 교체
│   └── apply_color_grade.py        # 방송급 컬러 그레이딩 일괄 적용
├── templates/
│   ├── edit_plan.json              # 수정 가능한 편집 설계서 (자막·강조·B-roll)
│   ├── 0791_subtitles.srt          # 재싱크 완료된 표준 SRT 자막
│   └── memo_template.txt           # 매물 정보 입력 표준 양식
└── requirements.txt                # Python 의존성 목록
```

---

## 빠른 재현 방법 (Quickstart)

```bash
# 1. 저장소 클론 및 패키지 설치
git clone https://github.com/kingspledu/jeju-realestate-video-pipeline.git
cd jeju-realestate-video-pipeline
pip install -r requirements.txt

# 2. 입력 파일 준비
# ./input/main_clip.mp4       (오프닝 + 현장 설명 클립)
# ./input/drone_clip.mp4      (드론 항공 클립)
# ./assets/satellite_clean.png (지번 없는 위성지도 캡처)
# ./assets/0791_voice_enhanced_adobe.mp3 (어도비 팟캐스트 보정 음성)

# 3. 구글 어스 3D 급강하 컷 생성 (7초)
python scripts/build_earth_flyin.py

# 4. 최종 마스터 롱폼 생성 (점프컷 + 10년 동안 보정 + 3-레이어 오디오 + 컬러 그레이딩)
python scripts/build_0791_master_v2.py
```

---

## 개인정보 및 매물 보안 원칙
- 모든 공개 코드, 설정 파일, 위성 카드, 썸네일, 데모 미디어에서 **상세 지번 및 도로명은 100% 비공개 처리**되었습니다.
