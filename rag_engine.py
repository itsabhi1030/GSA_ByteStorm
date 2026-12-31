import os
import json
import streamlit as st
from typing import List, Dict, Any
from pydantic import BaseModel, Field
import PyPDF2
from google import genai
from google.genai import types
from pinecone import Pinecone
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Pydantic models for structured output from Gemini
class Citation(BaseModel):
    source_case: str = Field(description="The name of the precedent case cited.")
    relevance: str = Field(description="How this precedent applies to the current case.")

class LegalStrategy(BaseModel):
    case_summary: str = Field(description="A concise summary of the current case.")
    key_legal_issues: List[str] = Field(description="The main legal questions or disputes.")
    relevant_precedents: List[str] = Field(description="List of relevant past cases found in the knowledge base.")
    winning_strategy: str = Field(description="The recommended arguments or strategy to win the case based on precedents.")
    risk_factors: List[str] = Field(description="Potential weaknesses or counter-arguments to anticipate.")
    citations: List[Citation] = Field(description="Exact citations linked to the original texts to prevent AI hallucination.")

class RAGEngine:
    def __init__(self):
        """Initializes the RAG Engine, setting up Pinecone and Gemini client."""
        def get_cred(key):
            val = os.environ.get(key)
            if not val:
                try:
                    val = st.secrets.get(key)
                except Exception:
                    pass
            return val

        gemini_api_key = get_cred("GEMINI_API_KEY")
        if not gemini_api_key:
            raise ValueError("GEMINI_API_KEY not set in environment or Streamlit Secrets.")
        
        # Explicitly configure the client with the retrieved key
        self.ai_client = genai.Client(api_key=gemini_api_key)

        pinecone_api_key = get_cred("PINECONE_API_KEY")
        pinecone_index_name = get_cred("PINECONE_INDEX_NAME")

        if not pinecone_api_key or not pinecone_index_name:
            raise ValueError("Pinecone credentials missing. Please configure them in the .env file or Streamlit Secrets.")

        self.pc = Pinecone(api_key=pinecone_api_key)
        self.index = self.pc.Index(pinecone_index_name)
        self.index_name = pinecone_index_name

    def health_check(self) -> Dict:
        """Returns live status of Pinecone and Gemini connections for sidebar display."""
        status = {"pinecone": False, "gemini": False, "index_name": self.index_name, "vector_count": 0}
        try:
            stats = self.index.describe_index_stats()
            status["pinecone"] = True
            status["vector_count"] = stats.total_vector_count
        except Exception as e:
            status["pinecone_error"] = str(e)
            
        try:
            self.ai_client.models.embed_content(
                model="gemini-embedding-001",
                contents="test",
                config=types.EmbedContentConfig(output_dimensionality=768)
            )
            status["gemini"] = True
        except Exception as e:
            status["gemini_error"] = str(e)
            
        return status

    def extract_text_from_pdf(self, file_path_or_file_obj, max_pages=5) -> str:
        """Safely reads an uploaded PDF and extracts text, limited to max_pages."""
        try:
            reader = PyPDF2.PdfReader(file_path_or_file_obj)
            extracted_text = ""
            pages_to_read = min(len(reader.pages), max_pages)
            for page_num in range(pages_to_read):
                page = reader.pages[page_num]
                text = page.extract_text()
                if text:
                    extracted_text += text + "\n"
            result_text = extracted_text.strip()
            word_count = len(result_text.split())
            print(f"\n[PDF PARSER] ✅ Pages read: {pages_to_read} | Total words extracted: {word_count:,}")
            return result_text
        except Exception as e:
            raise Exception(f"Failed to parse PDF: {str(e)}")

    def _retrieve_relevant_cases(self, current_case_text: str, top_k: int = 3) -> List[Dict]:
        """Generates an embedding for the current case and queries Pinecone for precedents."""
        try:
            embedding_response = self.ai_client.models.embed_content(
                model='gemini-embedding-001',
                contents=current_case_text,
                config=types.EmbedContentConfig(output_dimensionality=768)
            )
            query_vector = embedding_response.embeddings[0].values
            print(f"\n[EMBEDDING] ✅ 768-dimensional query vector generated successfully.")

            results = self.index.query(
                vector=query_vector,
                top_k=top_k,
                include_metadata=True
            )

            match_count = len(results.matches)
            print(f"[PINECONE]  ✅ Query complete: {match_count} match(es) returned.")
            for i, match in enumerate(results.matches):
                print(f"             Match {i+1}: score={round(float(match.score), 4)} | id={match.id}")

            retrieved_cases = []
            for match in results.matches:
                case_info = {
                    "text": match.metadata.get("text", "No text provided."),
                    "metadata": match.metadata,
                    "id": match.id,
                    # Capture similarity score per match for frontend UI
                    "score": round(float(match.score), 4),
                    # Pull exact_date from metadata for UI chips and prompt context
                    "exact_date": match.metadata.get("exact_date", ""),
                }
                retrieved_cases.append(case_info)
            return retrieved_cases

        except Exception as e:
            print(f"Error retrieving cases from Pinecone: {e}")
            return []

    def compute_confidence_score(
        self,
        retrieved_cases: List[Dict],
        citations: List[Any],
        top_k: int = 3,
    ) -> float:
        """
        Calculates a confidence score (0.0 - 100.0) based on:
          A. Retrieval Quality (50%): average cosine similarity of retrieved cases
          B. Coverage (30%): share of the top_k slots filled
          C. Output Completeness (20%): share of citations returned by Gemini (capped at top_k)
        """
        # Component A: average similarity score across retrieved cases
        if retrieved_cases:
            avg_similarity = sum(c.get("score", 0.0) for c in retrieved_cases) / len(retrieved_cases)
        else:
            avg_similarity = 0.0

        # Component B: fraction of top_k slots that were filled
        coverage = len(retrieved_cases) / top_k

        # Component C: fraction of citations produced (capped at top_k)
        citation_count = min(len(citations) if citations else 0, top_k)
        completeness = citation_count / top_k

        # Weighted sum → percentage, clamped to [0, 100]
        raw_score = (avg_similarity * 0.50) + (coverage * 0.30) + (completeness * 0.20)
        return round(min(max(raw_score * 100, 0.0), 100.0), 1)

    def analyze_legal_strategy(self, current_case_text: str) -> dict:
        """Retrieves relevant precedents and builds a structured LLM strategy prompt."""
        # 1. Retrieve the top relevant past cases from Pinecone
        retrieved_cases = self._retrieve_relevant_cases(current_case_text, top_k=3)

        precedents_context = ""
        if not retrieved_cases:
            precedents_context = "No relevant precedents found in the knowledge base."
        else:
            for i, case in enumerate(retrieved_cases):
                title = case['metadata'].get('title', 'Unknown Case Title')
                exact_date = case.get('exact_date', '')
                text = case['text']
                # Include exact_date in the section header so Gemini sees it
                date_suffix = f" ({exact_date})" if exact_date else ""
                precedents_context += f"\n--- Precedent: {title}{date_suffix} ---\n{text}\n"

        # 2. Build the prompt
        print(f"\n[GEMINI]    ⚡ Compiling prompt and sending to Gemini 2.5 Flash...")
        prompt = f"""
        You are a Senior Legal Assistant advising an Indian lawyer.

        We have a new case coming in. Here is the text of the new case:
        <current_case>
        {current_case_text}
        </current_case>

        I have searched our internal knowledge base of past Court Orders and found the following relevant precedents:
        <retrieved_precedents>
        {precedents_context}
        </retrieved_precedents>

        Your task is to analyze the current case in light of the retrieved precedents.
        Extract the winning arguments and losing arguments. Provide exact citations linked to the original texts of the retrieved precedents to prevent hallucination.
        Never hallucinate. If a precedent does not apply, explain why. Only use the provided <retrieved_precedents>.
        When providing exact citations, format the source case name to include the exact date, e.g., 'Shreya Singhal v. Union of India on March 24, 2015'.
        """

        # 3. Call Gemini 2.5 Flash
        try:
            response = self.ai_client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=LegalStrategy,
                    temperature=0.2,
                )
            )
        except Exception as e:
            raise Exception(f"Failed to generate strategy from LLM: {str(e)}")

        print(f"[GEMINI]    ✅ Response received from Gemini 2.5 Flash.")

        # 4. Parse response and enrich with metadata
        result = json.loads(response.text)

        # Attach retrieved case metadata (including exact_date) for UI chips
        result["_retrieved_cases"] = [
            {
                "title": c["metadata"].get("title", "Unknown"),
                "score": c["score"],
                "exact_date": c.get("exact_date", ""),
            }
            for c in retrieved_cases
        ]

        # Compute and attach confidence score
        result["confidence_score"] = self.compute_confidence_score(
            retrieved_cases=retrieved_cases,
            citations=result.get("citations", []),
            top_k=3,
        )

        return result


# =============================================================================
# MODULE-LEVEL SINGLETON
# =============================================================================

ENGINE_ERROR = None

def _init_engine():
    global ENGINE_ERROR
    try:
        return RAGEngine()
    except Exception as e:
        ENGINE_ERROR = str(e)
        return None

engine = _init_engine()
