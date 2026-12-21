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
    "[data-testid='stChatInput'] { background-color: #2F2F2F !important; border-radius: 28px !important; border: 1px solid #444 !important; padding: 0.35rem 0.6rem !important; box-shadow: 0 4px 12px rgba(0,0,0,0.3); }"
    "[data-testid='stChatInput'] textarea { color: #ECECEC !important; }"
    "[data-testid='stChatInputSubmitButton'] { background-color: #ECECEC !important; color: #171717 !important; border-radius: 50% !important; width: 34px !important; height: 34px !important; }"
    "[data-testid='stChatInputSubmitButton']:hover { background-color: #FFFFFF !important; }"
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
if "chunks" not in st.session_state:
    st.session_state.chunks = []
if "full_text" not in st.session_state:
    st.session_state.full_text = ""
if "total_pages" not in st.session_state:
    st.session_state.total_pages = 0
if "file_names" not in st.session_state:
    st.session_state.file_names = []

with st.sidebar:
    st.markdown("### ✨ ChatPDF AI")
    if st.button("＋ New Chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.chunks = []
        st.session_state.full_text = ""
        st.session_state.total_pages = 0
        st.session_state.file_names = []
        st.rerun()
    st.divider()
    language = st.selectbox("Response Language", ["English", "Tamil", "Tanglish"])
    if st.session_state.messages:
