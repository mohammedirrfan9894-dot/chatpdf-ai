import math
import re
from collections import Counter
import streamlit as st
from pypdf import PdfReader
from google import genai

st.set_page_config(page_title="ChatPDF AI", page_icon="📄", layout="centered")

# --- Mobile Responsive CSS ---
st.markdown("""
<style>
    @media (max-width: 768px) {
        h1 { font-size: 1.6rem !important; }
        .stButton > button { width: 100%; margin-bottom: 0.5rem; }
        .block-container { padding-top: 1.5rem; padding-left: 1rem; padding-right: 1rem; }
    }
</style>
""", unsafe_allow_html=True)

st.title("📄 ChatPDF AI")
st.write("Upload one or more PDFs and chat with your documents using ML (TF-IDF + Cosine Similarity) & Gemini AI!")

# --- Initialize Chat History ---
if "messages" not in st.session_state:
    st.session_state.messages = []

# --- Sidebar: Setup & Tools ---
with st.sidebar:
    st.header("🔑 Gemini AI Setup")
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.success("Gemini API Key loaded automatically!")
    else:
        api_key = st.text_input("Paste your Free Gemini API Key:", type="password")
        st.caption("Get a free key at [aistudio.google.com](https://aistudio.google.com)")
    language = st.selectbox("Answer Language:", ["English", "Tamil", "Tanglish"])
    st.divider()
    uploaded_files = st.file_uploader(
        "Upload PDF files (1 or more)",
        type="pdf",
        accept_multiple_files=True
    )
    st.divider()
    if st.button("🗑️ Clear Chat History"):
        st.session_state.messages = []
        st.rerun()

STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "into",
    "and", "or", "but", "if", "then", "else", "that", "this", "these", "those",
    "it", "its", "they", "them", "their", "we", "our", "you", "your", "i", "my",
    "do", "does", "did", "have", "has", "had", "can", "could", "will", "would",
    "should", "what", "which", "who", "when", "where", "why", "how", "about"
}

def tokenize(text):
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return [w for w in words if w not in STOP_WORDS and len(w) > 1]

# --- Helper Function 1: Multi-PDF Clean Sentence-Aware Chunking ---
def extract_chunks_from_pdfs(files, target_size=600):
    chunks = []
    full_text_list = []
    total_pages = 0

    for file in files:
        reader = PdfReader(file)
        total_pages += len(reader.pages)
        file_name = file.name

        for page_num, page in enumerate(reader.pages):
            text = page.extract_text()
            if not text:
                continue
            clean_text = " ".join(text.split())
            full_text_list.append(clean_text)

            sentences = re.split(r'(?<=[.!?])\s+', clean_text)
            current_chunk = ""

            for sent in sentences:
                if len(current_chunk) + len(sent) <= target_size:
                    current_chunk += sent + " "
                else:
                    if current_chunk.strip():
                        chunks.append({
                            "source": file_name,
                            "page": page_num + 1,
                            "text": current_chunk.strip()
                        })
                    current_chunk = sent + " "

            if current_chunk.strip():
                chunks.append({
                    "source": file_name,
                    "page": page_num + 1,
                    "text": current_chunk.strip()
                })

    return chunks, total_pages, "\n".join(full_text_list)

# --- Helper Function 2: Pure Python ML Search (TF-IDF + Cosine Similarity) ---
def search_pdfs(query, chunks, top_k=3):
    docs_tokens = [tokenize(chunk["text"]) for chunk in chunks]
    query_tokens = tokenize(query)

    if not query_tokens or not any(docs_tokens):
        return []