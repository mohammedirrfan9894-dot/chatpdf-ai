import math                      # log, sqrt maadhiri maths functions
import os                        # computer-la save panna settings padikka
import re                        # text-la words-a thedi edukka
from collections import Counter  # oru word evlo thadava varudhu nu enna

import streamlit as st           # web page (UI) create panna
from pypdf import PdfReader      # PDF-la irundhu text edukka
from google import genai         # Gemini AI kitta pesa

MODEL = "gemini-flash-latest"    # eppovum latest Flash model-a kaattum peyar

st.set_page_config(page_title="ChatPDF AI", page_icon="✨", layout="centered")

# CSS = page-oda colour, shape ellam
CSS = """
<style>
.stApp { background-color: #212121; color: #ECECEC; }
[data-testid='stSidebar'] { background-color: #171717; border-right: 1px solid #2F2F2F; }
header[data-testid='stHeader'] { background: transparent; }
footer { visibility: hidden; }
.welcome-title { text-align: center; font-size: 2rem; font-weight: 600; margin-top: 10vh; }
.welcome-sub { text-align: center; color: #9B9B9B; margin-bottom: 1.5rem; }
[data-testid='stChatMessage'] { background: transparent; padding: 0.8rem 0.5rem; }
[data-testid='stChatInput'] { background-color: #2F2F2F !important;
    border-radius: 28px !important; border: 1px solid #444 !important; }
[data-testid='stChatInput'] textarea { color: #ECECEC !important; }
.stButton > button, .stDownloadButton > button {
    background-color: #2F2F2F; color: #ECECEC;
    border: 1px solid #424242; border-radius: 20px; }
.status-pill { background-color: #2A2A2A; color: #B4B4B4; border: 1px solid #3A3A3A;
    border-radius: 20px; padding: 0.35rem 0.9rem; font-size: 0.82rem;
    display: inline-block; margin-bottom: 1rem; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# session_state = page refresh aanaalum data-va nyabagam vechikkum box
for key, default in {"messages": [], "chunks": [], "full_text": "", "file_id": None}.items():
    if key not in st.session_state:
        st.session_state[key] = default


def read_pdf(file):
    """PDF-oda ella page text-aiyum onna serkkum."""
    reader = PdfReader(file)
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


def make_chunks(text, size=200, overlap=40):
    """Periya text-a 200 words thundugala pirikkum."""
    words = text.split()
    step = size - overlap  # pakkathu thundugal 40 words share pannum
    return [" ".join(words[i:i + size]) for i in range(0, len(words), step)]


def tokenize(text):
    """English, numbers, Tamil words-a pirichu edukkum."""
    return re.findall(r"[a-z0-9\u0B80-\u0BFF]+", text.lower())


def find_chunks(question, chunks, top_k=4):
    """TF-IDF: question-ku romba poruthamaana thundugala thedum."""
    docs = [Counter(tokenize(c)) for c in chunks]
    df = Counter(word for doc in docs for word in doc)  # word ethana thundula irukku
    idf = {w: math.log((1 + len(docs)) / (1 + n)) + 1 for w, n in df.items()}

    def vector(counts):
        return {w: c * idf.get(w, 0) for w, c in counts.items()}

    q = vector(Counter(tokenize(question)))
    q_len = math.sqrt(sum(v * v for v in q.values()))

    scores = []
    for i, doc in enumerate(docs):
        d = vector(doc)
        d_len = math.sqrt(sum(v * v for v in d.values()))
        dot = sum(value * d.get(w, 0) for w, value in q.items())
        score = dot / (q_len * d_len) if q_len and d_len else 0  # 0-al divide aagakoodadhu
        scores.append((score, i))

    best = sorted(scores, key=lambda s: (-s[0], s[1]))[:top_k]
    return [chunks[i] for _, i in best]


def ask_gemini(api_key, question, context, history):
    """PDF thundugal + question-a Gemini-ku anuppum."""
    past = "\n".join(f"{m['role']}: {m['content']}" for m in history[-6:])
    prompt = (
        "Answer using only the PDF context. If the answer is not there, say so. "
        "Reply in the user's language.\n\n"
        f"PDF context:\n{context}\n\nChat so far:\n{past}\n\nQuestion: {question}"
    )
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(model=MODEL, contents=prompt)
    return response.text or "Answer varala. Question-a maathi kelunga."


# ---------- Sidebar ----------
with st.sidebar:
    st.header("📄 Document")
    api_key = st.text_input("Gemini API key", type="password") or os.getenv("GEMINI_API_KEY")
    pdf = st.file_uploader("PDF upload pannunga", type="pdf")

    if pdf and pdf.file_id != st.session_state.file_id:  # pudhu file-na mattum padi
        try:
            text = read_pdf(pdf)
        except Exception as e:
            text = ""
            st.error(f"PDF padikka mudiyala: {e}")
        st.session_state.full_text = text
        st.session_state.chunks = make_chunks(text)
        st.session_state.messages = []
        st.session_state.file_id = pdf.file_id

    if pdf and not st.session_state.chunks:
        st.warning("Text kedaikkala. Scan panna (image) PDF-a irukkalaam.")

    if st.button("Clear chat"):
        st.session_state.messages = []

    chat_box = st.empty()  # download button-ku idam

# ---------- Main page ----------
if not st.session_state.messages:
    st.markdown("<div class='welcome-title'>ChatPDF AI ✨</div>", unsafe_allow_html=True)
    st.markdown("<div class='welcome-sub'>PDF upload panni kelvi kelunga</div>",
                unsafe_allow_html=True)

if st.session_state.chunks:
    st.markdown(f"<span class='status-pill'>✅ {len(st.session_state.chunks)} chunks ready</span>",
                unsafe_allow_html=True)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

question = st.chat_input("Ask about your PDF...")
if question:
    if not api_key:
        st.error("Sidebar-la API key podunga.")
    elif not st.session_state.chunks:
        st.error("Mudhalla text irukkura PDF upload pannunga.")
    else:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Thinking..."):
                    context = "\n---\n".join(find_chunks(question, st.session_state.chunks))
                    answer = ask_gemini(api_key, question, context, st.session_state.messages)
                st.markdown(answer)
                st.session_state.messages += [
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": answer},
                ]
            except Exception as e:
                st.error(f"Error: {e}")

# Answer vandha appuram button potta, latest chat download aagum
if st.session_state.messages:
    chat = "\n\n".join(f"{m['role']}: {m['content']}" for m in st.session_state.messages)
    chat_box.download_button("Download chat", chat, "chat.txt")
