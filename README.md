# RATIO AI — The Citational Legal Engine

A citation-grounded **Legal RAG (Retrieval-Augmented Generation)** application built for Indian legal research, developed for the **GSA Hackathon** by **Team ByteStorm**.

Upload a case brief PDF and RATIO AI retrieves relevant past Indian court judgments from Pinecone, synthesizes a structured legal strategy using **Gemini 2.5 Flash** with strict **Pydantic** schema validation, computes a live retrieval confidence score, and links every cited precedent back to IndianKanoon for independent verification.

---

## Problem

- **Manual precedent research is slow:** Legal teams spend hours reading past judgments to locate relevant precedents for a single brief.
- **Generic LLMs hallucinate citations:** Probabilistic text generation can fabricate cases or statutes without grounding in actual court records.
- **Context disconnect:** General-purpose models lack structured retrieval tied specifically to Indian court judgments.

RATIO AI addresses this by constraining strategy generation to retrieved precedent chunks only—never relying on ungrounded memory.

---

## How It Works

```mermaid
flowchart LR
    A["Case PDF Upload"] --> B["PyPDF2 Extraction (first 5 pages)"]
    B --> C["Gemini Embedding (768-dim)"]
    C --> D["Pinecone Similarity Search (top_k=3)"]
    D --> E["Gemini 2.5 Flash + Pydantic Schema"]
    E --> F["Strategy, Confidence Score & IndianKanoon Links"]
```

1. **Extract** — Parses text from the uploaded PDF server-side via `PyPDF2` (up to 5 pages).
2. **Embed** — Converts the extracted case text into a 768-dimensional semantic vector using `gemini-embedding-001`.
3. **Retrieve** — Queries Pinecone Serverless for the top 3 matching Indian court judgment chunks (`include_metadata=True`).
4. **Generate** — Sends the case text and retrieved precedents to `gemini-2.5-flash` (`temperature=0.2`) with structured JSON output validated by the `LegalStrategy` and `Citation` Pydantic models.
5. **Verify & Export** — Displays a live confidence score, clickable precedent chips and citations linked to IndianKanoon, per-section and full copy-to-clipboard buttons, JSON download, and stateless Base64 PDF report export (`Ratio_Legal_Analysis.pdf`).

---

## Key Features

- **Citation-Grounded Strategy Engine:** Prompts Gemini to cite only the provided `<retrieved_precedents>` and format landmark citations with exact decision dates when available (`LANDMARK_CASE_DATES`, 20 landmark Supreme Court cases).
- **Weighted Retrieval Confidence Score (0–100%):**
  $$\text{Score} = (0.50 \times \text{Avg. Similarity}) + (0.30 \times \text{Coverage}) + (0.20 \times \text{Citation Completeness})$$
  Mapped to **High trust** (`>= 71%`), **Moderate trust** (`41–70%`), and **Exercise caution** (`< 41%`).
- **Live System Health Check:** Sidebar control pings both Gemini (test embedding) and Pinecone (`describe_index_stats()`) to report connection status and total vector count.
- **Zero-Key Frontend / Secret Isolation:** Credentials are loaded strictly from environment variables (`.env`) or Streamlit Community Cloud Secrets (`st.secrets`).
- **Multi-Format Export:** One-click copy (per section or complete analysis), downloadable JSON (`ratio_legal_strategy.json`), and Base64 PDF export (`Ratio_Legal_Analysis.pdf`).

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| Frontend | Streamlit |
| Vector Database | Pinecone Serverless (768-dim cosine similarity) |
| Embeddings | `gemini-embedding-001` (`output_dimensionality=768`) |
| LLM | `gemini-2.5-flash` |
| Schema Validation | Pydantic v2 (`google-genai` structured JSON output) |
| PDF Parsing & Export | `PyPDF2` (input), `fpdf` (report generation) |
| Dataset | [`opennyaiorg/InJudgements_dataset`](https://huggingface.co/datasets/opennyaiorg/InJudgements_dataset) (Indian court judgments, 1950–2017, sourced from IndianKanoon) |

---

## Repository Structure

```text
GSA_ByteStorm/
├── app.py              # Streamlit UI, custom styling, PDF export, clipboard actions
├── rag_engine.py       # RAGEngine class, Pydantic schemas, Pinecone & Gemini integration
├── seed_db.py          # One-time ingestion pipeline (Hugging Face -> chunk -> embed -> Pinecone)
├── requirements.txt    # Python dependencies (includes `datasets` for seed_db.py)
├── .env.example        # Environment variable template (safe placeholders only)
├── .gitignore          # Excludes secrets, virtual environments, caches, and local DBs
└── README.md
```

---

## Local Setup

### Prerequisites

- Python 3.10+
- A **Google Gemini API key**
- A **Pinecone** account and a **768-dimension** serverless index (cosine metric)
- A **Hugging Face token** *(only required if populating a new Pinecone index via `seed_db.py`)*

### 1. Clone and install dependencies

```powershell
git clone https://github.com/itsabhi1030/GSA_ByteStorm.git
cd GSA_ByteStorm
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(On macOS/Linux, activate the virtual environment with `source venv/bin/activate`.)*

### 2. Configure environment variables

Copy `.env.example` to `.env` and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

| Variable | Required For | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | `app.py`, `seed_db.py` | Google Gemini API key for embeddings and generation |
| `PINECONE_API_KEY` | `app.py`, `seed_db.py` | Pinecone API key |
| `PINECONE_INDEX_NAME` | `app.py`, `seed_db.py` | Name of your 768-dim Pinecone index |
| `HF_TOKEN` | `seed_db.py` only | Hugging Face token to load `opennyaiorg/InJudgements_dataset` |

### 3. (Optional) Seed the Pinecone index

Skip this step if your Pinecone index is already populated. Otherwise, ensure `HF_TOKEN` is set in `.env` and run:

```powershell
python seed_db.py
```

`seed_db.py` downloads `opennyaiorg/InJudgements_dataset`, chunks each judgment into 1,000-character segments with 200-character overlap, embeds chunks with `gemini-embedding-001` (768-dim), attaches metadata (`title`, `text`, `case_type`, `court`, `ik_url`, `chunk_index`, `source`, `exact_date`), and upserts in batches of 50 vectors with rate-limit pauses (`SLEEP_SECS = 1.5`).

### 4. Launch the app

```powershell
streamlit run app.py
```

Open the local URL printed by Streamlit, click **Check System Status** in the sidebar to confirm live Gemini and Pinecone connectivity, upload a case PDF, and click **Generate Legal Strategy**.

---

## Deploying on Streamlit Community Cloud

1. Push/connect this repository (`main` branch) in Streamlit Community Cloud with `app.py` as the main file path.
2. Add the following keys under **App Settings → Secrets** (TOML format):
   ```toml
   GEMINI_API_KEY = "your_gemini_api_key_here"
   PINECONE_API_KEY = "your_pinecone_api_key_here"
   PINECONE_INDEX_NAME = "your_pinecone_index_name_here"
   ```
3. `rag_engine.py` reads credentials from `os.environ` first and falls back to `st.secrets`.

---

## Current Limitations & Roadmap

**Current limitations:**
- Extracts text from the first **5 pages** of uploaded PDFs (`max_pages=5`) and requires machine-readable text (no OCR yet for scanned filings).
- UI citation links currently route to **IndianKanoon search URLs** built from case titles rather than the direct `ik_url` field stored in Pinecone metadata.
- `exact_date` lookup covers **20 landmark Supreme Court cases** via `LANDMARK_CASE_DATES`.
- PDF export via `fpdf` replaces non-`latin-1` characters during report generation.

**Planned roadmap:**
- OCR support for scanned Indian court records
- Direct `ik_url` citation linking
- Drafting agent for notices and bail applications grounded in retrieved precedents
- Expanded coverage across High Courts, NCLT, and tax tribunals

---

## Team ByteStorm (GSA Hackathon)

- Mantra Khandelwal
- Shubham Jain
- Pranav Nandwana
- Abhishek Sahoo

---

## Disclaimer

RATIO AI is an AI-assisted legal research prototype built for hackathon demonstration purposes. It does not constitute legal advice—all generated analysis and citations should be independently verified against official court records before use or filing.
