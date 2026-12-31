# =============================================================================
# seed_db.py — RATIO AI
# Ingests opennyaiorg/InJudgements_dataset into Pinecone.
# Most-cited Indian court judgments 1950–2017, all 8 case types.
# Includes IndianKanoon URLs per case for citation verification.
#
# Run once: python seed_db.py
# =============================================================================

import os
import time
from pinecone import Pinecone
from google import genai
from google.genai import types
from dotenv import load_dotenv
from datasets import load_dataset

# =============================================================================
# SECTION 1: LOAD KEYS FROM .env
# =============================================================================

load_dotenv()

PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY")
PINECONE_INDEX   = os.environ.get("PINECONE_INDEX_NAME")
GEMINI_API_KEY   = os.environ.get("GEMINI_API_KEY")
HF_TOKEN         = os.environ.get("HF_TOKEN")

if not PINECONE_API_KEY or not PINECONE_INDEX or not GEMINI_API_KEY:
    raise ValueError(
        "Missing keys in .env — ensure PINECONE_API_KEY, "
        "PINECONE_INDEX_NAME, and GEMINI_API_KEY are all set."
    )

if not HF_TOKEN:
    raise ValueError(
        "HF_TOKEN not found in .env.\n"
        "Get your token at huggingface.co/settings/tokens and add:\n"
        "HF_TOKEN=hf_your_token_here"
    )
# =============================================================================
# SECTION 2: CONNECT
# =============================================================================

print("Connecting to Pinecone and Gemini...")
pc        = Pinecone(api_key=PINECONE_API_KEY)
index     = pc.Index(PINECONE_INDEX)
ai_client = genai.Client(api_key=GEMINI_API_KEY)
print("Connected.\n")

# =============================================================================
# SECTION 3: LOAD DATASET
# opennyaiorg/InJudgements_dataset
# Most-cited Indian court judgments 1950-2017 from IndianKanoon.
# Columns used: Text (full judgment), Titles, Doc_url, Case_Type, Court_Name_Normalized
# =============================================================================

print("Downloading opennyaiorg/InJudgements_dataset from Hugging Face...")
print("(First run downloads the dataset — may take a few minutes)\n")

try:
    ds = load_dataset(
        "opennyaiorg/InJudgements_dataset",
        token=HF_TOKEN,
    )
except Exception as e:
    raise Exception(f"Failed to load dataset: {str(e)}")

data = ds["train"]

# Print what we loaded — verify before wasting any API calls
print(f"Rows loaded   : {len(data)}")
print(f"Columns found : {data.column_names}")
print(f"\nFirst row preview:")
first = data[0]
for col in data.column_names:
    val = str(first.get(col, ""))[:100]
    print(f"  {col}: {val}")
print()

# =============================================================================
# SECTION 4: CHUNKING FUNCTION
# InJudgements provides full judgment text per row.
# Judgments can be 50,000+ characters. We must chunk before embedding.
# Strategy: split into 1000-char chunks with 200-char overlap.
# =============================================================================

def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200):
    """
    Splits a full judgment text into overlapping chunks.
    overlap ensures context isn't lost at chunk boundaries —
    a sentence cut off at the end of chunk N appears at the
    start of chunk N+1 so nothing falls through the cracks.
    """
    chunks = []
    start = 0
    text = text.strip()

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if len(chunk) >= 50:  # skip tiny trailing chunks
            chunks.append(chunk)
        start += chunk_size - overlap  # step forward with overlap

    return chunks

# =============================================================================
# SECTION 5: CONFIGURATION
# =============================================================================

BATCH_SIZE    = 50    # Vectors per Pinecone upsert call
SLEEP_SECS    = 1.5   # Pause between batches — Gemini free tier rate limit
MIN_CHUNK_LEN = 50    # Skip chunks shorter than this

# Lookup table — exact decision dates for landmark Indian cases.
# Used to populate the `exact_date` metadata field so RATIO AI can
# surface date-formatted citations (e.g. "Shreya Singhal v. Union of India on March 24, 2015").
LANDMARK_CASE_DATES = {
    "Shreya Singhal v. Union of India":                    "March 24, 2015",
    "K.S. Puttaswamy v. Union of India":                   "August 24, 2017",
    "Navtej Singh Johar v. Union of India":                "September 6, 2018",
    "Kesavananda Bharati v. State of Kerala":              "April 24, 1973",
    "Maneka Gandhi v. Union of India":                     "January 25, 1978",
    "ADM Jabalpur v. Shivkant Shukla":                     "April 28, 1976",
    "S.R. Bommai v. Union of India":                       "March 11, 1994",
    "Vishaka v. State of Rajasthan":                       "August 13, 1997",
    "M.C. Mehta v. Union of India":                        "December 20, 1986",
    "Indian Young Lawyers Association v. State of Kerala": "September 28, 2018",
    "Joseph Shine v. Union of India":                      "September 27, 2018",
    "Aruna Shanbaug v. Union of India":                    "March 7, 2011",
    "Lily Thomas v. Union of India":                       "July 10, 2013",
    "Subramanian Swamy v. Union of India":                 "May 13, 2016",
    "Indra Sawhney v. Union of India":                     "November 16, 1992",
    "State of Madras v. Champakam Dorairajan":             "April 9, 1951",
    "A.K. Gopalan v. State of Madras":                     "May 19, 1950",
    "Olga Tellis v. Bombay Municipal Corporation":         "July 10, 1985",
    "Hussainara Khatoon v. State of Bihar":                "March 9, 1979",
    "Francis Coralie Mullin v. Union Territory of Delhi":  "January 13, 1981",
}

# =============================================================================
# SECTION 6: MAIN INGESTION LOOP
# For each judgment row:
#   1. Extract full text, title, IK_URL, case_type
#   2. Chunk the full text into 1000-char segments
#   3. For each chunk: embed with Gemini, add to batch
#   4. Every 50 chunks: upsert batch to Pinecone + sleep
# =============================================================================

vectors_batch   = []
total_upserted  = 0
total_skipped   = 0
total_judgments = 0
chunk_counter   = 0

print("Starting ingestion...\n")

for row_idx, row in enumerate(data):

    # Extract fields — use .get() with fallbacks so missing fields never crash
    full_text  = str(row.get("Text", "") or "").strip()
    doc_id     = str(row.get("Titles", "") or f"doc_{row_idx}")
    ik_url     = str(row.get("Doc_url", "") or "")
    case_type  = str(row.get("Case_Type", "") or "Unknown")
    court      = str(row.get("Court_Name_Normalized", "") or "Supreme Court of India")
    # Skip rows with no usable text
    if len(full_text) < MIN_CHUNK_LEN:
        total_skipped += 1
        continue

    total_judgments += 1

    # Chunk the full judgment text
    chunks = chunk_text(full_text, chunk_size=1000, overlap=200)

    for chunk_idx, chunk in enumerate(chunks):

        # Embed this chunk with Gemini
        try:
            embed_response = ai_client.models.embed_content(
                model="gemini-embedding-001",
                contents=chunk,
                config=types.EmbedContentConfig(output_dimensionality=768)
            )
            vector = embed_response.embeddings[0].values

        except Exception as e:
            print(f"  [!] Embed failed row {row_idx} chunk {chunk_idx} — skipping. {e}")
            total_skipped += 1
            continue

        # Package for Pinecone
        # Store IndianKanoon URL in metadata for source verification
        vectors_batch.append({
            "id":     f"{doc_id}_chunk_{chunk_idx}",
            "values": vector,
            "metadata": {
                "title":      doc_id,
                "text":       chunk[:1000],  # Pinecone metadata 40KB limit
                "case_type":  case_type,
                "court":      court,
                "ik_url":     ik_url,        # IndianKanoon direct URL
                "chunk_index": chunk_idx,
                "source":     "opennyaiorg/InJudgements_dataset",
                # Exact decision date — populated for known landmark cases
                "exact_date": next(
                    (date for name, date in LANDMARK_CASE_DATES.items()
                     if name.lower() in doc_id.lower()),
                    ""
                ),
            }
        })
        chunk_counter += 1

        # Upsert when batch is full
        if len(vectors_batch) >= BATCH_SIZE:
            try:
                index.upsert(vectors=vectors_batch)
                total_upserted += len(vectors_batch)
                print(
                    f"  Upserted {total_upserted} chunks | "
                    f"Judgments processed: {total_judgments} / {len(data)} | "
                    f"Row: {row_idx + 1}"
                )
            except Exception as e:
                print(f"  [!] Upsert failed at row {row_idx}: {e}")

            vectors_batch = []
            time.sleep(SLEEP_SECS)

# =============================================================================
# SECTION 7: FLUSH REMAINING CHUNKS
# =============================================================================

if vectors_batch:
    try:
        index.upsert(vectors=vectors_batch)
        total_upserted += len(vectors_batch)
        print(f"  Upserted final batch. Total: {total_upserted}")
    except Exception as e:
        print(f"  [!] Final batch failed: {e}")

# =============================================================================
# SECTION 8: CONFIRMATION
# =============================================================================

print()
print("=" * 60)
print(f"  Judgments processed : {total_judgments}")
print(f"  Total chunks created: {chunk_counter}")
print(f"  Chunks upserted     : {total_upserted}")
print(f"  Chunks skipped      : {total_skipped}")

try:
    stats = index.describe_index_stats()
    print(f"  Vectors in Pinecone : {stats.total_vector_count}")
except Exception:
    pass

print(f"  Index               : {PINECONE_INDEX}")
print("=" * 60)
print("\nRun 'streamlit run app.py' to start the dashboard.")
