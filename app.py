import math
import re
from collections import Counter
import streamlit as st
from pypdf import PdfReader
from google import genai

st.set_page_config(page_title="ChatPDF AI", page_icon="✨", layout="centered")

CSS = (
    "<style>"
    ".stApp { background-color: #212121; color: #ECECEC; }"
    "[data-testid='stSidebar'] { background-color: #171717; border-right: 1px solid #2F2F2F; }"
    "header[data-testid='stHeader'] { background-color: transparent; }"
    "footer { visibility: hidden; }"
    ".welcome-title { text-align: center; font-size: 2rem; font-weight: 600; color: #ECECEC; margin-top: 10vh; margin-bottom: 0.4rem; }"
    ".welcome-sub { text-align: center; font-size: 0.95rem; color: #9B9B9B; margin-bottom: 1.5rem; }"
    "[data-testid='stChatMessage'] { background-color: transparent; padding: 0.85rem 0.5rem; border-radius: 12px; }"
    "[data-testid='stChatMessage']:has([data-testid='stChatMessageAvatarUser']) { background-color: #2F2F2F; border-radius: 18px; padding: 0.75rem 1.1rem; margin-left: auto; margin-bottom: 0.6rem; max-width: 85%; }"
    "[data-testid='stChatInput'] { background-color: #2F2F2F !important; border-radius: 28px !important; border: 1px solid #444 !important; padding: 0.3rem 0.5rem !important; }"
    "[data-testid='stChatInput'] textarea { color: #ECECEC !important; }"
    "[data-testid='stChatInputSubmitButton'] { background-color: #ECECEC !important; color: #171717 !important; border-radius: 50% !important; width: 34px !important; height: 34px !important; }"
    ".stButton > button, .stDownloadButton > button { background-color: #2F2F2F; color: #ECECEC; border: 1px solid #424242; border-radius: 20px; }"
    ".stButton > button:hover, .stDownloadButton > button:hover { background-color: #3E3E3E; color: #FFF; }"
    "[data-testid='stExpander'] { background-color: #2A2A2A; border: 1px solid #3A3A3A; border-radius: 12px; }"
    ".status-pill { background-color: #2A2A2A; color: #B4B4B4; border: 1px solid #3A3A3A; border-radius: 20px; padding: 0.35rem 0.9rem; font-size: 0.82rem; display: inline-block; margin-bottom: 1rem; }"
    "@media (max-width: 768px) { .welcome-title { font-size: 1.5rem; margin-top: 6vh; } .stButton > button { width: 100%; } }"
    "</style>"
)
st.markdown(CSS, unsafe_allow_html=True)

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.markdown("### ✨ ChatPDF AI")
    if st.button("＋ New Chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()
    st.divider()
    uploaded_files = st.file_uploader("Attach PDF(s)", type="pdf", accept_multiple_files=True)
    language = st.selectbox("Response Language", ["English", "Tamil", "Tanglish"])
    if st.session_state.messages:
        chat_export = "\n\n".join([f"{m['role'].upper()}: {m['content']}" for m in st.session_state.messages])
        st.download_button("📥 Download Chat", data=chat_export, file_name="chatpdf_notes.txt", mime="text/plain", use_container_width=True)
    st.divider()
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.caption("🟢 Connected to Gemini AI")
    else:
        api_key = st.text_input("Gemini API Key", type="password", placeholder="Paste key...")
        st.caption("Free key: [aistudio.google.com](https://aistudio.google.com)")

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "into",
    "and", "or", "but", "if", "then", "else", "that", "this", "these", "those",
    "it", "its", "they", "them", "their", "we", "our", "you", "your", "i", "my",
    "do", "does", "did", "have", "has", "had", "can", "could", "will", "would",
    "should", "what", "which", "who", "when", "where", "why", "how", "about"
}

def tokenize(text):
    return [w for w in re.findall(r"[a-zA-Z0-9]+", text.lower()) if w not in STOP_WORDS and len(w) > 1]

def extract_chunks_from_pdfs(files, target_size=600):
    chunks, full_text_list, total_pages = [], [], 0
    for file in files:
        reader = PdfReader(file)
        total_pages += len(reader.pages)
        for page_num, page in enumerate(reader.pages):
            text = page.extract_text()
            if not text:
                continue
            clean_text = " ".join(text.split())
            full_text_list.append(clean_text)
            current_chunk = ""
            for sent in re.split(r'(?<=[.!?])\s+', clean_text):
                if len(current_chunk) + len(sent) <= target_size:
                    current_chunk += sent + " "
                else:
                    if current_chunk.strip():
                        chunks.append({"source": file.name, "page": page_num + 1, "text": current_chunk.strip()})
                    current_chunk = sent + " "
            if current_chunk.strip():
                chunks.append({"source": file.name, "page": page_num + 1, "text": current_chunk.strip()})
    return chunks, total_pages, "\n".join(full_text_list)

def search_pdfs(query, chunks, top_k=3):
    docs_tokens = [tokenize(c["text"]) for c in chunks]
    query_tokens = tokenize(query)
    if not query_tokens or not docs_tokens:
        return []
    total_docs = len(docs_tokens)
    df = Counter()
    for tokens in docs_tokens:
        for w in set(tokens):
            df[w] += 1
    def tfidf(tokens):
        tf = Counter(tokens)
        return {w: (c / len(tokens)) * (math.log((total_docs + 1) / (df[w] + 1)) + 1) for w, c in tf.items() if w in df}
    def cos(v1, v2):
        common = set(v1) & set(v2)
        dot = sum(v1[w] * v2[w] for w in common)
        m1, m2 = math.sqrt(sum(x*x for x in v1.values())), math.sqrt(sum(x*x for x in v2.values()))
        return 0.0 if (m1 == 0 or m2 == 0) else dot / (m1 * m2)
    qv = tfidf(query_tokens)
    scored = []
    for i, toks in enumerate(docs_tokens):
        if toks:
            s = cos(qv, tfidf(toks))
            if s > 0:
                scored.append({"source": chunks[i]["source"], "page": chunks[i]["page"], "score": round(s, 2), "text": chunks[i]["text"]})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]

def ask_gemini(prompt, key):
    client = genai.Client(api_key=key)
    return client.models
