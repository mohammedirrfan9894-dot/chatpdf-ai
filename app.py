import io
import math
import re
from collections import Counter

import streamlit as st
from google import genai
from pypdf import PdfReader

MODEL = "gemini-3.5-flash-lite"

st.set_page_config(page_title="ChatPDF AI", page_icon="✨", layout="wide")

st.markdown("""
<style>
.stApp {background:#212121; color:#ECECEC;}
header[data-testid="stHeader"] {background:transparent;}
footer {visibility:hidden;}
.block-container {max-width:48rem; padding-top:3.5rem; padding-bottom:8rem;}
[data-testid="stSidebar"] {background:#171717;}
[data-testid="stSidebar"] .stButton > button {
  background:transparent; border:0; justify-content:flex-start; border-radius:10px;}
[data-testid="stSidebar"] .stButton > button:hover {background:#2F2F2F;}
.stButton > button {
  background:transparent; color:#ECECEC; border:1px solid #424242;
  border-radius:999px; transition:background .15s;}
.stButton > button:hover {background:#2F2F2F; color:#FFF; border-color:#555;}
.stButton > button:focus-visible {outline:2px solid #FFF;}
.hero {text-align:center; font-size:1.8rem; font-weight:500; margin:22vh 0 1.5rem;}
[data-testid="stChatMessage"] {background:transparent; padding:.5rem 0;}
[class*="st-key-user_"] [data-testid="stChatMessage"] {
  background:#303030; border-radius:22px; padding:.6rem 1.1rem;
  width:fit-content; max-width:75%; margin-left:auto;}
[class*="st-key-user_"] [data-testid^="stChatMessageAvatar"] {display:none;}
[data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] {background:#212121;}
[data-testid="stBottomBlockContainer"] {max-width:48rem; padding-bottom:.5rem;}
[data-testid="stChatInput"] > div {
  background:#303030; border:1px solid #3F3F3F; border-radius:28px;}
[data-testid="stChatInput"] textarea {color:#ECECEC;}
[data-testid="stExpander"] details {border:1px solid #383838; border-radius:12px;}
.note {text-align:center; color:#9B9B9B; font-size:.75rem; margin-top:1rem;}
@media (max-width:768px) {
  .hero {font-size:1.4rem; margin-top:14vh;}
  [class*="st-key-user_"] [data-testid="stChatMessage"] {max-width:92%;}
}
</style>
""", unsafe_allow_html=True)

ss = st.session_state
ss.setdefault("messages", [])
ss.setdefault("files", {})      # name -> bytes
ss.setdefault("pending", None)  # question waiting for an answer

STOP_WORDS = set("""a an the is are was were be been being in on at to for of with by from as into
and or but if then else that this these those it its they them their we our you your i my do does
did have has had can could will would should what which who when where why how about""".split())


def tokenize(text):
    # \w with Tamil range, so Tamil PDFs can be searched too
    words = re.findall(r"[\w\u0B80-\u0BFF]+", text.lower())
    return [w for w in words if w not in STOP_WORDS and len(w) > 1]


@st.cache_data(show_spinner=False)
def read_pdf(name, data, size=600):
    reader = PdfReader(io.BytesIO(data))
    chunks = []
    for number, page in enumerate(reader.pages, start=1):
        text = " ".join((page.extract_text() or "").split())
        current = ""
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if current and len(current) + len(sentence) > size:
                chunks.append({"source": name, "page": number, "text": current.strip()})
                current = ""
            current += sentence + " "
        if current.strip():
            chunks.append({"source": name, "page": number, "text": current.strip()})
    return chunks


def search(query, chunks, top_k=3):
    docs = [tokenize(c["text"]) for c in chunks]
    df = Counter(word for doc in docs for word in set(doc))

    def vector(tokens):
        return {w: n / len(tokens) * (math.log((len(docs) + 1) / (df[w] + 1)) + 1)
                for w, n in Counter(tokens).items() if w in df}

    q = vector(tokenize(query))
    q_size = math.sqrt(sum(v * v for v in q.values()))
    scored = []
    for chunk, doc in zip(chunks, docs):
        d = vector(doc)
        size = q_size * math.sqrt(sum(v * v for v in d.values()))
        score = sum(q[w] * d.get(w, 0) for w in q) / size if size else 0
        if score > 0:
            scored.append({**chunk, "score": round(score, 2)})
    scored.sort(key=lambda c: c["score"], reverse=True)
    return scored[:top_k]


def show_sources(sources):
    if sources:
        with st.expander("Sources"):
            for s in sources:
                st.markdown(f"**{s['source']}**, page {s['page']} (score {s['score']})")
                st.caption(s["text"])


def ask(label, task=None):
    """Save the user's message. task is set for Summarize / MCQ buttons."""
    ss.messages.append({"role": "user", "content": label})
    ss.pending = {"question": label, "task": task}


try:
    secret_key = st.secrets.get("GEMINI_API_KEY", "")
except Exception:  # no secrets.toml file
    secret_key = ""

with st.sidebar:
    if st.button("📝 New chat", use_container_width=True):
        ss.messages, ss.files, ss.pending = [], {}, None
        st.rerun()
    language = st.selectbox("Response language", ["English", "Tamil", "Tanglish"])
    if ss.files:
        st.caption("Files in this chat")
        for name in ss.files:
            st.markdown(f"📄 {name}")
    st.divider()
    api_key = secret_key or st.text_input("Gemini API key", type="password")
    if not secret_key:
        st.caption("Get a key at [aistudio.google.com](https://aistudio.google.com)")

# Chat box with a built-in attach button
value = st.chat_input("Ask anything about your PDF", accept_file="multiple", file_type=["pdf"])
if value:
    for f in value.files:
        ss.files[f.name] = f.getvalue()
    if value.text.strip():
        ask(value.text.strip())
    st.rerun()

chunks = []
for name, data in list(ss.files.items()):
    try:
        found = read_pdf(name, data)
    except Exception:
        st.error(f"Could not open {name}. It may be damaged or password protected.")
        del ss.files[name]
        continue
    if not found:
        st.warning(f"No text found in {name}. Scanned PDFs are not supported.")
    chunks += found

if not ss.messages:
    title = "What do you want to know?" if chunks else "What can I help with?"
    st.markdown(f'<div class="hero">{title}</div>', unsafe_allow_html=True)
    if chunks:
        left, right = st.columns(2)
        if left.button("📝 Summarize PDF", use_container_width=True):
            ask("Summarize the PDF", "Summarize the content in clear bullet points.")
            st.rerun()
        if right.button("❓ Make 5 MCQs", use_container_width=True):
            ask("Make 5 MCQs", "Create 5 MCQs with options A-D and the correct answers.")
            st.rerun()
    else:
        st.markdown('<div class="note">Tap the attach icon in the chat box to add a PDF.</div>',
                    unsafe_allow_html=True)

for i, msg in enumerate(ss.messages):
    if msg["role"] == "user":
        with st.container(key=f"user_{i}"):
            with st.chat_message("user"):
                st.markdown(msg["content"])
    else:
        with st.chat_message("assistant", avatar="✨"):
            st.markdown(msg["content"])
            show_sources(msg.get("sources"))

if ss.pending:
    job, ss.pending = ss.pending, None
    with st.chat_message("assistant", avatar="✨"):
        sources, answer = [], ""
        if not api_key:
            answer = "Add your Gemini API key in the sidebar, then ask again."
            st.warning(answer)
        elif not chunks:
            answer = "Attach a PDF with selectable text, then ask again."
            st.warning(answer)
        else:
            if job["task"]:
                context = "\n".join(c["text"] for c in chunks)[:15000]
                request = job["task"]
            else:
                sources = search(job["question"], chunks) or [
                    {**c, "score": 0.0} for c in chunks[:3]]
                context = "\n\n".join(
                    f"[{s['source']} - page {s['page']}] {s['text']}" for s in sources)
                request = ("Answer the question and mention file name and page number. "
                           f"Question: {job['question']}")
            prompt = (f"Use ONLY the PDF context. Reply in {language}. If the answer is not "
                      f"there, say it is not available in the PDF.\n\n{request}\n\n"
                      f"PDF context:\n{context}")
            try:
                client = genai.Client(api_key=api_key)
                stream = client.models.generate_content_stream(model=MODEL, contents=prompt)
                answer = st.write_stream(part.text or "" for part in stream)
                show_sources(sources)
            except Exception as error:
                answer, sources = f"Gemini request failed: {error}", []
                st.error(answer)
        ss.messages.append({"role": "assistant", "content": answer, "sources": sources})

if ss.messages:
    st.markdown('<div class="note">ChatPDF AI can make mistakes. Check important info.</div>',
                unsafe_allow_html=True)
