import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

# Resolve local configuration relative to this file, so launching Streamlit
# from another working directory does not skip the project-root .env file.
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

from src.search import RAGSearch


st.set_page_config(page_title="Document AI", page_icon="📄", layout="wide")

st.markdown("""
<style>
.block-container { max-width: 1100px; padding-top: 2rem; }
[data-testid="stChatMessage"] { border-radius: 14px; }
</style>
""", unsafe_allow_html=True)

st.title("📄 Document AI")
st.caption("Upload documents and ask questions grounded in their content.")

try:
    GROQ_API_KEY = st.secrets.get("GROQ_API_KEY", "")
except StreamlitSecretNotFoundError:
    # Streamlit raises when no secrets.toml exists, before dict.get can use
    # its default. Local .env / environment configuration should still work.
    GROQ_API_KEY = ""
GROQ_API_KEY = GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")
if not GROQ_API_KEY:
    st.warning("Set GROQ_API_KEY in your environment, project .env file, or Streamlit secrets before starting a chat.")

with st.sidebar:
    st.header("Documents")
    uploaded_files = st.file_uploader(
        "Upload your documents",
        type=["pdf", "txt", "csv", "xlsx", "docx", "json"],
        accept_multiple_files=True,
    )
    st.caption("Supported: PDF, TXT, CSV, XLSX, DOCX, JSON")

    if st.button("Clear chat"):
        st.session_state.messages = []
        st.rerun()

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if uploaded_files:
    temp_root = Path(tempfile.gettempdir()) / "document-ai-streamlit"
    data_dir = temp_root / "data"
    index_dir = temp_root / "faiss_store"
    data_dir.mkdir(parents=True, exist_ok=True)
    index_dir.mkdir(parents=True, exist_ok=True)

    upload_signature = "|".join(
        f"{uploaded.name}:{uploaded.size}" for uploaded in uploaded_files
    )

    if st.session_state.get("upload_signature") != upload_signature:
        with st.spinner("Processing documents and creating the search index..."):
            for stored_file in data_dir.iterdir():
                if stored_file.is_file():
                    stored_file.unlink()

            for uploaded in uploaded_files:
                safe_name = "_".join(uploaded.name.split())
                (data_dir / safe_name).write_bytes(uploaded.getbuffer())

            os.environ["GROQ_API_KEY"] = GROQ_API_KEY

            try:
                st.session_state.rag = RAGSearch(
                    persist_dir=str(index_dir),
                    data_dir=str(data_dir),
                )
                st.session_state.upload_signature = upload_signature
                st.success(f"Ready: {len(uploaded_files)} document(s) indexed.")
            except Exception as error:
                st.error("Unable to process the uploaded documents.")
                st.caption(str(error))

elif "rag" in st.session_state:
    st.info("Upload one or more documents to begin.")

query = st.chat_input("Ask a question about your documents")

if query:
    if not GROQ_API_KEY:
        st.error("A Groq API key is required.")
    elif "rag" not in st.session_state:
        st.error("Upload at least one document first.")
    else:
        st.session_state.messages.append({"role": "user", "content": query})
        with st.chat_message("user"):
            st.markdown(query)

        with st.chat_message("assistant"):
            with st.spinner("Searching documents..."):
                try:
                    answer = st.session_state.rag.search_and_summarize(query, top_k=5)
                    st.markdown(answer)
                    st.session_state.messages.append({"role": "assistant", "content": answer})
                except Exception:
                    st.error("Search failed. Please verify the API key and try again.")
