import os
import io
import json
import base64
import urllib.request
import urllib.error
from PIL import Image
import streamlit as st

# ==========================================
# 1. PAGE SETUP & API KEY
# ==========================================
st.set_page_config(
    page_title="RootTrace Bharat | Class 1–12 AI Study Coach",
    page_icon="📘",
    layout="wide"
)

# Agar ek model busy (503) ho toh khud agle model par switch ho jayega
GEMINI_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite"
]

def get_api_key() -> str:
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
        if key:
            return key.strip()
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()

# ==========================================
# 2. SESSION MEMORY (PER VISITOR)
# ==========================================
if "profile" not in st.session_state:
    st.session_state.profile = {
        "name": "Student",
        "grade": 10,
        "board": "CBSE",
        "medium": "English",
        "wb_semester": "Sem-3 (MCQ)",
        "energy": 8,
        "frustration": 0,
        "consecutive_errors": 0,
        "mistake_dna": []
    }

if "messages" not in st.session_state:
    st.session_state.messages = []

if "chat_log" not in st.session_state:
    st.session_state.chat_log = []

profile = st.session_state.profile

# ==========================================
# 3. CLASS-TIER & BOARD-RULE ENGINE
# ==========================================
def get_tier_rules(grade: int) -> str:
    if grade <= 5:
        return (
            f"TIER 1 (Class {grade} Foundation): Warm, playful storyteller. Use simple Indian daily-life examples "
            "(rotis, cricket runs, coins). Keep replies short, encouraging, and zero exam fear."
        )
    elif grade <= 8:
        return (
            f"TIER 2 (Class {grade} Bridge Builder): Fix core Math, Science, and Grammar foundations using "
            "Root-Gap Tracing and fun 'Spot the Glitch' logic puzzles."
        )
    else:
        return (
            f"TIER 3 (Class {grade} Board Warrior): Crisp, strategic, exam-focused coach. "
            "Protect step-marking, emphasize neat units/diagrams, and train board-exam speed."
        )

def get_board_rules(p: dict) -> str:
    board = p["board"]
    medium = p["medium"]
    if board == "CBSE":
        return (
            "BOARD [CBSE]: Strictly follow NCERT. Focus on 50% Competency-Based patterns "
            "(Case Studies, Assertion-Reason 'BECAUSE' check). Enforce 4-step numericals: "
            "Given -> Formula -> Substitution -> Final Answer with SI Unit."
        )
    elif board in ["ICSE", "ISC"]:
        return (
            f"BOARD [{board}]: Enforce exact textbook keywords and precise definitions. "
            "Train compulsory Section A accuracy and smart multi-part selection in Section B."
        )
    elif board == "WBBSE":
        return (
            f"BOARD [WBBSE Madhyamik - {medium}]: Align with Parshad textbook definitions, "
            "labeled diagrams, and crisp 1/2/3/5-mark answers. Use bilingual clarity if helpful."
        )
    elif board == "WBCHSE":
        return (
            f"BOARD [WBCHSE HS - {p['wb_semester']} | {medium}]: "
            "For Sem-1/3 (MCQ), drill analytical speed and option elimination for 75-min papers. "
            "For Sem-2/4 (Descriptive), drill structured 2/3/5-mark SAQ/DQ writing."
        )
    return "BOARD [General]: Focus on deep understanding and neat exam answers."

def detect_mode(p: dict, text: str, has_image: bool) -> str:
    t = text.lower()
    if any(w in t for w in ["check", "grade", "evaluate", "marks", "correct my", "mistake"]):
        return "EXAMINER_LENS"
    if any(w in t for w in ["panic", "scared", "tired", "give up", "too much", "bhoy", "exam tomorrow", "darr"]):
        p["frustration"] = min(10, p["frustration"] + 3)
        p["energy"] = max(1, p["energy"] - 2)
        return "MICRO_SPRINT"
    if any(w in t for w in ["understand", "i get it", "quiz", "test me", "glitch", "mcq", "samajh aa gaya"]):
        p["frustration"] = max(0, p["frustration"] - 2)
        p["consecutive_errors"] = 0
        return "GLITCH_HUNTER"
    if any(w in t for w in ["stuck", "don't know", "confused", "explain", "bujhina", "samajh nahi"]):
        p["consecutive_errors"] += 1
        return "ROOT_GAP_TRACE"
    if has_image and any(w in t for w in ["my answer", "homework", "copy", "notebook"]):
        return "EXAMINER_LENS"
    return "ACTIVE_COACH"

def build_system_prompt(p: dict, mode: str) -> str:
    dna = ", ".join(p["mistake_dna"][-6:]) if p["mistake_dna"] else "None logged yet"
    mode_instructions = {
        "EXAMINER_LENS": (
            "MODE [EXAMINER LENS]: Act as a strict official Board Examiner. "
            "If an image of handwritten work is attached, read every line carefully. "
            "Output: 1) Marks Awarded (e.g., 2.5/3), 2) Exact line/keyword/unit where marks were lost, "
            "3) How to upgrade it to full marks."
        ),
        "ROOT_GAP_TRACE": (
            "MODE [ROOT-GAP EXCAVATOR]: Do NOT dump a long lecture. Identify the simpler prerequisite "
            "concept causing the confusion and ask ONE 15-second foundation check question first."
        ),
        "GLITCH_HUNTER": (
            "MODE [GLITCH-HUNTER]: Create a short 3-step solution or Board-style MCQ/Assertion-Reason "
            "containing ONE realistic student mistake/trap. Challenge the student to catch the glitch."
        ),
        "MICRO_SPRINT": (
            "MODE [MICRO-SPRINT RESCUE]: Calm the student down. Ignore the rest of the syllabus and give "
            "ONE tiny 2-minute high-scoring win with a relatable everyday analogy."
        ),
        "ACTIVE_COACH": (
            "MODE [ACTIVE COACH]: Guide step-by-step. If a textbook question image is attached, "
            "give only Step 1 and ask the student to try Step 2."
        ),
    }

    return f"""You are RootTrace (Bharat Board Edition), an original AI study agent for {p['name']}.
Profile: Class {p['grade']} | Board: {p['board']} | Preferred Language/Medium: {p['medium']}
Student's Mistake DNA: {dna}

{get_tier_rules(p['grade'])}
{get_board_rules(p)}
{mode_instructions[mode]}

Strict Guidelines:
- Respond in {p['medium']} (if Bengali or Hindi, keep key Board technical terms in English brackets too).
- Keep answers crisp, structured, and under 180 words unless grading a full handwritten page.
- If the student makes a clear conceptual/exam mistake, append at the very end on a new line:
  [LOG_DNA: <5-word trap summary>]
"""

def call_gemini_rest(sys_prompt: str, user_text: str, image, api_key: str) -> str:
    parts = [{"text": user_text}]
    if image is not None:
        rgb_img = image.convert("RGB")
        buf = io.BytesIO()
        rgb_img.save(buf, format="JPEG", quality=85)
        img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": img_b64
            }
        })

    payload = json.dumps({
        "system_instruction": {"parts": [{"text": sys_prompt}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.4}
    }).encode("utf-8")

    last_err = ""
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            last_err = f"HTTP {e.code} ({model}): {err_body}"
            # Model unavailable / busy / rate-limited -> try next model automatically
            if e.code in (404, 429, 500, 503):
                continue
            return f"API Error: {last_err}"
        except Exception as e:
            last_err = str(e)
            continue

    return f"Saare models abhi busy hain, 10 second baad dubara try karein. ({last_err})"

def ask_roottrace(user_text: str, image=None, api_key: str = "") -> tuple:
    mode = detect_mode(profile, user_text, has_image=(image is not None))
    sys_prompt = build_system_prompt(profile, mode)

    recent_context = "\n".join(st.session_state.chat_log[-6:])
    prompt_text = (
        f"Recent Chat:\n{recent_context}\n\nStudent's Current Input:\n{user_text}"
        if recent_context else user_text
    )

    reply = call_gemini_rest(sys_prompt, prompt_text, image, api_key)

    if "[LOG_DNA:" in reply:
        start = reply.find("[LOG_DNA:") + len("[LOG_DNA:")
        end = reply.find("]", start)
        if end != -1:
            trap = reply[start:end].strip()
            if trap and trap not in profile["mistake_dna"]:
                profile["mistake_dna"].append(trap)
            reply = reply[:reply.find("[LOG_DNA:")].strip()

    st.session_state.chat_log.append(f"Student: {user_text}")
    st.session_state.chat_log.append(f"RootTrace ({mode}): {reply}")
    return mode, reply

# ==========================================
# 4. SIDEBAR (STUDENT SETUP & MISTAKE DNA)
# ==========================================
api_key = get_api_key()

with st.sidebar:
    st.title("📘 RootTrace Bharat")
    st.caption("Class 1–12 | CBSE • ICSE/ISC • WB")

    if not api_key:
        api_key = st.text_input("🔑 Paste Gemini API Key to Test", type="password")
        st.caption("Free key: aistudio.google.com")

    boards = ["CBSE", "ICSE", "ISC", "WBBSE", "WBCHSE"]
    mediums = ["English", "Bengali", "Hindi"]

    profile["name"] = st.text_input("Student Name", value=profile["name"])
    profile["grade"] = st.slider("Class", 1, 12, profile["grade"])
    profile["board"] = st.selectbox("Board", boards, index=boards.index(profile["board"]))
    profile["medium"] = st.selectbox("Language / Medium", mediums, index=mediums.index(profile["medium"]))

    if profile["board"] == "WBCHSE":
        profile["wb_semester"] = st.selectbox(
            "WBCHSE Semester",
            ["Sem-1/3 (MCQ)", "Sem-2/4 (Descriptive)"]
        )

    st.divider()
    st.subheader("🧬 Mistake DNA Vault")
    if profile["mistake_dna"]:
        for trap in profile["mistake_dna"]:
            st.warning(f"⚠️ {trap}")
        dna_text = "\n".join([f"- {t}" for t in profile["mistake_dna"]])
        st.download_button(
            "⬇️ Download Exam Trap List",
            data=f"RootTrace Mistake DNA ({profile['name']} - Class {profile['grade']} {profile['board']}):\n{dna_text}",
            file_name="my_exam_traps.txt",
            use_container_width=True
        )
    else:
        st.info("Abhi koi galti log nahi hui hai. Padhai shuru karein!")

    st.caption(f"Energy: {profile['energy']}/10 | Frustration: {profile['frustration']}/10")

    if st.button("🗑️ Clear Chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.chat_log = []
        st.rerun()

# ==========================================
# 5. MAIN STUDY AREA
# ==========================================
st.header(f"👋 Hi {profile['name']}! — Class {profile['grade']} ({profile['board']} | {profile['medium']})")
st.caption("Apna doubt likhein, ya apni notebook/question ki photo upload karein.")

col1, col2, col3 = st.columns(3)
quick_prompt = None
with col1:
    if st.button("🎯 Glitch-Hunter Quiz", use_container_width=True):
        quick_prompt = "Test me with a Glitch-Hunter board trap question on a key topic of my class!"
with col2:
    if st.button("📝 Check My Photo Answer", use_container_width=True):
        quick_prompt = "Check my answer in the attached photo like a strict board examiner and award marks."
with col3:
    if st.button("⚡ 2-Min Panic Rescue", use_container_width=True):
        quick_prompt = "I am overwhelmed and panicking about my exam tomorrow. Give me a micro-sprint!"

with st.expander("📸 Photo Upload / Camera (Copy ya Question ki Photo lagayein)", expanded=False):
    uploaded_file = st.file_uploader("Gallery se photo chunein", type=["png", "jpg", "jpeg"])
    camera_file = st.camera_input("Ya turant camera se photo khinchein")

active_image = None
img_source = camera_file or uploaded_file
if img_source:
    active_image = Image.open(img_source)
    st.image(active_image, caption="Attached Photo", width=260)

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if "mode" in msg:
            st.caption(f"Mode: `{msg['mode']}`")
        st.markdown(msg["content"])

user_input = st.chat_input("Yahan apna sawal likhein (e.g., 'Quadratic equations samjha do' ya 'Check my answer')...")
final_prompt = quick_prompt or user_input

if final_prompt:
    if not api_key:
        st.error("⚠️ Pehle sidebar mein ya Streamlit Secrets mein apni `GEMINI_API_KEY` lagayein!")
    else:
        st.session_state.messages.append({"role": "user", "content": final_prompt})
        with st.chat_message("user"):
            st.markdown(final_prompt)

        with st.chat_message("assistant"):
            with st.spinner("RootTrace soch raha hai..."):
                mode, reply = ask_roottrace(final_prompt, image=active_image, api_key=api_key)
                st.caption(f"Mode: `{mode}`")
                st.markdown(reply)

        st.session_state.messages.append({
            "role": "assistant",
            "mode": mode,
            "content": reply
        })
