import math
import re
from collections import Counter
import streamlit as st
from pypdf import PdfReader
from google import genai

st.set_page_config(page_title="ChatPDF AI", page_icon="✨", layout="centered")

# --- ChatGPT Style Dark Minimal CSS + Rounded Send Button ---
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
        margin-top: 12vh;
        margin-bottom: 0.4rem;
    }
    .welcome-sub {
        text-align: center;
        font-size: 0.95rem;
        color: #9B9B9B;
        margin-bottom: 1.8rem;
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
