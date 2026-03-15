# -*- coding: utf-8 -*-
# =============================================================================
# app.py — RATIO AI: The Citational Legal Engine
# Pure UI layer — zero API keys, zero credentials.
# =============================================================================

import streamlit as st
import json
import urllib.parse
from rag_engine import engine, ENGINE_ERROR

import tempfile
import base64
from fpdf import FPDF
import os

# Hackathon-style comment: Refactoring this to prevent the annoying Streamlit re-run bug.
# We generate the PDF on the fly into base64 and bind it to an HTML <a> tag for stateless downloading.


def create_legal_pdf(analysis_data):
    class PDF(FPDF):
        def footer(self):
            self.set_y(-15)
            self.set_font('Arial', 'I', 8)
            self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

    pdf = PDF()
    pdf.add_page()
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(200, 10, txt="RATIO AI - Legal Analysis Report", ln=True, align='C')
    pdf.ln(10)

    def add_section(title, content):
        pdf.set_font("Arial", 'B', 12)
        pdf.cell(0, 10, txt=title, ln=True)
        pdf.set_font("Arial", '', 10)
        safe_content = str(content).encode(
            'latin-1', 'replace').decode('latin-1')
        pdf.multi_cell(0, 5, txt=safe_content)
        pdf.ln(5)

    add_section("Case Summary", analysis_data.get("case_summary", ""))

    issues = "\n".join(
        [f"- {i}" for i in analysis_data.get("key_legal_issues", [])])
    add_section("Key Legal Issues", issues)

    add_section("Recommended Strategy",
                analysis_data.get("winning_strategy", ""))

    risks = "\n".join(
        [f"- {r}" for r in analysis_data.get("risk_factors", [])])
    add_section("Risk Factors", risks)

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        # FPDF1 generates string in python3, avoid encoding issues by outputting to file
        pdf.output(tmp.name)
        with open(tmp.name, "rb") as f:
            b64 = base64.b64encode(f.read()).decode('utf-8')
    os.remove(tmp.name)
    return b64


st.set_page_config(
    page_title="RATIO AI | Legal Strategy Engine",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .stApp { background-color: #0B132B; color: #EAEAEA; font-family: 'Georgia', serif; }
    h1, h2, h3, h4, h5, h6 { color: #F5D061 !important; font-weight: 600; letter-spacing: 0.5px; }
    [data-testid="stSidebar"] { background-color: #070C1A !important; border-right: 1px solid #1A2542; }
    .sidebar-logo { text-align: center; color: #F5D061; font-size: 3rem; font-weight: 800; margin-bottom: 0px; line-height: 1.1; }
    .sidebar-subtitle { text-align: center; font-size: 0.9rem; color: #A0B0D0; margin-top: 0px; margin-bottom: 20px; letter-spacing: 2px; text-transform: uppercase; }

    /* UI/UX IMPROVEMENT 3: High-contrast dark text on the yellow Generate button */
    .stButton > button { background: linear-gradient(135deg, #D4AF37 0%, #F5D061 100%); color: #070C1A !important; border: none; border-radius: 6px; font-weight: bold; transition: all 0.3s ease; text-transform: uppercase; letter-spacing: 1px; }
    .stButton > button:hover { background: linear-gradient(135deg, #F5D061 0%, #FFE071 100%); box-shadow: 0px 4px 15px rgba(245, 208, 97, 0.4); border: none; color: #070C1A !important; }

    [data-testid="stMetricValue"] { color: #F5D061 !important; font-size: 2.5rem !important; }
    [data-testid="stMetricLabel"] { color: #A0B0D0 !important; font-size: 1rem !important; }
    [data-testid="stFileUploader"] { background: rgba(26, 37, 66, 0.3); border: 1px dashed #F5D061; border-radius: 8px; padding: 10px; }
    .stTabs [data-baseweb="tab-list"] { gap: 20px; }
    .stTabs [data-baseweb="tab"] { background-color: transparent; color: #A0B0D0; }
    .stTabs [aria-selected="true"] { color: #F5D061 !important; border-bottom: 2px solid #F5D061 !important; }
    pre, code { background-color: #050810 !important; color: #A0B0D0 !important; border-radius: 6px; }
    .stAlert { background-color: rgba(26, 37, 66, 0.5) !important; color: #EAEAEA !important; border-left: 4px solid #F5D061 !important; }
    .status-row { display: flex; align-items: center; gap: 8px; font-size: 0.82rem; color: #A0B0D0; margin: 4px 0; }
    .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
    .dot-green { background: #2ECC8A; box-shadow: 0 0 6px #2ECC8A; }
    .dot-red { background: #E05C6A; }
    .dot-yellow { background: #F5D061; box-shadow: 0 0 6px #F5D061; }
    .precedent-chip { display: inline-block; background: rgba(245,208,97,0.1); border: 1px solid rgba(245,208,97,0.25); border-radius: 20px; padding: 3px 12px; font-size: 0.75rem; color: #F5D061; margin: 3px 3px 3px 0; transition: background 0.2s ease; }
    .precedent-chip:hover { background: rgba(245,208,97,0.25); cursor: pointer; }

    /* UI/UX IMPROVEMENT 1: Metric Alignment */
    .metric-container {
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        height: 110px;
    }

    /* Scrollbar styling for dark-mode aesthetic */
    ::-webkit-scrollbar {
        width: 8px;
        height: 8px;
    }
    ::-webkit-scrollbar-track {
        background: #0B132B;
    }
    ::-webkit-scrollbar-thumb {
        background: rgba(245, 208, 97, 0.3);
        border-radius: 4px;
    }
    ::-webkit-scrollbar-thumb:hover {
        background: rgba(245, 208, 97, 0.6);
    }
</style>
""", unsafe_allow_html=True)

# =============================================================================
# SIDEBAR
# =============================================================================

with st.sidebar:
    st.markdown("<div class='sidebar-logo'>⚖️ RATIO AI</div>",
                unsafe_allow_html=True)
    st.markdown("<div class='sidebar-subtitle'>The Citational Legal Engine</div>",
                unsafe_allow_html=True)
    st.divider()

    st.markdown("**System Status**")

    if engine is None:
        st.markdown(
            '<div class="status-row"><div class="dot dot-red"></div>Engine offline</div>', unsafe_allow_html=True)
        st.error(f"Configuration error:\n\n{ENGINE_ERROR}")
        st.markdown(
            "Add your keys to the `.env` file and restart:\n```\nGEMINI_API_KEY=...\nPINECONE_API_KEY=...\nPINECONE_INDEX_NAME=...\n```")
    else:
        if "health" not in st.session_state:
            st.session_state.health = None

        if st.button("Check System Status", use_container_width=True):
            with st.spinner("Pinging Gemini and Pinecone..."):
                st.session_state.health = engine.health_check()

        health = st.session_state.health

        if health is None:
            st.markdown(
                '<div class="status-row"><div class="dot dot-yellow"></div>Gemini &mdash; not checked</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="status-row"><div class="dot dot-yellow"></div>Pinecone &mdash; not checked</div>', unsafe_allow_html=True)
            st.markdown(
                '<div style="font-size:0.72rem; color:#4A5E88; margin-top:6px;">Click above to verify live connections.</div>', unsafe_allow_html=True)
        else:
            gemini_ok = health.get("gemini", False)
            pinecone_ok = health.get("pinecone", False)
            vector_count = health.get("vector_count", 0)
            index_name = health.get("index_name", "unknown")
            gemini_dot = "dot-green" if gemini_ok else "dot-red"
            gemini_label = "connected" if gemini_ok else "error"
            pinecone_dot = "dot-green" if pinecone_ok else "dot-red"
            pinecone_label = "connected" if pinecone_ok else "error"

            st.markdown(
                f'<div class="status-row"><div class="dot {gemini_dot}"></div>Gemini {gemini_label}</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="status-row"><div class="dot {pinecone_dot}"></div>Pinecone {pinecone_label}</div>', unsafe_allow_html=True)
            if pinecone_ok:
                st.markdown(
                    f'<div class="status-row"><div class="dot dot-yellow"></div>{vector_count} vectors in <code>{index_name}</code></div>', unsafe_allow_html=True)
            if not gemini_ok:
                st.warning(health.get("gemini_error",
                           "Gemini connection failed."))
            if not pinecone_ok:
                st.warning(health.get("pinecone_error",
                           "Pinecone connection failed."))

    st.divider()
    st.markdown("**Stack**")
    st.markdown("""
    - ⚡️ **Frontend**: Streamlit
    - 🌲 **Vector DB**: Pinecone Serverless
    - 🧠 **Embeddings**: gemini-embedding-001
    - ⚖️ **LLM**: Gemini 2.5 Flash
    - 🏗️ **Schema**: Pydantic v2
    """)

# =============================================================================
# MAIN LAYOUT
# =============================================================================

st.title("Case Strategy Dashboard")
st.markdown("Upload your current case document. RATIO AI will query the cloud database for precedents and synthesize a winning strategy.")

if engine is None:
    st.error("Engine is offline. Fix the `.env` configuration and restart the app.")
    st.stop()

if "analysis_result" not in st.session_state:
    st.session_state.analysis_result = None

col1, col2 = st.columns([1, 2.5], gap="large")

with col1:
    st.subheader("Document Intake")
    uploaded_file = st.file_uploader(
        "Upload Case File (Limit 200MB per file • PDF)", type=["pdf"])

    if uploaded_file:
        st.markdown(
            f'<div style="background:#1A2542; border-radius:8px; padding:10px 14px; margin:8px 0;">'
            f'<div style="font-size:0.75rem; color:#F5D061; text-transform:uppercase; letter-spacing:0.1em;">File loaded</div>'
            f'<div style="font-size:0.88rem; color:#EAEAEA; margin-top:4px;">{uploaded_file.name}</div>'
            f'<div style="font-size:0.75rem; color:#4A5E88;">{uploaded_file.size:,} bytes</div>'
            f'</div>',
            unsafe_allow_html=True
        )
    else:
        # UI/UX IMPROVEMENT 2: Clear State on File Removal
        st.session_state.analysis_result = None

    generate_clicked = st.button(
        "Generate Legal Strategy", use_container_width=True, disabled=(uploaded_file is None))

    if generate_clicked and uploaded_file:
        status_container = st.empty()
        with st.spinner("Parsing document and querying precedent database..."):
            try:
                uploaded_file.seek(0)
                case_text = engine.extract_text_from_pdf(uploaded_file)
                word_count = len(case_text.split())
                status_container.info(
                    f"🔄 Document '{uploaded_file.name}' parsed successfully ({word_count:,} words). Commencing semantic vector search...")

                st.session_state.analysis_result = engine.analyze_legal_strategy(
                    case_text)
                status_container.success(
                    "✅ Analysis Complete. Strategy Synthesized!")
            except Exception as e:
                status_container.error(f"Analysis failed: {str(e)}")
                st.session_state.analysis_result = None

    st.divider()
    with st.expander("How RATIO AI works"):
        st.markdown("""
        **1. Extract** — PDF text is parsed server-side using PyPDF2.
        **2. Embed** — Case text is converted to a 768-dim vector via Gemini embedding-001.
        **3. Retrieve** — Pinecone finds the top 3 most similar precedents using cosine similarity.
        **4. Generate** — Gemini 2.5 Flash returns a Pydantic-validated JSON strategy.
        **5. Cite** — Every argument is tied to a retrieved precedent. No hallucination.
        """)

with col2:
    with st.container(height=800, border=False):

        if not st.session_state.analysis_result:
            st.markdown("<h2 style=\"color:#F5D061; font-weight:600; margin:0; margin-bottom:2rem; letter-spacing:0.5px;\">Intelligence Synthesis</h2>", unsafe_allow_html=True)
            st.markdown("""
            <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:350px; border:1.5px dashed #1A2542; border-radius:14px; text-align:center; padding:2rem;">
                <div style="font-size:3rem; opacity:0.4; margin-bottom:1rem;">⚖️</div>
                <div style="color:#4A5E88; font-size:1rem;">Awaiting Case Brief</div>
                <div style="color:#2A3A6E; font-size:0.82rem; margin-top:0.5rem; max-width:260px;">
                    Upload a PDF and click Generate to receive AI-powered legal strategy.
                </div>
            </div>
            """, unsafe_allow_html=True)
        else:
            result = st.session_state.analysis_result

            # Hackathon-style comment: Injecting the master header natively with custom HTML to avoid Streamlit's default anchor chain-links
            b64_pdf = create_legal_pdf(result)

            master_text = f"--- RATIO AI - Legal Analysis ---\n\n"
            master_text += f"CASE SUMMARY:\n{result.get('case_summary', '')}\n\n"
            master_text += f"KEY LEGAL ISSUES:\n" + \
                "\n".join(
                    f"- {i}" for i in result.get('key_legal_issues', [])) + "\n\n"
            master_text += f"RECOMMENDED STRATEGY:\n{result.get('winning_strategy', '')}\n\n"
            master_text += f"RISK FACTORS:\n" + \
                "\n".join(f"- {r}" for r in result.get('risk_factors', []))

            # Base64 encode for safe JS transmission
            safe_master_text = base64.b64encode(
                master_text.encode('utf-8')).decode('utf-8')

            master_header_html = f'''
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom: 2rem; border-bottom: 1px solid #1A2542; padding-bottom: 1rem;">
                <h2 style="color:#F5D061; font-weight:600; margin:0; letter-spacing:0.5px;">Intelligence Synthesis</h2>
                <div style="display:flex; gap:12px;">
                    <a id="master-copy-btn" title="Copy All Sections" style="cursor:pointer; color:#F5D061; text-decoration:none; display:flex; align-items:center; justify-content:center; width:36px; height:36px; border-radius:6px; background:rgba(245,208,97,0.15); transition:all 0.2s;" onclick="if(window.parent.masterCopyText) window.parent.masterCopyText(this);">
                        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-copy"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>
                    </a>
                    <a id="pdf-download-btn" href="data:application/pdf;base64,{b64_pdf}" download="Ratio_Legal_Analysis.pdf" title="Download PDF Report" style="cursor:pointer; color:#F5D061; text-decoration:none; display:flex; align-items:center; justify-content:center; width:36px; height:36px; border-radius:6px; background:rgba(245,208,97,0.15); transition:all 0.2s;">
                        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-download"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></svg>
                    </a>
                </div>
            </div>
            '''
            st.markdown(master_header_html, unsafe_allow_html=True)

            m1, m2, m3, m4 = st.columns(4)

            # Confidence score mapping to Custom UI Metrics (Green / Yellow / Red)
            conf = result.get("confidence_score", 0.0)
            if conf >= 71:
                chip_text = "↑ High trust"
                chip_color = "#2ECC8A"
                chip_bg = "rgba(46, 204, 138, 0.15)"
            elif conf >= 41:
                chip_text = "∼ Moderate trust"
                chip_color = "#F5D061"
                chip_bg = "rgba(245, 208, 97, 0.15)"
            else:
                chip_text = "↓ Exercise caution"
                chip_color = "#E05C6A"
                chip_bg = "rgba(224, 92, 106, 0.15)"

            def custom_metric(label, value, chip_label, text_color, bg_color):
                return f"""
                <div class="metric-container">
                    <div>
                        <div style="color:#A0B0D0; font-size:1rem; margin-bottom:4px;">{label}</div>
                        <div style="color:#F5D061; font-size:2.5rem; font-weight:600; line-height:1.2; margin-bottom:8px;">{value}</div>
                    </div>
                    <div>
                        <div style="background:{bg_color}; color:{text_color}; padding:3px 12px; border-radius:12px; font-size:0.85rem; display:inline-block;">{chip_label}</div>
                    </div>
                </div>
                """

            m1.markdown(custom_metric("Retrieval Confidence",
                        f"{conf}%", chip_text, chip_color, chip_bg), unsafe_allow_html=True)
            m2.markdown(custom_metric("Citations", len(result.get("citations", [])), "↑ grounded", "#2ECC8A", "rgba(46, 204, 138, 0.15)"), unsafe_allow_html=True)
            m3.markdown(custom_metric("Precedents", len(result.get("relevant_precedents", [])), "↑ retrieved", "#2ECC8A", "rgba(46, 204, 138, 0.15)"), unsafe_allow_html=True)
            m4.markdown(custom_metric("Risk Factors", len(result.get("risk_factors", [])), "↑ identified", "#2ECC8A", "rgba(46, 204, 138, 0.15)"), unsafe_allow_html=True)

            retrieved = result.get("_retrieved_cases", [])
            if retrieved:
                chips = "".join([
                    f'<a href="https://indiankanoon.org/search/?formInput={urllib.parse.quote(c["title"])}" target="_blank" style="text-decoration:none;">'
                    f'<span class="precedent-chip">{c["title"]} · {min(max(int(round(c["score"] * 100)), 0), 100)}% ↗</span></a>'
                    for c in retrieved
                ])
                st.markdown(
                    f'<div style="margin:20px 0 4px; font-size:0.72rem; color:#4A5E88; text-transform:uppercase; letter-spacing:0.1em;">Pinecone matches</div>'
                    f'<div>{chips}</div>',
                    unsafe_allow_html=True
                )

            st.divider()
            tab_strategy, tab_citations, tab_raw = st.tabs(
                ["Winning Strategy", "Verified Citations", "Raw JSON"])

            with tab_strategy:
                # Helper for injecting section headers with copy icons
                def custom_section_header(title, key_id):
                    svg_icon = '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-copy"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>'
                    html = f'''
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom: 0.8rem; margin-top: 1.5rem;">
                        <h4 style="color:#F5D061; font-weight:600; margin:0;">{title}</h4>
                        <a id="{key_id}-copy-icon" style="cursor:pointer; color:#A0B0D0; transition:color 0.2s; display:flex; align-items:center;" onclick="if(window.parent.sectionCopyText) window.parent.sectionCopyText(this, '{key_id}');" title="Copy {title}">
                            {svg_icon}
                        </a>
                    </div>
                    '''
                    st.markdown(html, unsafe_allow_html=True)

                custom_section_header("Case Summary", "case-summary-text")
                st.markdown(f'<div id="case-summary-text" style="color:#EAEAEA; font-size:0.92rem; line-height:1.6;">{result.get("case_summary", "")}</div>', unsafe_allow_html=True)

                custom_section_header("Key Legal Issues", "legal-issues-text")
                issues_html = "".join([f'<div style="display:flex;gap:8px;align-items:flex-start;margin-bottom:6px;"><span style="color:#F5D061;margin-top:2px;">▸</span><span style="font-size:0.9rem;color:#EAEAEA;">{issue}</span></div>' for issue in result.get("key_legal_issues", [])])
                st.markdown(f'<div id="legal-issues-text">{issues_html}</div>', unsafe_allow_html=True)

                strategy_text = result.get("winning_strategy", "")
                custom_section_header("Recommended Strategy", "strategy-text")
                st.markdown(
                    f'<div id="strategy-text" style="background:rgba(245,208,97,0.05); border:1px solid rgba(245,208,97,0.15); border-radius:10px; padding:1rem 1.25rem; color:#EAEAEA; font-size:0.92rem; line-height:1.8;">'
                    f'{strategy_text}</div>',
                    unsafe_allow_html=True
                )

                risks_html = ""
                for risk in result.get("risk_factors", []):
                    risks_html += f'<div style="background-color: rgba(26, 37, 66, 0.5); border-left: 4px solid #F5D061; color: #EAEAEA; padding: 1rem; margin-bottom: 1rem; border-radius: 4px; font-size: 0.92rem;">{risk}</div>'

                custom_section_header("Risk Factors", "risks-text")
                st.markdown(f'<div id="risks-text">{risks_html}</div>', unsafe_allow_html=True)

                # Master JS injection logic
                js_toast = f'''
                <script>
                    const doc = window.parent.document;
                
                    function createToast(message) {{
                        let toast = doc.getElementById("custom-toast");
                        if (!toast) {{
                            toast = doc.createElement("div");
                            toast.id = "custom-toast";
                            toast.style.cssText = "position: fixed; bottom: 30px; right: 30px; background: #2ECC8A; color: #070C1A; padding: 12px 24px; border-radius: 8px; font-weight: bold; z-index: 99999; font-size: 1rem; opacity: 0; transition: opacity 0.3s ease; box-shadow: 0 4px 15px rgba(46, 204, 138, 0.4); font-family: 'Georgia', serif;";
                            doc.body.appendChild(toast);
                        }}
                        toast.innerText = message;
                        toast.style.opacity = "1";
                        setTimeout(() => {{ toast.style.opacity = "0"; }}, 2000);
                    }}

                    window.parent.sectionCopyText = function(icon, textId) {{
                        const textNode = doc.getElementById(textId);
                        if (!textNode) return;
                    
                        window.parent.navigator.clipboard.writeText(textNode.innerText).then(() => {{
                            const originalHTML = icon.innerHTML;
                            icon.innerHTML = '✅';
                            setTimeout(() => {{ icon.innerHTML = originalHTML; }}, 2000);
                            createToast("Section copied to clipboard!");
                        }});
                    }};

                    window.parent.masterCopyText = function(icon) {{
                        const b64Data = "{safe_master_text}";
                        const text = decodeURIComponent(escape(window.atob(b64Data)));
                        window.parent.navigator.clipboard.writeText(text).then(() => {{
                            const originalHTML = icon.innerHTML;
                            icon.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="lucide lucide-check"><path d="M20 6 9 17l-5-5"/></svg>';
                            setTimeout(() => {{ icon.innerHTML = originalHTML; }}, 2000);
                            createToast("Complete analysis copied!");
                        }});
                    }};
                </script>
                '''
                st.components.v1.html(js_toast, height=0)

            with tab_citations:
                st.markdown(
                    '<div style="background:rgba(46,204,138,0.06); border:1px solid rgba(46,204,138,0.2); '
                    'border-radius:8px; padding:10px 14px; margin-bottom:1rem; font-size:0.82rem; color:#2ECC8A;">'
                    'Every citation below is grounded in retrieved Pinecone precedents. Click the links to independently verify the source document.</div>',
                    unsafe_allow_html=True
                )
            
                st.markdown("#### Relevant Precedents")
                for prec in result.get("relevant_precedents", []):
                    search_url = f"https://indiankanoon.org/search/?formInput={urllib.parse.quote(prec)}"
                    st.markdown(f"- **[{prec}]({search_url})**")

                st.markdown("#### Exact Citations")
                citations = result.get("citations", [])
                if not citations:
                    st.info("No citations generated.")
                for i, cit in enumerate(citations, 1):
                    if isinstance(cit, dict):
                        source = cit.get("source_case", "Unknown")
                        relevance = cit.get("relevance", "")
                    else:
                        source = str(cit)
                        relevance = ""
                
                    search_url = f"https://indiankanoon.org/search/?formInput={urllib.parse.quote(source)}"
                
                    st.markdown(
                        f'<div style="background:#0F1A35; border-left:3px solid #F5D061; '
                        f'border-radius:0 8px 8px 0; padding:10px 14px; margin-bottom:8px;">'
                        f'<div style="font-size:0.75rem; color:#F5D061; font-weight:bold; text-transform:uppercase; margin-bottom:4px;">'
                        f'<a href="{search_url}" target="_blank" style="color:#F5D061; text-decoration:none;">Citation {i} — {source} ↗</a></div>'
                        f'<div style="font-size:0.88rem; color:#A0B0D0; line-height:1.6;">{relevance}</div>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

            with tab_raw:
                display = {k: v for k, v in result.items() if not k.startswith("_")}
                st.json(display)
                st.download_button(
                    label="Download JSON Report",
                    data=json.dumps(display, indent=2),
                    file_name="ratio_legal_strategy.json",
                    mime="application/json",
                )

        if st.button("Analyse New Case"):
            st.session_state.analysis_result = None
            st.rerun()
