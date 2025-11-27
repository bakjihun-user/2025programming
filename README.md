# 2025프로그래밍 기말 프로젝트

## 나만의 게임 만들기

Streamlit을 활용한 인터랙티브 게임 자동 생성 웹 애플리케이션입니다.

## 주요 기능

- 🤖 AI 기반 게임 코드 자동 생성
- 🎮 실시간 게임 미리보기
- 💾 게임 저장 및 불러오기
- 🔧 AI 오류 수정 및 개선 제안
- 📥 생성된 게임 코드 다운로드
- 🌐 GitHub 템플릿 검색

## 설치 방법

```bash
pip install -r requirements.txt
```

## 실행 방법

```bash
streamlit run app.py
```

## 필요한 환경 변수 (선택사항)

- `OPENAI_API_KEY`: OpenAI API 키 (AI 기능 사용 시)
- `GITHUB_TOKEN`: GitHub 토큰 (GitHub 검색 기능 사용 시)

또는 `.streamlit/secrets.toml` 파일에 설정할 수 있습니다:

```toml
[openai]
api_key = "your-api-key"

[github]
token = "your-github-token"
```

## 프로젝트 구조

```
.
├── app.py                 # 메인 애플리케이션 파일
├── requirements.txt       # Python 패키지 의존성
├── game_blueprints.db    # 게임 데이터베이스 (로컬 저장소)
└── README.md             # 프로젝트 설명서
```

## 기술 스택

- **Streamlit**: 웹 애플리케이션 프레임워크
- **OpenAI API**: 게임 코드 생성 및 개선
- **SQLite**: 로컬 데이터베이스 저장
- **Python 3.x**: 프로그래밍 언어

## 사용 방법

1. 게임 기본 정보 입력 (제목, 장르, 분위기 등)
2. 게임 코드 생성
3. 코드 편집 및 미리보기
4. AI 추천을 받아 게임 개선
5. 게임 저장 및 다운로드

## 라이선스

교육용 프로젝트입니다.

