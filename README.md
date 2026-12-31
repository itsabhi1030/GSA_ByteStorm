# RATIO AI

RATIO AI is a legal research tool for Indian case briefs, built by Team ByteStorm for the GSA Hackathon.

Upload a case PDF and the app pulls similar past Indian court judgments from Pinecone, uses Gemini 2.5 Flash to draft a structured legal strategy (case summary, key issues, arguments, risks, and citations), calculates a retrieval confidence score, and links every cited case to IndianKanoon so you can verify it directly.

## Why we built it

Finding relevant precedents for a new brief usually means spending hours scanning past judgments by hand. General-purpose AI chatbots can speed up reading, but they often invent case citations or mix in foreign legal context that does not apply in Indian courts.

RATIO AI uses Retrieval-Augmented Generation (RAG) to narrow the problem: before generating anything, it searches a Pinecone index of Indian court judgments and tells Gemini to cite only the passages returned by that search.

## How it works

```mermaid
flowchart LR
    A["Case PDF"] --> B["PyPDF2 text extraction (first 5 pages)"]
    B --> C["Gemini embedding-001 (768-dim vector)"]
    C --> D["Pinecone cosine search (top 3 matches)"]
    D --> E["Gemini 2.5 Flash with Pydantic schema"]
    E --> F["Strategy, confidence score, and IndianKanoon links"]
```

1. **Extract:** `PyPDF2` reads text from up to the first 5 pages of the uploaded PDF.
2. **Embed:** `gemini-embedding-001` turns that text into a 768-dimensional vector.
3. **Retrieve:** Pinecone returns the top 3 closest judgment chunks along with their metadata.
4. **Generate:** `gemini-2.5-flash` (temperature `0.2`) analyzes the brief against those retrieved passages and outputs structured JSON validated by Pydantic (`LegalStrategy` and `Citation`).
5. **Verify and export:** The dashboard displays clickable precedent chips, linked citations, a confidence score, copy-to-clipboard actions, JSON download (`ratio_legal_strategy.json`), and a PDF report export (`Ratio_Legal_Analysis.pdf`).

## Key features

- **Grounded citations:** Prompts restrict Gemini to the retrieved judgment passages and include exact decision dates for 20 landmark Supreme Court cases via `LANDMARK_CASE_DATES`.
- **Transparent confidence score (0-100%):** Weighted from average Pinecone similarity (50%), how many of the `top_k=3` slots returned matches (30%), and how many citations Gemini generated (20%). Scores map to *High trust* (`71%+`), *Moderate trust* (`41-70%`), and *Exercise caution* (`< 41%`).
- **Live health check:** The sidebar pings both Gemini and Pinecone on demand and shows the current index vector count.
- **Keep credentials out of the UI:** Keys are read from `.env` locally or from Streamlit Secrets (`st.secrets`) in cloud deployments.
- **Easy sharing:** Copy individual sections or the full analysis to your clipboard, download the raw JSON, or export a clean PDF report via a Base64 download link (avoids Streamlit rerun resets).

## Tech stack

| Component | Used in this project |
| --- | --- |
| Frontend | Streamlit |
| Vector database | Pinecone Serverless (768-dim, cosine metric) |
| Embeddings | `gemini-embedding-001` (`output_dimensionality=768`) |
| LLM | `gemini-2.5-flash` |
| Structured output | Pydantic v2 via `google-genai` |
| PDF handling | `PyPDF2` (parsing) and `fpdf` (report export) |
| Source dataset | [`opennyaiorg/InJudgements_dataset`](https://huggingface.co/datasets/opennyaiorg/InJudgements_dataset) (Indian court judgments from 1950-2017 via IndianKanoon) |

## Repository layout

```text
GSA_ByteStorm/
├── app.py              Streamlit dashboard, styling, PDF export, and clipboard helpers
├── rag_engine.py       RAGEngine class, Pydantic models, Pinecone and Gemini calls
├── seed_db.py          One-time ingestion script (Hugging Face -> chunk -> embed -> Pinecone)
├── requirements.txt    Python dependencies (includes `datasets` for seed_db.py)
├── .env.example        Template showing the required environment variables
├── .gitignore          Keeps secrets, virtualenvs, caches, and local databases out of Git
└── README.md
```

## Running locally

You will need Python 3.10+, a Google Gemini API key, and a Pinecone account with a 768-dimension cosine index. A Hugging Face token is only required if you are populating a fresh Pinecone index yourself.

### 1. Clone and install dependencies

```powershell
git clone https://github.com/itsabhi1030/GSA_ByteStorm.git
cd GSA_ByteStorm
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On macOS or Linux, activate the virtual environment with `source venv/bin/activate`.

### 2. Add your API keys

Copy `.env.example` to `.env` and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

| Variable | Needed for | Notes |
| --- | --- | --- |
| `GEMINI_API_KEY` | `app.py`, `seed_db.py` | Google Gemini API key for embeddings and generation |
| `PINECONE_API_KEY` | `app.py`, `seed_db.py` | Pinecone API key |
| `PINECONE_INDEX_NAME` | `app.py`, `seed_db.py` | Name of your 768-dim Pinecone index |
| `HF_TOKEN` | `seed_db.py` only | Hugging Face token to access `opennyaiorg/InJudgements_dataset` |

### 3. Seed Pinecone (optional)

If your Pinecone index already has vectors, skip straight to step 4. Otherwise, with `HF_TOKEN` set in `.env`:

```powershell
python seed_db.py
```

The script downloads `opennyaiorg/InJudgements_dataset`, splits each judgment into 1,000-character chunks with 200-character overlap, embeds each chunk with `gemini-embedding-001` (768-dim), stores metadata (`title`, `text`, `case_type`, `court`, `ik_url`, `chunk_index`, `source`, `exact_date`), and upserts in batches of 50 with a 1.5-second pause between batches to stay within free-tier rate limits.

### 4. Start the app

```powershell
streamlit run app.py
```

Open the local URL shown in the terminal, click **Check System Status** in the sidebar to verify both Gemini and Pinecone connections, upload a case PDF, and select **Generate Legal Strategy**.

## Deploying to Streamlit Community Cloud

1. Connect this repository (`main` branch) and set `app.py` as the entry point.
2. Under **App Settings > Secrets**, add:
   ```toml
   GEMINI_API_KEY = "your_gemini_api_key_here"
   PINECONE_API_KEY = "your_pinecone_api_key_here"
   PINECONE_INDEX_NAME = "your_pinecone_index_name_here"
   ```

`rag_engine.py` checks `os.environ` first and falls back to `st.secrets`, so the same code works both locally and on Streamlit Cloud.

## Known limitations and next steps

What is still rough in the current build:
- `PyPDF2` reads only the first 5 pages (`max_pages=5`) and expects selectable text (scanned PDFs will need OCR).
- Citation links currently open IndianKanoon search pages built from the case title rather than using the direct `ik_url` field saved in Pinecone metadata.
- The `exact_date` lookup covers 20 landmark Supreme Court cases in `LANDMARK_CASE_DATES`.
- PDF export through `fpdf` replaces non-`latin-1` characters when writing the report.

Planned improvements:
- OCR pipeline for scanned Indian court documents
- Wire up direct `ik_url` links from Pinecone metadata
- Drafting support for legal notices and bail applications grounded in retrieved precedents
- Broader coverage across High Courts, NCLT, and tax tribunals

## Team ByteStorm

Built for the GSA Hackathon by:
- Mantra Khandelwal
- Shubham Jain
- Pranav Nandwana
- Abhishek Sahoo

## Disclaimer

This is a hackathon prototype for legal research assistance, not legal advice. Always verify generated summaries and citations against official court records before relying on them.
