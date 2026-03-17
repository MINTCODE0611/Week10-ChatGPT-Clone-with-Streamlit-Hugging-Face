import streamlit as st
import requests
import json
import os
import time
import uuid
from datetime import datetime

# ---------------------------------------------------------------------------
# Page configuration (Task 1A)
# ---------------------------------------------------------------------------
st.set_page_config(page_title="My AI Chat", layout="wide")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
API_URL = "https://router.huggingface.co/v1/chat/completions"
MODEL = "meta-llama/Llama-3.2-1B-Instruct"
CHATS_DIR = "chats"
MEMORY_FILE = "memory.json"

# Ensure chats directory exists
os.makedirs(CHATS_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Load HF token safely (Task 1A – never hardcoded, graceful error)
# ---------------------------------------------------------------------------
hf_token = None
try:
    hf_token = st.secrets["HF_TOKEN"]
    if not hf_token or hf_token == "paste_your_hugging_face_token_here":
        hf_token = None
except (KeyError, FileNotFoundError):
    hf_token = None

if hf_token is None:
    st.error(
        "⚠️ Hugging Face token not found or empty. "
        "Please add your token to `.streamlit/secrets.toml` as:\n\n"
        '`HF_TOKEN = "your_token_here"`'
    )
    st.stop()

HEADERS = {"Authorization": f"Bearer {hf_token}"}

# ---------------------------------------------------------------------------
# Helper: Load / Save memory.json (Task 3)
# ---------------------------------------------------------------------------

def load_memory() -> dict:
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_memory(memory: dict):
    with open(MEMORY_FILE, "w") as f:
        json.dump(memory, f, indent=2, ensure_ascii=False)

# ---------------------------------------------------------------------------
# Helper: Chat persistence (Task 1D)
# ---------------------------------------------------------------------------

def chat_filepath(chat_id: str) -> str:
    return os.path.join(CHATS_DIR, f"{chat_id}.json")


def save_chat(chat: dict):
    with open(chat_filepath(chat["id"]), "w") as f:
        json.dump(chat, f, indent=2, ensure_ascii=False)


def delete_chat_file(chat_id: str):
    path = chat_filepath(chat_id)
    if os.path.exists(path):
        os.remove(path)


def load_all_chats() -> list:
    chats = []
    for fname in os.listdir(CHATS_DIR):
        if fname.endswith(".json"):
            try:
                with open(os.path.join(CHATS_DIR, fname), "r") as f:
                    chats.append(json.load(f))
            except (json.JSONDecodeError, IOError):
                continue
    chats.sort(key=lambda c: c.get("timestamp", ""), reverse=True)
    return chats


def create_new_chat() -> dict:
    now = datetime.now()
    chat = {
        "id": str(uuid.uuid4()),
        "title": "New Chat",
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
        "messages": [],
    }
    save_chat(chat)
    return chat

# ---------------------------------------------------------------------------
# Helper: Build system prompt with memory (Task 3)
# ---------------------------------------------------------------------------

def build_system_prompt(memory: dict) -> str:
    base = "You are a helpful AI assistant."
    if memory:
        traits = "\n".join(f"- {k}: {v}" for k, v in memory.items())
        base += (
            "\n\nHere is what you know about the user from previous conversations:\n"
            + traits
            + "\nUse this information to personalize your responses when relevant."
        )
    return base

# ---------------------------------------------------------------------------
# Helper: Streaming API call (Task 2)
# ---------------------------------------------------------------------------

def stream_response(messages: list):
    """Yield response tokens from the HF API with streaming."""
    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": 512,
        "stream": True,
    }
    try:
        with requests.post(
            API_URL, headers=HEADERS, json=payload, stream=True, timeout=60
        ) as resp:
            if resp.status_code != 200:
                yield f"⚠️ API error {resp.status_code}: {resp.text[:300]}"
                return
            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data: "):
                    data_str = line[len("data: "):]
                    if data_str.strip() == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = chunk["choices"][0].get("delta", {})
                        token = delta.get("content", "")
                        if token:
                            yield token
                            time.sleep(0.02)  # small delay so streaming is visible
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
    except requests.exceptions.RequestException as e:
        yield f"⚠️ Network error: {e}"

# ---------------------------------------------------------------------------
# Task 1A: Send a hardcoded test message on first run to verify API connection
# ---------------------------------------------------------------------------

def test_api_connection() -> str:
    """Send a single hardcoded 'Hello!' test message and return the response."""
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "Hello!"}],
        "max_tokens": 512,
    }
    try:
        resp = requests.post(API_URL, headers=HEADERS, json=payload, timeout=30)
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
        else:
            return f"⚠️ API error (status {resp.status_code}): {resp.text[:300]}"
    except requests.exceptions.RequestException as e:
        return f"⚠️ Network error: {e}"

# ---------------------------------------------------------------------------
# Helper: Non-streaming API call (for memory extraction – Task 3)
# ---------------------------------------------------------------------------

def api_call(messages: list, max_tokens: int = 256) -> str:
    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    try:
        resp = requests.post(API_URL, headers=HEADERS, json=payload, timeout=30)
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
        return ""
    except Exception:
        return ""

# ---------------------------------------------------------------------------
# Helper: Extract user memory from latest exchange (Task 3)
# ---------------------------------------------------------------------------

def extract_memory(user_msg: str, assistant_msg: str, existing_memory: dict) -> dict:
    extraction_prompt = (
        "Given the following user message, extract any personal facts or preferences "
        "as a JSON object with short keys and values. Examples of keys: name, location, "
        "interests, language, occupation, favorite_topics, communication_style. "
        "Only include facts that were clearly stated. If none, return {}.\n\n"
        f"User message: {user_msg}"
    )
    raw = api_call([{"role": "user", "content": extraction_prompt}], max_tokens=200)
    # Try to parse JSON from the response
    new_traits = {}
    try:
        # Find JSON in the response
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start != -1 and end > start:
            new_traits = json.loads(raw[start:end])
    except (json.JSONDecodeError, ValueError):
        pass
    if isinstance(new_traits, dict) and new_traits:
        existing_memory.update(new_traits)
    return existing_memory

# ---------------------------------------------------------------------------
# Initialize session state
# ---------------------------------------------------------------------------

if "chats" not in st.session_state:
    st.session_state.chats = load_all_chats()
    if not st.session_state.chats:
        st.session_state.chats = [create_new_chat()]
    st.session_state.active_chat_id = st.session_state.chats[0]["id"]

if "active_chat_id" not in st.session_state:
    st.session_state.active_chat_id = st.session_state.chats[0]["id"]

if "memory" not in st.session_state:
    st.session_state.memory = load_memory()

# ---------------------------------------------------------------------------
# Helper: get active chat object
# ---------------------------------------------------------------------------

def get_active_chat() -> dict | None:
    for c in st.session_state.chats:
        if c["id"] == st.session_state.active_chat_id:
            return c
    return None

# ---------------------------------------------------------------------------
# Sidebar (Task 1C – chat management, Task 3 – memory panel)
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("💬 My AI Chat")

    # New Chat button
    if st.button("➕ New Chat", use_container_width=True):
        new_chat = create_new_chat()
        st.session_state.chats.insert(0, new_chat)
        st.session_state.active_chat_id = new_chat["id"]
        st.rerun()

    st.divider()

    # Chat list
    for chat in st.session_state.chats:
        is_active = chat["id"] == st.session_state.active_chat_id
        cols = st.columns([5, 1])
        with cols[0]:
            label = f"**{chat['title']}**" if is_active else chat["title"]
            if st.button(
                f"{label}\n{chat['timestamp']}",
                key=f"chat_{chat['id']}",
                use_container_width=True,
                type="primary" if is_active else "secondary",
            ):
                st.session_state.active_chat_id = chat["id"]
                st.rerun()
        with cols[1]:
            if st.button("✕", key=f"del_{chat['id']}"):
                delete_chat_file(chat["id"])
                st.session_state.chats = [
                    c for c in st.session_state.chats if c["id"] != chat["id"]
                ]
                if st.session_state.active_chat_id == chat["id"]:
                    if st.session_state.chats:
                        st.session_state.active_chat_id = st.session_state.chats[0]["id"]
                    else:
                        new_chat = create_new_chat()
                        st.session_state.chats.append(new_chat)
                        st.session_state.active_chat_id = new_chat["id"]
                st.rerun()

    st.divider()

    # User Memory panel (Task 3)
    with st.expander("🧠 User Memory", expanded=False):
        mem = st.session_state.memory
        if mem:
            for key, val in mem.items():
                st.write(f"**{key}:** {val}")
        else:
            st.info("No memories stored yet.")
        if st.button("🗑️ Clear Memory", use_container_width=True):
            st.session_state.memory = {}
            save_memory({})
            st.rerun()

# ---------------------------------------------------------------------------
# Main chat area (Task 1B, Task 2)
# ---------------------------------------------------------------------------

# Task 1A: Test API connection on first run
if "api_test_done" not in st.session_state:
    with st.spinner("Testing API connection…"):
        test_reply = test_api_connection()
    if test_reply.startswith("⚠️"):
        st.warning(test_reply)
    else:
        st.success("✅ API connection successful!")
        with st.chat_message("assistant"):
            st.markdown(f"**API Test Response:** {test_reply}")
    st.session_state.api_test_done = True

active_chat = get_active_chat()

if active_chat is None:
    st.info("No chat selected. Click **New Chat** in the sidebar.")
    st.stop()

# Display chat history
for msg in active_chat["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat input
user_input = st.chat_input("Type your message…")

if user_input:
    # Append user message
    active_chat["messages"].append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    # Build messages list with system prompt (includes memory)
    system_msg = {"role": "system", "content": build_system_prompt(st.session_state.memory)}
    api_messages = [system_msg] + active_chat["messages"]

    # Stream assistant response (Task 2)
    with st.chat_message("assistant"):
        collected = []
        placeholder = st.empty()
        for token in stream_response(api_messages):
            collected.append(token)
            placeholder.markdown("".join(collected))
        full_response = "".join(collected)
        placeholder.markdown(full_response)

    # Append assistant response to history
    active_chat["messages"].append({"role": "assistant", "content": full_response})

    # Generate chat title from first user message if still default
    if active_chat["title"] == "New Chat" and len(active_chat["messages"]) >= 2:
        title_prompt = (
            "Summarize the following user message in 5 words or fewer for use as a chat title. "
            "Return only the title, no quotes or punctuation.\n\n"
            f"User message: {user_input}"
        )
        title = api_call([{"role": "user", "content": title_prompt}], max_tokens=20)
        if title and len(title.strip()) > 0:
            active_chat["title"] = title.strip()[:50]

    # Save chat to disk (Task 1D)
    save_chat(active_chat)

    # Extract memory (Task 3)
    st.session_state.memory = extract_memory(
        user_input, full_response, st.session_state.memory
    )
    save_memory(st.session_state.memory)

    st.rerun()
