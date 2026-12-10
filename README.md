# Polytechnic Student Help & Admissions FAQ Chatbot

A specialized Streamlit chatbot powered by the Google GenAI SDK (`gemini-3.5-flash-lite`) that answers student and prospective applicant questions strictly from official polytechnic handbooks, brochures, syllabi, and FAQ documents.

**Live Demo:** [https://polytechnic-faq-chatbot-lbzbi68bcoizsd9zg29zzs.streamlit.app/](https://polytechnic-faq-chatbot-lbzbi68bcoizsd9zg29zzs.streamlit.app/)

## Key Features

- **Document-Grounded Q&A (Strict System Grounding):** Answers questions strictly from uploaded `.pdf` or `.txt` college documents—or the built-in sample Apex Polytechnic Institute handbook (`sample_polytechnic_faq.txt`) when no files are uploaded—and explicitly states when information is missing from the provided files.
- **Native Scanned & Print-to-PDF Support:** Attempts fast text extraction via `pypdf` first, and automatically falls back to sending raw PDF bytes directly to Gemini (`types.Part.from_bytes(..., mime_type="application/pdf")`) when a PDF has no extractable text layer.
- **Quick FAQ Starters:** Includes 3 one-click starter buttons for common admissions questions (eligibility & documents, diploma programs & fees, and deadlines & scholarships).
- **Cloud-Ready Secrets Handling:** Reads `GEMINI_API_KEY` strictly from `.env` locally and `st.secrets` on Streamlit Community Cloud with no exposed sidebar key input.

## Tech Stack

- **Language:** Python 3.11+
- **Frontend / Web App:** Streamlit
- **LLM SDK:** Google GenAI SDK (`google-genai`, `gemini-3.5-flash-lite`)
- **PDF Parsing:** `pypdf`
- **Configuration:** `python-dotenv`

## Local Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/Raghav-Barot/polytechnic-faq-chatbot.git
   cd polytechnic-faq-chatbot
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   # Windows (PowerShell):
   .\venv\Scripts\Activate.ps1
   # macOS / Linux:
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure your Gemini API key:**
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```

5. **Run the Streamlit app:**
   ```bash
   streamlit run app.py
   ```
