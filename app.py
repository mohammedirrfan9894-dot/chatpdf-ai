import math
import re
from collections import Counter
import streamlit as st
from pypdf import PdfReader
from google import genai

st.set_page_config(page_title="ChatPDF AI", page_icon="✨", layout="centered")

# --- ChatGPT Style Dark Minimal CSS ---
st.markdown("""
<style>
    /* Main Background */
    .stApp {
        background-color: #212121;
        color: #ECECEC;
    }

    /* Sidebar Background */
    [data-testid="stSidebar"] {
        background-color: #171717;
        border-right: 1px solid #2F2F2F;
    }

    /* Hide Default Streamlit Header & Footer */
    header[data-testid="stHeader"] {
        background-color: transparent;
    }
    footer {visibility: hidden;}

    /* Centered Welcome Heading */
    .welcome-title {
        text-align: center;
        font-size: 2rem;
        font-weight: 600;
        color: #ECECEC;
        margin-top: 18vh;
        margin-bottom: 0.5rem;
    }
    .welcome-sub {
        text-align: center;
        font-size: 0.95rem;
        color: #9B9B9B;
        margin-bottom: 2rem;
    }

    /* Chat Message Bubbles */
    [data-testid="stChatMessage"] {
        background-color: transparent;
        padding: 0.85rem 0.5rem;
        border-radius: 12px;
    }

    /* User Message Bubble */
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        background-color: #2F2F2F;
        border-radius: 18px;
        padding: 0.75rem 1.1rem;
        margin-left: auto;
        margin-bottom: 0.6rem;
        max-width: 85%;
    }

    /* Chat Input Box (Floating Pill Style) */
    [data-testid="stChatInput"] {
        background-color: #2F2F2F !important;
        border-radius: 26px !important;
        border: 1px solid #424242 !important;
        padding: 0.25rem 0.5rem;
    }
    [data-testid="stChatInput"] textarea {
        color: #ECECEC !important;
    }

    /* Buttons (Subtle ChatGPT Pill Style) */
    .stButton > button {
        background-color: #2F2F2F;
        color: #ECECEC;
        border: 1px solid #424242;
        border-radius: 20px;
        padding: 0.45rem 1rem;
        font-size: 0.9rem;
        transition: all 0.2s ease;
    }
    .stButton > button:hover {
        background-color: #3E3E3E;
        border-color: #666666;
        color: #FFFFFF;
    }

    /* Expander Styling */
    [data-testid="stExpander"] {
        background-color: #2A2A2A;
        border: 1px solid #3A3A3A;
        border-radius: 12px;
    }

    /* Status pill */
    .status-pill {
        background-color: #2A2A2A;
        color: #B4B4B4;
        border: 1px solid #3A3A3A;
        border-radius: 20px;
        padding: 0.35rem 0.9rem;
        font-size: 0.82rem;
        display: inline-block;
        margin-bottom: 1rem;
    }

    /* Mobile Responsive Tweaks */
    @media (max-width: 768px) {
        .welcome-title { font-size: 1.5rem; margin-top: 10vh; }
        .stButton > button { width: 100%; margin-bottom: 0.4rem; }
        .block-container { padding-top: 1rem; padding-left: 0.8rem; padding-right: 0.8rem; }
        [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
            max-width: 95%;
        }
    }
</style>
""", unsafe_allow_html=True)

# --- Initialize Chat History ---
if "messages" not in st.session_state:
    st.session_state.messages = []

# --- Sidebar: Clean Minimal Controls ---
with st.sidebar:
    st.markdown("### ✨ ChatPDF AI")
    if st.button("＋ New Chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()

    uploaded_files = st.file_uploader(
        "Attach PDF(s)",
        type="pdf",
        accept_multiple_files=True
    )

    language = st.selectbox("Response Language", ["English", "Tamil", "Tanglish"])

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

    if not query_tokens or not docs_tokens:
        return []

    total_docs = len(docs_tokens)
    df = Counter()
    for tokens in docs_tokens:
        for word in set(tokens):
            df[word] += 1

    def compute_tfidf(tokens):
        tf = Counter(tokens)
        vec = {}
        for word, count in tf.items():
            if word in df:
                idf = math.log((total_docs + 1) / (df[word] + 1)) + 1
                vec[word] = (count / len(tokens)) * idf
        return vec

    def cosine_sim(v1, v2):
        common = set(v1.keys()) & set(v2.keys())
        dot = sum(v1[w] * v2[w] for w in common)
        mag1 = math.sqrt(sum(val ** 2 for val in v1.values()))
        mag2 = math.sqrt(sum(val ** 2 for val in v2.values()))
        if mag1 == 0 or mag2 == 0:
            return 0.0
        return dot / (mag1 * mag2)

    query_vec = compute_tfidf(query_tokens)
    scored = []
    for idx, tokens in enumerate(docs_tokens):
        if not tokens:
            continue
        doc_vec = compute_tfidf(tokens)
        score = cosine_sim(query_vec, doc_vec)
        if score > 0:
            scored.append({
                "source": chunks[idx]["source"],
                "page": chunks[idx]["page"],
                "score": round(score, 2),
                "text": chunks[idx]["text"]
            })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]

# --- Helper Function 3: Call Gemini API ---
def ask_gemini(prompt, key):
    client = genai.Client(api_key=key)
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )
    return response.text

# --- Main App Area ---
if uploaded_files:
    chunks, total_pages, full_text = extract_chunks_from_pdfs(uploaded_files)

    # Compact status pill
    st.markdown(
        f'<div class="status-pill">📄 {len(uploaded_files)} PDF(s) &nbsp;•&nbsp; {total_pages} Pages &nbsp;•&nbsp; {len(chunks)} Chunks</div>',
        unsafe_allow_html=True
    )

    # Show Welcome + Quick Pills if chat is empty
    if not st.session_state.messages:
        st.markdown('<div class="welcome-title">What do you want to know?</div>', unsafe_allow_html=True)
        st.markdown('<div class="welcome-sub">Ask anything about your uploaded PDF(s) or pick a quick action below.</div>', unsafe_allow_html=True)
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📝 Summarize PDF(s)", use_container_width=True):
                if not api_key:
                    st.warning("Please enter your Gemini API key in the sidebar.")
                else:
                    with st.spinner("Thinking..."):
                        prompt = (
                            f"Summarize the following PDF content in clear bullet points in {language}. "
                            f"Only use the provided text.\n\nContent:\n{full_text[:15000]}"
                        )
                        summary = ask_gemini(prompt, api_key)
                        st.session_state.messages.append({"role": "user", "content": "Summarize the uploaded PDF(s)."})
                        st.session_state.messages.append({"role": "assistant", "content": summary, "sources": []})
                        st.rerun()
        with col2:
            if st.button("❓ Generate 5 MCQs", use_container_width=True):
                if not api_key:
                    st.warning("Please enter your Gemini API key in the sidebar.")
                else:
                    with st.spinner("Thinking..."):
                        prompt = (
                            f"Create 5 multiple-choice questions (MCQs) with 4 options (A, B, C, D) and the correct answer "
                            f"based ONLY on the following PDF content. Write in {language}.\n\nContent:\n{full_text[:15000]}"
                        )
                        mcqs = ask_gemini(prompt, api_key)
                        st.session_state.messages.append({"role": "user", "content": "Generate 5 practice MCQs."})
                        st.session_state.messages.append({"role": "assistant", "content": mcqs, "sources": []})
                        st.rerun()

    # Display Chat History
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                with st.expander("Sources"):
                    for rank, res in enumerate(msg["sources"], start=1):
                        st.markdown(f"**#{rank} — {res['source']} (Page {res['page']}, Score: {res['score']})**")
                        st.caption(res["text"])

    # Bottom Floating Chat Input
    if query := st.chat_input("Message ChatPDF AI..."):
        st.session_state.messages.append({"role": "user", "content": query})
        with st.chat_message("user"):
            st.markdown(query)

        results = search_pdfs(query, chunks, top_k=3)

        if not results and chunks:
            results = [
                {
                    "source": c["source"],
                    "page": c["page"],
                    "score": 0.0,
                    "text": c["text"]
                }
                for c in chunks[:3]
            ]

        with st.chat_message("assistant"):
            if not api_key:
                reply = "⚠️ Please paste your Gemini API key in the sidebar first."
                st.warning(reply)
                st.session_state.messages.append({"role": "assistant", "content": reply, "sources": results})
            elif not results:
                reply = "No text could be extracted from the uploaded PDF(s)."
                st.warning(reply)
                st.session_state.messages.append({"role": "assistant", "content": reply, "sources": []})
            else:
                context = "\n\n".join(
                    [f"[{r['source']} - Page {r['page']}]: {r['text']}" for r in results]
                )
                with st.spinner("Thinking..."):
                    prompt = (
                        f"You are ChatPDF AI. Answer the user's question in {language} using ONLY the PDF context below. "
                        f"Always mention the file name and page number(s). "
                        f"If the answer is not in the context, say: 'This information is not available in the uploaded PDF.'\n\n"
                        f"PDF Context:\n{context}\n\nQuestion: {query}"
                    )
                    answer = ask_gemini(prompt, api_key)
                    st.markdown(answer)
                    with st.expander("Sources"):
                        for rank, res in enumerate(results, start=1):
                            st.markdown(f"**#{rank} — {res['source']} (Page {res['page']}, Score: {res['score']})**")
                            st.caption(res["text"])
                    st.session_state.messages.append({"role": "assistant", "content": answer, "sources": results})
else:
    st.markdown('<div class="welcome-title">What can I help with?</div>', unsafe_allow_html=True)
    st.markdown('<div class="welcome-sub">Open the left sidebar (top-left arrow on mobile) and attach a PDF to get started.</div>', unsafe_allow_html=True)
