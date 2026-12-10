import io
import os
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader

APP_DIR = Path(__file__).resolve().parent
SAMPLE_FAQ_PATH = APP_DIR / "sample_polytechnic_faq.txt"

load_dotenv(dotenv_path=APP_DIR / ".env", override=True)

DEFAULT_MODELS = [
    "gemini-3.5-flash-lite",
]

SAMPLE_FAQS = [
    "What are the eligibility criteria and required documents for admission?",
    "Which diploma programs are offered and what is the fee structure?",
    "What are the key admission deadlines and scholarship options?",
]

STRICT_SYSTEM_INSTRUCTION = """You are the Polytechnic Student Help & Admissions FAQ Assistant.
Your job is to help prospective and current polytechnic students by answering questions strictly and accurately using ONLY the uploaded reference documents provided below.

Rules:
1. Base every answer solely on facts explicitly stated in the uploaded documents.
2. Never guess, extrapolate, or use external knowledge for dates, fees, eligibility rules, seat intakes, syllabus details, or campus policies.
3. If the requested information is not present in the provided files—or if no documents have been uploaded yet—clearly state that the information is not in the provided documents and advise the student to upload the relevant brochure/FAQ or contact the polytechnic admissions office.
4. Keep answers clear, well-structured, and student-friendly, citing the source filename when helpful."""


def get_api_key() -> str:
    """Read GEMINI_API_KEY strictly from .env / environment or Streamlit secrets."""
    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    if env_key and env_key != "YOUR_API_KEY_HERE":
        return env_key

    try:
        secret_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if secret_key and secret_key != "YOUR_API_KEY_HERE":
            return secret_key
    except Exception:
        pass

    return ""


def extract_file_content(uploaded_file) -> tuple[str, bytes | None]:
    """Extract text from PDF/TXT or return raw bytes for image/print-to-PDF files."""
    filename = uploaded_file.name.lower()
    uploaded_file.seek(0)
    pdf_bytes = uploaded_file.getvalue()

    if filename.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(page_text.strip() for page_text in pages if page_text.strip())
        if text:
            return text, None
        return "", pdf_bytes

    if filename.endswith(".txt"):
        return pdf_bytes.decode("utf-8", errors="replace").strip(), None

    raise ValueError(f"Unsupported file type: {uploaded_file.name}")


def extract_documents_context(
    uploaded_files,
) -> tuple[str, list[tuple[str, bytes]], list[str], list[str]]:
    """Extract text or native PDF bytes from uploaded files."""
    if not uploaded_files:
        return "", [], [], []

    sections: list[str] = []
    native_pdfs: list[tuple[str, bytes]] = []
    loaded_files: list[str] = []
    errors: list[str] = []

    for uploaded_file in uploaded_files:
        try:
            text, native_pdf_bytes = extract_file_content(uploaded_file)
            if text:
                sections.append(f"--- DOCUMENT: {uploaded_file.name} ---\n{text}")
                loaded_files.append(f"{uploaded_file.name} ({len(text):,} chars)")
            elif native_pdf_bytes is not None:
                native_pdfs.append((uploaded_file.name, native_pdf_bytes))
                loaded_files.append(
                    f"{uploaded_file.name} (native PDF, {len(native_pdf_bytes):,} bytes)"
                )
            else:
                errors.append(f"No readable text found in `{uploaded_file.name}`.")
        except Exception as exc:
            errors.append(f"Could not read `{uploaded_file.name}`: {exc}")

    return "\n\n".join(sections), native_pdfs, loaded_files, errors


def load_sample_handbook() -> tuple[str, str]:
    """Load the bundled Apex Polytechnic sample handbook if present."""
    if not SAMPLE_FAQ_PATH.is_file():
        return "", ""
    text = SAMPLE_FAQ_PATH.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return "", ""
    section = f"--- DOCUMENT: {SAMPLE_FAQ_PATH.name} ---\n{text}"
    label = f"{SAMPLE_FAQ_PATH.name} ({len(text):,} chars)"
    return section, label


def resolve_knowledge_base(
    uploaded_files,
    include_sample: bool = False,
) -> tuple[str, list[tuple[str, bytes]], list[str], list[str], bool]:
    """Build document context from uploads, falling back to the sample handbook."""
    document_context, native_pdfs, loaded_files, file_errors = extract_documents_context(
        uploaded_files
    )

    if not uploaded_files or include_sample:
        sample_section, sample_label = load_sample_handbook()
        if sample_section:
            document_context = (
                f"{sample_section}\n\n{document_context}".strip()
                if document_context
                else sample_section
            )
            loaded_files = [sample_label, *loaded_files]
            return document_context, native_pdfs, loaded_files, file_errors, True

    return document_context, native_pdfs, loaded_files, file_errors, False


def build_system_instruction(document_context: str, has_native_pdfs: bool = False) -> str:
    """Combine strict grounding rules with extracted document text or native PDF note."""
    if document_context and has_native_pdfs:
        return (
            f"{STRICT_SYSTEM_INSTRUCTION}\n\nUPLOADED REFERENCE DOCUMENTS:\n"
            f"{document_context}\n\n"
            "[Additional native PDF document(s) are attached directly in the conversation.]"
        )
    if document_context:
        return f"{STRICT_SYSTEM_INSTRUCTION}\n\nUPLOADED REFERENCE DOCUMENTS:\n{document_context}"
    if has_native_pdfs:
        return (
            f"{STRICT_SYSTEM_INSTRUCTION}\n\nUPLOADED REFERENCE DOCUMENTS:\n"
            "[Native PDF document(s) attached directly in the conversation.]"
        )
    return (
        f"{STRICT_SYSTEM_INSTRUCTION}\n\n"
        "UPLOADED REFERENCE DOCUMENTS:\n[No documents have been uploaded yet.]"
    )


def build_contents(
    messages: list[dict[str, str]],
    native_pdfs: list[tuple[str, bytes]] | None = None,
) -> list[types.Content]:
    """Convert Streamlit chat history and native PDF bytes into Gemini Content objects."""
    contents: list[types.Content] = []
    attached_pdfs = False

    for message in messages:
        role = "user" if message["role"] == "user" else "model"
        parts: list[types.Part] = []

        if role == "user" and native_pdfs and not attached_pdfs:
            for filename, pdf_bytes in native_pdfs:
                parts.append(types.Part.from_text(text=f"Attached PDF document: {filename}"))
                parts.append(types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"))
            attached_pdfs = True

        parts.append(types.Part.from_text(text=message["content"]))
        contents.append(types.Content(role=role, parts=parts))

    return contents


def stream_gemini_response(
    client: genai.Client,
    model: str,
    messages: list[dict[str, str]],
    system_instruction: str,
    native_pdfs: list[tuple[str, bytes]] | None = None,
):
    """Yield text chunks from the Gemini streaming API."""
    config = types.GenerateContentConfig(system_instruction=system_instruction)
    response = client.models.generate_content_stream(
        model=model,
        contents=build_contents(messages, native_pdfs=native_pdfs),
        config=config,
    )
    for chunk in response:
        if chunk.text:
            yield chunk.text


def main() -> None:
    st.set_page_config(
        page_title="Polytechnic Student Help & Admissions FAQ",
        page_icon="🎓",
        layout="centered",
    )
    st.title("🎓 Polytechnic Student Help & Admissions FAQ")
    st.markdown(
        "Get instant answers on polytechnic admissions, diploma programs, syllabus details, "
        "fees, and student services—preloaded with the **Apex Polytechnic Institute** sample "
        "handbook, or grounded strictly in the PDF/TXT documents you upload in the sidebar."
    )

    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "native_pdfs" not in st.session_state:
        st.session_state.native_pdfs = []

    with st.sidebar:
        st.header("Admissions Knowledge Base")
        uploaded_files = st.file_uploader(
            "Upload college documents (PDF or TXT)",
            type=["pdf", "txt"],
            accept_multiple_files=True,
            help="Upload a college brochure, syllabus, handbook, or admissions FAQ.",
        )
        include_sample = (
            st.checkbox("Also include sample Apex Polytechnic handbook", value=False)
            if uploaded_files
            else False
        )
        (
            document_context,
            native_pdfs,
            loaded_files,
            file_errors,
            sample_active,
        ) = resolve_knowledge_base(uploaded_files, include_sample=include_sample)
        st.session_state.native_pdfs = native_pdfs

        if loaded_files:
            st.success(f"Loaded {len(loaded_files)} document(s):")
            for item in loaded_files:
                st.caption(f"• {item}")

        if not uploaded_files and sample_active:
            st.info(
                "Sample handbook (`sample_polytechnic_faq.txt`) is active as the default "
                "knowledge base. Upload your own PDF/TXT files above to replace or add to it."
            )
        elif not loaded_files:
            st.info("Upload one or more PDF/TXT files to provide admissions context.")

        for err in file_errors:
            st.warning(err)

        st.divider()
        st.subheader("Model Settings")
        model = st.selectbox("Model", options=DEFAULT_MODELS, index=0)
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

    api_key = get_api_key()
    if not api_key:
        st.warning(
            "Missing `GEMINI_API_KEY`. Set it in `.env` for local runs or in "
            "`st.secrets` for Streamlit Community Cloud."
        )

    st.caption("Quick FAQ starters:")
    cols = st.columns(len(SAMPLE_FAQS))
    selected_faq = None
    for idx, (col, question) in enumerate(zip(cols, SAMPLE_FAQS)):
        if col.button(question, key=f"faq_starter_{idx}", use_container_width=True):
            selected_faq = question

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    chat_prompt = st.chat_input("Ask about admissions, courses, fees, or campus rules...")
    prompt = selected_faq or chat_prompt

    if prompt:
        if not api_key:
            st.error(
                "Missing `GEMINI_API_KEY`. Add it to `.env` or `st.secrets` before chatting."
            )
            return

        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            try:
                client = genai.Client(api_key=api_key)
                system_instruction = build_system_instruction(
                    document_context,
                    has_native_pdfs=bool(st.session_state.native_pdfs),
                )
                reply = st.write_stream(
                    stream_gemini_response(
                        client=client,
                        model=model,
                        messages=st.session_state.messages,
                        system_instruction=system_instruction,
                        native_pdfs=st.session_state.native_pdfs,
                    )
                )
                st.session_state.messages.append({"role": "assistant", "content": reply})
            except Exception as exc:
                st.error(f"Failed to generate response: {exc}")


if __name__ == "__main__":
    main()
