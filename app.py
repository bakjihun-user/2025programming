import json
import os
import sqlite3
import textwrap
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional

import requests
import streamlit as st

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency at runtime
    OpenAI = None

try:
    from streamlit_ace import st_ace
except ImportError:  # pragma: no cover - optional dependency at runtime
    st_ace = None


APP_TITLE = "나만의 게임 만들기"
LOCAL_STORAGE_THRESHOLD = 2000  # bytes


def get_db_file() -> Path:
    """현재 작업 디렉토리를 기준으로 데이터베이스 파일 경로를 반환합니다.
    각 사용자가 자신의 폴더에서 실행하면 그 폴더에 데이터베이스가 생성됩니다.
    """
    return Path.cwd() / "game_blueprints.db"

GENRES = ["어드벤처", "퍼즐", "RPG", "시뮬레이션", "퀴즈", "캐주얼"]
MOODS = ["신나는", "평화로운", "어두운", "유쾌한", "감성적인"]
AGE_GROUPS = ["어린이", "청소년", "성인", "온가족"]
DIFFICULTIES = ["쉬움", "보통", "어려움"]
EXTRA_OPTIONS = ["배경음악", "캐릭터 커스터마이징", "아이템 상점", "업적 시스템", "멀티 엔딩"]
MECHANIC_OPTIONS = ["선택지", "랜덤 이벤트", "자원 수집", "전투", "스토리 진행", "퀘스트"]

DEFAULT_METADATA: Dict[str, object] = {
    "title": "",
    "genre": [GENRES[0]],
    "mood": MOODS[0],
    "age_range": AGE_GROUPS[-1],
    "difficulty": DIFFICULTIES[0],
    "extras": [],
    "mechanics": ["선택지", "랜덤 이벤트"],
    "story": "",
    "custom_logic": "",
}

FORM_DEFAULTS: Dict[str, object] = {
    "form_title": DEFAULT_METADATA["title"],
    "form_genre": DEFAULT_METADATA["genre"],
    "form_mood": DEFAULT_METADATA["mood"],
    "form_age_range": DEFAULT_METADATA["age_range"],
    "form_difficulty": DEFAULT_METADATA["difficulty"],
    "form_extras": DEFAULT_METADATA["extras"],
    "form_mechanics": DEFAULT_METADATA["mechanics"],
    "form_story": DEFAULT_METADATA["story"],
    "form_custom_logic": DEFAULT_METADATA["custom_logic"],
    "form_github_query": "streamlit game template",
}

METADATA_TO_FORM = {
    "title": "form_title",
    "genre": "form_genre",
    "mood": "form_mood",
    "age_range": "form_age_range",
    "difficulty": "form_difficulty",
    "extras": "form_extras",
    "mechanics": "form_mechanics",
    "story": "form_story",
    "custom_logic": "form_custom_logic",
}


def clone_default(value: object) -> object:
    if isinstance(value, (list, dict)):
        return deepcopy(value)
    return value


def init_session_state() -> None:
    defaults = {
        "guide_dismissed": False,
        "generated_code": "",
        "edited_code": "",
        "preview_code": "",
        "ai_suggestions": "",
        "saved_games": {},
        "storage_backend": "",
        "github_results": [],
        "metadata": {},
        "flash_message": "",
        "pending_form_update": None,
        "last_error": None,
        "last_error_code": "",
        "error_question": "",
        "error_ai_response": "",
    }
    defaults.update({key: clone_default(val) for key, val in FORM_DEFAULTS.items()})
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_workspace() -> None:
    st.session_state["generated_code"] = ""
    st.session_state["edited_code"] = ""
    st.session_state["preview_code"] = ""
    st.session_state["ai_suggestions"] = ""
    st.session_state["metadata"] = {}
    st.session_state["github_results"] = []
    st.session_state["pending_form_update"] = deepcopy(DEFAULT_METADATA)
    st.session_state["last_error"] = None
    st.session_state["last_error_code"] = ""
    st.session_state["error_question"] = ""
    st.session_state["error_ai_response"] = ""
    st.rerun()


def get_openai_client(api_key: str) -> Optional[OpenAI]:
    if not api_key:
        return None
    if OpenAI is None:
        st.warning(
            "OpenAI 라이브러리가 설치되어 있지 않아 인공지능 기능을 사용할 수 없습니다. "
            "터미널에서 `pip install openai` 명령으로 설치한 뒤 다시 시도해 주세요."
        )
        return None
    return OpenAI(api_key=api_key)


def call_openai_for_text(prompt: str, api_key: str) -> str:
    client = get_openai_client(api_key)
    if client is None:
        return ""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:  # pragma: no cover - network failure
        st.error(f"OpenAI 호출 중 오류가 발생했습니다: {exc}")
        return ""


def render_ai_user_guide(api_key: str) -> None:
    if st.session_state.get("guide_dismissed"):
        return

    base_prompt = textwrap.dedent(
        """
        당신은 초보자에게 Streamlit 기반 미니게임 제작 도구 사용법을 알려주는 조교입니다.
        다음 기능을 친근하게 설명해 주세요.
        1) 게임 아이디어 입력
        2) 코드 자동 생성 및 편집기 활용
        3) AI 추천 받기
        4) 저장 및 다시 불러오기
        설명은 4~5문장, 단계별 번호로 제시합니다.
        """
    )
    message = call_openai_for_text(base_prompt, api_key)
    if not message:
        message = textwrap.dedent(
            """
            1) 상단 입력폼에서 게임 제목, 장르, 분위기, 요소를 입력하세요.
            2) 생성된 코드는 편집기에서 바로 수정하고, 오른쪽 버튼으로 실행해봅니다.
            3) 아이디어가 필요하면 ‘AI 추천 받기’ 버튼을 눌러 추가 요소를 제안받습니다.
            4) 마음에 들면 저장 버튼을 눌러 다시 불러오거나 외부 배포용으로 내려받을 수 있습니다.
            """
        ).strip()

    with st.container(border=True):
        st.markdown("### 👋 처음 오셨군요! 사용 안내")
        st.write(message)
        if st.button("설명 숨기기", key="dismiss_guide"):
            st.session_state["guide_dismissed"] = True


def build_game_blueprint_with_ai(user_inputs: Dict[str, object], api_key: str) -> str:
    """AI를 사용하여 사용자 입력에 맞는 게임 코드를 생성합니다."""
    mechanics_text = ", ".join(user_inputs["mechanics"]) if isinstance(user_inputs["mechanics"], list) else str(user_inputs["mechanics"]) or "간단한 인터랙션"
    extras_text = ", ".join(user_inputs["extras"]) if isinstance(user_inputs["extras"], list) else str(user_inputs["extras"]) or "기본 요소"
    genre_text = ", ".join(user_inputs["genre"]) if isinstance(user_inputs["genre"], list) else str(user_inputs["genre"])
    custom_logic = str(user_inputs.get("custom_logic", "") or "").strip()
    
    prompt = textwrap.dedent(f"""
    당신은 Streamlit 기반 인터랙티브 게임을 만드는 전문 개발자입니다.
    사용자의 요구사항에 맞는 완전한 게임 코드를 Python으로 작성해주세요.
    
    게임 정보:
    - 제목: {user_inputs["title"]}
    - 장르: {genre_text}
    - 분위기: {user_inputs["mood"]}
    - 대상 연령: {user_inputs["age_range"]}
    - 난이도: {user_inputs["difficulty"]}
    - 주요 메커닉: {mechanics_text}
    - 꾸미기 요소: {extras_text}
    - 스토리: {user_inputs.get("story", "") or "플레이어의 상상력에 맡겨진 이야기입니다."}
    - 사용자 지정 코드: {custom_logic if custom_logic else "없음"}
    
    요구사항:
    1. import streamlit as st와 필요한 다른 라이브러리들을 포함하세요.
    2. 게임 제목과 메타데이터를 st.title과 st.caption으로 표시하세요.
    3. 선택한 메커닉({mechanics_text})을 모두 구현하세요.
    4. 꾸미기 요소({extras_text})가 있으면 그것도 포함하세요.
    5. 난이도({user_inputs["difficulty"]})에 맞는 게임플레이를 구현하세요.
    6. 스토리({user_inputs.get("story", "")})를 게임에 반영하세요.
    7. st.session_state를 사용하여 게임 상태를 관리하세요.
    8. 인터랙티브한 UI 요소(버튼, 선택지 등)를 사용하세요.
    9. 사용자 지정 코드가 있으면 적절한 위치에 통합하세요.
    10. 완전히 실행 가능한 Python 코드만 반환하세요. 설명이나 주석은 최소화하세요.
    
    코드는 반드시 실행 가능해야 하며, 게임의 재미와 완성도를 높이세요.
    """).strip()
    
    generated_code = call_openai_for_text(prompt, api_key)
    
    if generated_code:
        # 코드에서 마크다운 코드 블록 제거 (```python ... ```)
        if "```python" in generated_code:
            generated_code = generated_code.split("```python")[1].split("```")[0].strip()
        elif "```" in generated_code:
            generated_code = generated_code.split("```")[1].split("```")[0].strip()
        return generated_code
    
    # AI 생성 실패 시 기본 템플릿 반환
    return build_game_blueprint_fallback(user_inputs)


def build_game_blueprint_fallback(user_inputs: Dict[str, object]) -> str:
    """AI를 사용할 수 없을 때 기본 템플릿을 반환합니다."""
    mechanics_text = ", ".join(user_inputs["mechanics"]) if isinstance(user_inputs["mechanics"], list) else str(user_inputs["mechanics"]) or "간단한 인터랙션"
    extras_text = ", ".join(user_inputs["extras"]) if isinstance(user_inputs["extras"], list) else str(user_inputs["extras"]) or "기본 요소"
    genre_text = ", ".join(user_inputs["genre"]) if isinstance(user_inputs["genre"], list) else str(user_inputs["genre"])
    difficulty_logic = {
        "쉬움": "score += 1\n        st.success('차근차근 진행 중!')",
        "보통": "score += 2\n        st.info('좋은 선택이에요!')",
        "어려움": "score += 3\n        st.warning('고난도 선택! 점수가 크게 오릅니다.')",
    }[user_inputs["difficulty"]]
    custom_logic = str(user_inputs.get("custom_logic", "") or "").strip()
    custom_logic_block = (
        "\n" + textwrap.indent(custom_logic, "    ") + "\n"
        if custom_logic
        else "\n    # 🧩 추가 로직을 이곳에 작성하세요.\n"
    )
    custom_logic_display = json.dumps(custom_logic, ensure_ascii=False)

    template = f'''import random
import streamlit as st

st.title("{user_inputs["title"]}")
st.caption("장르: {genre_text} · 분위기: {user_inputs["mood"]} · 대상 연령: {user_inputs["age_range"]}")

CUSTOM_LOGIC_DESCRIPTION = {custom_logic_display}

if "score" not in st.session_state:
    st.session_state.score = 0

st.markdown(\"\"\"
### 기본 설정
- 주요 메커닉: {mechanics_text}
- 꾸미기 옵션: {extras_text}
\"\"\")

st.write("스토리 프롬프트")
st.info(\"\"\"{user_inputs["story"]}\"\"\")

choice = st.radio(
    "어떤 행동을 할까요?",
    options=[
        "모험을 시작한다",
        "잠시 쉬어간다",
        "아이템을 모은다",
        "동료와 협력한다",
    ],
)

if st.button("결정!"):
    if choice == "모험을 시작한다":
        st.session_state.score += random.randint(2, 5)
        st.success("모험을 떠나 성공적으로 진행했어요!")
    elif choice == "잠시 쉬어간다":
        st.session_state.score += 1
        st.info("체력을 회복했어요.")
    elif choice == "아이템을 모은다":
        st.session_state.score += random.randint(1, 3)
        st.info("새로운 아이템을 발견했어요!")
    else:
        st.session_state.score += random.randint(2, 4)
        st.success("동료와의 협력으로 큰 도움이 되었어요!")

    {difficulty_logic}

{custom_logic_block}

st.metric("현재 점수", st.session_state.score)

if CUSTOM_LOGIC_DESCRIPTION.strip():
    st.divider()
    st.markdown("#### 사용자 정의 명령 미리보기")
    st.code(CUSTOM_LOGIC_DESCRIPTION, language="python")
'''
    return template


def build_game_blueprint(user_inputs: Dict[str, object], api_key: str = "") -> str:
    """게임 코드를 생성합니다. API 키가 있으면 AI를 사용하고, 없으면 기본 템플릿을 사용합니다."""
    if api_key:
        return build_game_blueprint_with_ai(user_inputs, api_key)
    else:
        return build_game_blueprint_fallback(user_inputs)


def save_locally(game_id: str, payload: Dict[str, object]) -> None:
    st.session_state["saved_games"][game_id] = payload
    st.session_state["storage_backend"] = "session"


def ensure_db() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_file())
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS games (
            id TEXT PRIMARY KEY,
            title TEXT,
            metadata TEXT,
            code TEXT
        )
        """
    )
    return conn


def save_to_db(game_id: str, payload: Dict[str, object]) -> None:
    conn = ensure_db()
    with conn:
        conn.execute(
            """
            INSERT INTO games (id, title, metadata, code)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                metadata = excluded.metadata,
                code = excluded.code
            """,
            (
                game_id,
                payload["title"],
                json.dumps(payload["metadata"], ensure_ascii=False),
                payload["code"],
            ),
        )
    conn.close()
    st.session_state["storage_backend"] = "database"


def store_game(game_id: str, payload: Dict[str, object]) -> None:
    serialized = json.dumps(payload, ensure_ascii=False)
    size_bytes = len(serialized.encode("utf-8"))
    if size_bytes <= LOCAL_STORAGE_THRESHOLD:
        save_locally(game_id, payload)
    else:
        save_to_db(game_id, payload)


def load_saved_games() -> Dict[str, Dict[str, object]]:
    games = dict(st.session_state.get("saved_games", {}))
    db_file = get_db_file()
    if db_file.exists():
        conn = ensure_db()
        rows = conn.execute("SELECT id, title, metadata, code FROM games").fetchall()
        conn.close()
        for game_id, title, metadata, code in rows:
            games[game_id] = {
                "title": title,
                "metadata": json.loads(metadata),
                "code": code,
            }
    return games


def suggest_game_enhancements(prompt: str, api_key: str) -> str:
    system_prompt = textwrap.dedent(
        """
        당신은 초보자를 도와 게임을 더 재미있게 개선해 주는 어시스턴트입니다.
        3개의 아이디어를 번호로 제시하고, 각각 어떤 효과가 있는지 설명하세요.
        각 추천은 한 줄로 간결하게 작성하되, 구체적인 구현 방법을 포함하세요.
        """
    )
    final_prompt = f"{system_prompt}\n현재 게임 설정:\n{prompt}"
    response = call_openai_for_text(final_prompt, api_key)
    if response:
        return response

    return textwrap.dedent(
        """
        1) 선택지에 '깜짝 이벤트'를 추가해 무작위로 점수가 크게 오르거나 내리도록 해 보세요.
        2) 게임 종료 조건을 만들어 특정 점수에 도달하면 축하 메시지와 함께 엔딩을 보여주세요.
        3) 꾸미기 요소로 배경 색상을 바꾸는 옵션을 넣으면 분위기를 다양하게 연출할 수 있습니다.
        """
    ).strip()


def apply_suggestion_to_code(suggestion: str, current_code: str, api_key: str) -> str:
    """AI 추천 내용을 현재 코드에 적용하여 수정된 코드를 반환합니다."""
    metadata = st.session_state.get("metadata", {})
    genre_value = metadata.get('genre', '')
    genre_text = ", ".join(genre_value) if isinstance(genre_value, list) else str(genre_value)
    game_info = textwrap.dedent(f"""
    게임 정보:
    - 제목: {metadata.get('title', '')}
    - 장르: {genre_text}
    - 분위기: {metadata.get('mood', '')}
    - 난이도: {metadata.get('difficulty', '')}
    - 메커닉: {', '.join(metadata.get('mechanics', [])) if isinstance(metadata.get('mechanics', []), list) else str(metadata.get('mechanics', ''))}
    """).strip()
    
    prompt = textwrap.dedent(f"""
    당신은 Streamlit 게임 코드를 개선하는 전문가입니다.
    다음 추천 사항을 현재 코드에 적용하여 수정된 완전한 코드를 작성해주세요.
    
    {game_info}
    
    적용할 추천 사항:
    {suggestion}
    
    현재 코드:
    ```python
    {current_code}
    ```
    
    요구사항:
    1. 추천 사항을 반영하여 코드를 개선하세요.
    2. 기존 코드의 기능은 모두 유지하세요.
    3. 추천 사항을 자연스럽게 통합하세요.
    4. 완전히 실행 가능한 Python 코드만 반환하세요.
    5. 코드 블록 마커(```python, ```) 없이 순수한 Python 코드만 반환하세요.
    6. import 문과 기존 로직을 모두 포함하세요.
    
    수정된 코드:
    """).strip()
    
    modified_code = call_openai_for_text(prompt, api_key)
    
    if modified_code:
        # 코드에서 마크다운 코드 블록 제거
        if "```python" in modified_code:
            modified_code = modified_code.split("```python")[1].split("```")[0].strip()
        elif "```" in modified_code:
            modified_code = modified_code.split("```")[1].split("```")[0].strip()
        return modified_code
    
    return current_code  # AI 수정 실패 시 원본 코드 반환


def parse_suggestions(suggestions_text: str) -> List[str]:
    """추천 텍스트를 개별 추천 항목으로 파싱합니다."""
    import re
    lines = suggestions_text.strip().split('\n')
    suggestions = []
    current_suggestion = ""
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # 번호로 시작하는 패턴 찾기 (1), 2), 1., 2. 등)
        pattern = r'^(\d+)[\)\.]\s*(.+)'
        match = re.match(pattern, line)
        
        if match:
            # 새로운 추천 항목 시작
            if current_suggestion:
                suggestions.append(current_suggestion.strip())
            # 번호 제거하고 내용만 저장
            current_suggestion = match.group(2).strip()
        else:
            # 이전 추천의 연속 (설명이 여러 줄인 경우)
            if current_suggestion:
                current_suggestion += " " + line
            else:
                # 번호 없이 시작하는 경우
                current_suggestion = line
    
    if current_suggestion:
        suggestions.append(current_suggestion.strip())
    
    # 파싱 결과가 없으면 원본 텍스트를 그대로 반환
    return suggestions if suggestions else [suggestions_text]


def fetch_github_templates(query: str, token: str = "") -> List[Dict[str, str]]:
    url = "https://api.github.com/search/repositories"
    params = {"q": query, "sort": "stars", "order": "desc", "per_page": 5}
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        data = response.json()
        return [
            {
                "name": item["full_name"],
                "description": item.get("description") or "",
                "url": item["html_url"],
                "stars": item.get("stargazers_count", 0),
            }
            for item in data.get("items", [])
        ]
    except requests.RequestException as exc:
        st.error(f"GitHub API 호출 실패: {exc}")
        return []


def render_code_editor(initial_code: str) -> str:
    if st_ace:
        return st_ace(
            value=initial_code,
            language="python",
            theme="clouds",
            key="ace_editor",
            height=400,
            font_size=16,
            show_gutter=True,
            show_print_margin=False,
        )
    st.info("`streamlit-ace`가 설치되어 있지 않아 기본 텍스트 영역을 사용합니다.")
    return st.text_area("코드 편집기", initial_code, height=400, key="textarea_editor")


def fix_code_with_ai(error_message: str, broken_code: str, api_key: str) -> str:
    """AI를 사용하여 오류가 발생한 코드를 수정합니다."""
    import traceback
    
    prompt = textwrap.dedent(f"""
    당신은 Python 코드 디버깅 전문가입니다. 다음 코드에서 발생한 오류를 수정해주세요.
    
    오류 메시지:
    {error_message}
    
    오류가 발생한 코드:
    ```python
    {broken_code}
    ```
    
    요구사항:
    1. 오류를 완전히 수정한 실행 가능한 Python 코드를 반환하세요.
    2. 코드의 원래 기능과 의도를 유지하면서 오류만 수정하세요.
    3. Streamlit 기반 게임 코드이므로 st.session_state, st.title, st.button 등의 Streamlit 기능을 올바르게 사용하세요.
    4. 완전한 Python 코드만 반환하세요. 설명이나 주석은 최소화하세요.
    5. 코드 블록 마커(```python, ```) 없이 순수한 Python 코드만 반환하세요.
    
    수정된 코드:
    """).strip()
    
    fixed_code = call_openai_for_text(prompt, api_key)
    
    if fixed_code:
        # 코드에서 마크다운 코드 블록 제거
        if "```python" in fixed_code:
            fixed_code = fixed_code.split("```python")[1].split("```")[0].strip()
        elif "```" in fixed_code:
            fixed_code = fixed_code.split("```")[1].split("```")[0].strip()
        return fixed_code
    
    return broken_code  # AI 수정 실패 시 원본 코드 반환


def ask_ai_about_error(user_question: str, error_message: str, broken_code: str, api_key: str) -> str:
    """사용자의 질문에 대해 AI가 오류와 코드를 참고하여 답변합니다."""
    prompt = textwrap.dedent(f"""
    당신은 Python 코드 디버깅을 도와주는 친절한 조교입니다.
    사용자가 오류에 대해 질문했으니, 오류 메시지와 코드를 참고하여 친절하고 자세하게 답변해주세요.
    
    사용자 질문:
    {user_question}
    
    오류 메시지:
    {error_message}
    
    오류가 발생한 코드:
    ```python
    {broken_code}
    ```
    
    답변 요구사항:
    1. 사용자의 질문에 직접적으로 답변하세요.
    2. 오류의 원인을 명확하게 설명하세요.
    3. 가능하다면 해결 방법을 단계별로 제시하세요.
    4. 친절하고 이해하기 쉬운 언어를 사용하세요.
    5. 코드 예시가 필요하면 간단한 예시를 포함하세요.
    6. Streamlit 관련 오류라면 Streamlit의 특성을 고려하여 설명하세요.
    
    답변:
    """).strip()
    
    response = call_openai_for_text(prompt, api_key)
    return response if response else "죄송합니다. 답변을 생성하지 못했습니다. 다시 시도해주세요."


def run_game_preview(code: str) -> None:
    preview_container = st.container(border=True)
    with preview_container:
        st.markdown("### 🕹️ 게임 미리보기")
        global_namespace = {"st": st, "random": __import__("random")}
        local_namespace: Dict[str, object] = {}
        try:
            exec(code, global_namespace, local_namespace)
            # 성공적으로 실행되면 오류 정보 초기화
            st.session_state["last_error"] = None
            st.session_state["last_error_code"] = ""
        except Exception as exc:
            import traceback
            error_message = str(exc)
            error_traceback = traceback.format_exc()
            full_error = f"{error_message}\n\n상세 정보:\n{error_traceback}"
            
            st.error(f"코드 실행 중 오류가 발생했습니다: {error_message}")
            st.code(error_traceback, language="python")
            
            # 오류 정보 저장
            st.session_state["last_error"] = full_error
            st.session_state["last_error_code"] = code


def apply_pending_form_update() -> None:
    pending = st.session_state.get("pending_form_update")
    if pending is None:
        return
    for meta_key, form_key in METADATA_TO_FORM.items():
        if meta_key in pending:
            st.session_state[form_key] = clone_default(pending[meta_key])
    st.session_state["pending_form_update"] = None


def schedule_form_update(metadata: Dict[str, object]) -> None:
    st.session_state["pending_form_update"] = deepcopy(metadata)
    st.rerun()


def main() -> None:
    init_session_state()
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    st.title(APP_TITLE)
    st.caption("남녀노소 누구나 Streamlit으로 나만의 인터랙티브 게임을 자동 생성해보세요.")

    if st.session_state.get("flash_message"):
        st.success(st.session_state["flash_message"])
        st.session_state["flash_message"] = ""

    # API 키 읽기: 배포자가 설정한 키를 모든 사용자가 공유 사용
    # 우선순위: 환경 변수 > secrets.toml > 사용자 입력(세션 상태)
    
    # 1. 환경 변수에서 읽기 (가장 우선)
    openai_api_key = os.getenv("OPENAI_API_KEY", "")
    github_token = os.getenv("GITHUB_TOKEN", "")
    
    # 2. secrets.toml에서 읽기 (환경 변수가 없을 때)
    if not openai_api_key:
        try:
            if hasattr(st, "secrets"):
                try:
                    openai_api_key = st.secrets.get("openai", {}).get("api_key", "")
                except (KeyError, TypeError, AttributeError):
                    pass
        except (AttributeError, FileNotFoundError):
            pass
    
    if not github_token:
        try:
            if hasattr(st, "secrets"):
                try:
                    github_token = st.secrets.get("github", {}).get("token", "")
                except (KeyError, TypeError, AttributeError):
                    pass
        except (AttributeError, FileNotFoundError):
            pass
    
    # 3. 세션 상태에서 읽기 (사용자가 개별적으로 입력한 경우, 선택사항)
    if "openai_api_key" not in st.session_state:
        st.session_state["openai_api_key"] = ""
    if "github_token" not in st.session_state:
        st.session_state["github_token"] = ""
    
    # 사용자가 입력한 키가 있으면 우선 사용 (개인 키 사용 시)
    if st.session_state["openai_api_key"]:
        openai_api_key = st.session_state["openai_api_key"]
    if st.session_state["github_token"]:
        github_token = st.session_state["github_token"]
    
    # 사이드바에 API 키 상태 및 개인 키 입력 옵션 표시
    with st.sidebar:
        st.header("🔑 API 설정")
        
        # 배포자가 설정한 키가 있는지 확인
        has_shared_openai = bool(os.getenv("OPENAI_API_KEY") or (hasattr(st, "secrets") and st.secrets.get("openai", {}).get("api_key", "")))
        has_shared_github = bool(os.getenv("GITHUB_TOKEN") or (hasattr(st, "secrets") and st.secrets.get("github", {}).get("token", "")))
        
        if has_shared_openai or has_shared_github:
            st.success("✅ 배포자가 설정한 API 키가 활성화되어 있습니다")
            if has_shared_openai:
                st.caption("🤖 OpenAI API: 공유 키 사용 중")
            if has_shared_github:
                st.caption("🐙 GitHub API: 공유 토큰 사용 중")
        else:
            st.info("💡 배포자가 API 키를 설정하지 않았습니다")
        
        # 사용자가 개인 키를 사용하고 싶을 때를 위한 옵션
        with st.expander("🔐 개인 API 키 사용 (선택사항)"):
            st.caption("공유 키 대신 자신의 API 키를 사용하려면 입력하세요.")
            
            openai_input = st.text_input(
                "OpenAI API Key (개인)",
                value=st.session_state["openai_api_key"],
                type="password",
                help="개인 API 키를 입력하면 공유 키 대신 사용됩니다.",
                key="openai_api_key_input",
            )
            if openai_input:
                st.session_state["openai_api_key"] = openai_input
                openai_api_key = openai_input
            elif openai_input == "" and st.session_state["openai_api_key"]:
                st.session_state["openai_api_key"] = ""
                # 개인 키를 지우면 공유 키로 돌아감
                openai_api_key = os.getenv("OPENAI_API_KEY", "")
                if not openai_api_key and hasattr(st, "secrets"):
                    try:
                        openai_api_key = st.secrets.get("openai", {}).get("api_key", "")
                    except:
                        pass
            
            github_input = st.text_input(
                "GitHub Token (개인, 선택사항)",
                value=st.session_state["github_token"],
                type="password",
                help="개인 GitHub 토큰을 입력하면 공유 토큰 대신 사용됩니다.",
                key="github_token_input",
            )
            if github_input:
                st.session_state["github_token"] = github_input
                github_token = github_input
            elif github_input == "" and st.session_state["github_token"]:
                st.session_state["github_token"] = ""
                # 개인 토큰을 지우면 공유 토큰으로 돌아감
                github_token = os.getenv("GITHUB_TOKEN", "")
                if not github_token and hasattr(st, "secrets"):
                    try:
                        github_token = st.secrets.get("github", {}).get("token", "")
                    except:
                        pass

    render_ai_user_guide(openai_api_key)

    apply_pending_form_update()

    with st.form("game_form"):
        st.subheader("1. 게임 기본 정보 입력")
        col1, col2 = st.columns(2)
        with col1:
            title = st.text_input(
                "게임 제목",
                placeholder="예) 드래곤 키우기 대모험",
                key="form_title",
            )
            genre = st.multiselect(
                "게임 장르",
                GENRES,
                key="form_genre",
                help="여러 장르를 선택할 수 있습니다.",
            )
            mood = st.selectbox(
                "분위기",
                MOODS,
                key="form_mood",
            )
        with col2:
            age_range = st.select_slider(
                "추천 난이도 연령",
                options=AGE_GROUPS,
                key="form_age_range",
            )
            difficulty = st.radio(
                "게임 난이도",
                DIFFICULTIES,
                horizontal=True,
                key="form_difficulty",
            )
            extras = st.multiselect(
                "꾸미기 요소",
                EXTRA_OPTIONS,
                key="form_extras",
            )

        mechanics = st.multiselect(
            "원하는 메커닉",
            MECHANIC_OPTIONS,
            key="form_mechanics",
        )
        story = st.text_area(
            "게임 스토리 프롬프트",
            placeholder="예) 플레이어는 용의 알을 돌보며 다양한 선택을 통해 성장 시킵니다...",
            height=150,
            key="form_story",
        )
        custom_logic_input = st.text_area(
            "사용자 지정 코드 명령 (옵션)",
            value=st.session_state.get("form_custom_logic", ""),
            height=150,
            help="게임을 더 세밀하게 제어하고 싶다면 여기에 Python 코드를 작성하세요. `choice`, `st.session_state`, `score` 등을 활용할 수 있습니다.",
            key="form_custom_logic",
        )

        submitted = st.form_submit_button("게임 코드 생성하기")

    if submitted:
        if not title:
            st.error("게임 제목을 입력해 주세요.")
        else:
            metadata = {
                "title": title,
                "genre": list(genre) if genre else [GENRES[0]],
                "mood": mood,
                "age_range": age_range,
                "difficulty": difficulty,
                "mechanics": list(mechanics),
                "extras": list(extras),
                "story": story or "플레이어의 상상력에 맡겨진 이야기입니다.",
                "custom_logic": custom_logic_input,
            }
            with st.spinner("AI가 게임 코드를 생성하는 중..."):
                code = build_game_blueprint(metadata, openai_api_key)
            st.session_state["generated_code"] = code
            st.session_state["edited_code"] = code
            st.session_state["metadata"] = metadata
            st.session_state["preview_code"] = ""
            if openai_api_key:
                st.success("AI가 게임 코드를 생성했습니다! 아래 편집기에서 확인해 주세요.")
            else:
                st.info("기본 템플릿으로 게임 코드가 생성되었습니다. 더 다양한 게임을 만들려면 사이드바에서 OpenAI API 키를 입력하세요.")

    if st.session_state.get("edited_code"):
        st.subheader("2. 코드 확인 및 편집")
        edited_code = render_code_editor(st.session_state["edited_code"])
        st.session_state["edited_code"] = edited_code

        col1, col2, col3, col4 = st.columns([1, 1, 1, 1])

        with col1:
            if st.button("🕹️ 게임 미리보기 실행"):
                st.session_state["preview_code"] = edited_code
        with col2:
            game_id = (
                st.session_state.get("form_title")
                or st.session_state.get("metadata", {}).get("title", "나만의 게임")
            )
            if st.button("💾 게임 저장"):
                payload = {
                    "title": st.session_state.get("metadata", {}).get("title", game_id),
                    "metadata": st.session_state.get("metadata", {}),
                    "code": edited_code,
                }
                store_game(game_id, payload)
                st.success("게임이 저장되었습니다!")
        with col3:
            st.download_button(
                label="📥 코드 다운로드 (.py)",
                data=edited_code,
                file_name=f"{game_id or 'streamlit_game'}.py",
                mime="text/x-python",
            )
        with col4:
            if st.button("🆕 새 게임 초기화"):
                reset_workspace()

    if st.session_state.get("preview_code"):
        run_game_preview(st.session_state["preview_code"])
        
        # 오류가 발생했고 API 키가 있으면 AI 수정 버튼 표시
        if st.session_state.get("last_error") and openai_api_key:
            st.markdown("---")
            with st.container(border=True):
                st.markdown("### 🔧 AI 오류 수정")
                st.warning("게임 실행 중 오류가 발생했습니다. AI가 자동으로 수정해드릴까요?")
                
                col1, col2 = st.columns([1, 3])
                with col1:
                    if st.button("🤖 AI에게 오류 수정 요청", type="primary"):
                        with st.spinner("AI가 오류를 분석하고 코드를 수정하는 중..."):
                            fixed_code = fix_code_with_ai(
                                st.session_state["last_error"],
                                st.session_state["last_error_code"],
                                openai_api_key
                            )
                            if fixed_code and fixed_code != st.session_state["last_error_code"]:
                                st.session_state["edited_code"] = fixed_code
                                st.session_state["preview_code"] = fixed_code
                                st.session_state["last_error"] = None
                                st.session_state["last_error_code"] = ""
                                st.session_state["error_question"] = ""
                                st.session_state["error_ai_response"] = ""
                                st.success("✅ AI가 코드를 수정했습니다! 수정된 코드가 편집기에 반영되었습니다.")
                                st.rerun()
                            else:
                                st.error("AI가 코드를 수정하지 못했습니다. 수동으로 확인해주세요.")
                with col2:
                    st.caption("💡 AI가 오류 메시지를 분석하여 코드를 자동으로 수정합니다.")
            
            # 사용자 직접 질문 섹션
            st.markdown("---")
            with st.container(border=True):
                st.markdown("### 💬 오류에 대해 AI에게 직접 질문하기")
                st.caption("오류가 무엇인지, 어떻게 고쳐야 하는지 AI에게 직접 물어보세요.")
                
                user_question = st.text_area(
                    "질문을 입력하세요",
                    value=st.session_state.get("error_question", ""),
                    placeholder="예) 이 오류는 왜 발생했나요? / 이 코드를 어떻게 수정해야 하나요? / 변수명이 잘못된 것 같은데 확인해주세요.",
                    height=100,
                    key="error_question_input",
                    help="오류에 대한 질문을 자유롭게 입력하세요. AI가 코드와 오류 메시지를 참고하여 답변해드립니다."
                )
                
                col1, col2 = st.columns([1, 4])
                with col1:
                    if st.button("📤 질문 보내기", type="primary"):
                        if user_question.strip():
                            st.session_state["error_question"] = user_question.strip()
                            with st.spinner("AI가 질문을 분석하고 답변하는 중..."):
                                response = ask_ai_about_error(
                                    user_question.strip(),
                                    st.session_state["last_error"],
                                    st.session_state["last_error_code"],
                                    openai_api_key
                                )
                                if response:
                                    st.session_state["error_ai_response"] = response
                                    st.rerun()
                                else:
                                    st.error("AI 응답을 받지 못했습니다. 다시 시도해주세요.")
                        else:
                            st.warning("질문을 입력해주세요.")
                
                # AI 응답 표시
                if st.session_state.get("error_ai_response"):
                    st.markdown("---")
                    st.markdown("#### 🤖 AI 답변")
                    st.info(st.session_state["error_ai_response"])
                    if st.button("답변 지우기", key="clear_error_response"):
                        st.session_state["error_ai_response"] = ""
                        st.rerun()
                        
        elif st.session_state.get("last_error") and not openai_api_key:
            st.info("💡 오류를 자동으로 수정하거나 질문하려면 사이드바에서 OpenAI API 키를 입력하세요.")

    st.subheader("3. AI와 함께 게임 다듬기")
    if st.button("AI 추천 받기"):
        if not st.session_state.get("edited_code"):
            st.warning("먼저 게임 코드를 생성해주세요.")
        else:
            genre_value = st.session_state.get('metadata', {}).get('genre', '')
            genre_text = ", ".join(genre_value) if isinstance(genre_value, list) else str(genre_value)
            description = textwrap.dedent(
                f"""
                제목: {st.session_state.get('metadata', {}).get('title', '')}
                장르: {genre_text}
                분위기: {st.session_state.get('metadata', {}).get('mood', '')}
                난이도: {st.session_state.get('metadata', {}).get('difficulty', '')}
                메커닉: {', '.join(st.session_state.get('metadata', {}).get('mechanics', []))}
                스토리: {st.session_state.get('metadata', {}).get('story', '')}
                사용자 지정 코드: {st.session_state.get('metadata', {}).get('custom_logic', '').strip()}
                """
            ).strip()
            with st.spinner("AI가 게임 개선 아이디어를 생성하는 중..."):
                st.session_state["ai_suggestions"] = suggest_game_enhancements(
                    description,
                    openai_api_key,
                )

    if st.session_state.get("ai_suggestions"):
        suggestions_text = st.session_state["ai_suggestions"]
        suggestions_list = parse_suggestions(suggestions_text)
        
        with st.container(border=True):
            st.markdown("### 💡 AI 추천 아이디어")
            
            if not openai_api_key:
                st.warning("추천을 코드에 적용하려면 사이드바에서 OpenAI API 키를 입력하세요.")
            
            for idx, suggestion in enumerate(suggestions_list, 1):
                with st.container():
                    col1, col2 = st.columns([4, 1])
                    with col1:
                        st.markdown(f"**{idx}. {suggestion}**")
                    with col2:
                        if openai_api_key and st.session_state.get("edited_code"):
                            button_key = f"apply_suggestion_{idx}"
                            if st.button("✨ 적용하기", key=button_key, type="secondary"):
                                with st.spinner(f"추천 '{suggestion[:30]}...' 을(를) 코드에 적용하는 중..."):
                                    current_code = st.session_state.get("edited_code", "")
                                    if current_code:
                                        modified_code = apply_suggestion_to_code(
                                            suggestion,
                                            current_code,
                                            openai_api_key
                                        )
                                        if modified_code and modified_code != current_code:
                                            st.session_state["edited_code"] = modified_code
                                            st.session_state["preview_code"] = ""
                                            st.success(f"✅ 추천이 코드에 적용되었습니다! 편집기에서 확인해주세요.")
                                            st.rerun()
                                        else:
                                            st.error("코드 적용에 실패했습니다. 다시 시도해주세요.")
                                    else:
                                        st.warning("적용할 코드가 없습니다. 먼저 게임 코드를 생성해주세요.")
                        else:
                            st.caption("코드 필요")
            
            # 전체 추천 텍스트도 표시
            with st.expander("📋 전체 추천 내용 보기"):
                st.text(suggestions_text)

    st.subheader("4. GitHub에서 영감 얻기")
    with st.expander("게임 제작 템플릿 검색"):
        github_query = st.text_input(
            "검색어",
            value=st.session_state.get("form_github_query", "streamlit game template"),
            key="form_github_query",
        )
        if st.button("GitHub 검색 실행"):
            st.session_state["github_results"] = fetch_github_templates(
                github_query,
                github_token,
            )
        for repo in st.session_state.get("github_results", []):
            st.markdown(
                f"- [{repo['name']}]({repo['url']}) ⭐ {repo['stars']}<br/>{repo['description']}",
                unsafe_allow_html=True,
            )

    st.subheader("5. 저장된 게임 불러오기")
    saved_games = load_saved_games()
    if not saved_games:
        st.write("아직 저장된 게임이 없습니다.")
    else:
        selected_game = st.selectbox(
            "불러올 게임을 선택하세요",
            options=list(saved_games.keys()),
        )
        if st.button("선택한 게임 불러오기"):
            data = saved_games[selected_game]
            st.session_state["metadata"] = data["metadata"]
            st.session_state["edited_code"] = data["code"]
            st.session_state["preview_code"] = data["code"]
            st.session_state["flash_message"] = f"'{data['title']}' 게임이 불러와졌습니다!"
            schedule_form_update(data["metadata"])

    st.markdown("---")
    st.caption(
        "※ 이 웹앱은 교육용 예시입니다. OpenAI 및 GitHub API 사용 시 개인 키를 안전하게 관리하세요."
    )


if __name__ == "__main__":
    main()

