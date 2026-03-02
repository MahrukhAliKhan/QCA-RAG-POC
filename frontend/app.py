"""
Streamlit Frontend - Qatar Civil Aviation Regulation AI Assistant.

Professional legal assistant UI with:
- Dark mode / Legal theme (navy + white)
- Sidebar: Upload PDF, Graph Stats, Node Counts
- Chat interface with expandable Sources
- Graph visualization (Pyvis)
"""

import streamlit as st
import httpx
import time
from pyvis.network import Network
import networkx as nx

# Page config
st.set_page_config(
    page_title="QCAR Legal Assistant",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS - Legal theme (navy + white)
st.markdown("""
<style>
    /* Import font */
    @import url('https://fonts.googleapis.com/css2?family=Libre+Baskerville:wght@400;700&family=Source+Sans+3:wght@300;400;600;700&display=swap');
    
    /* Root theme */
    :root {
        --navy: #0f2942;
        --navy-light: #1a3a5c;
        --navy-dark: #081829;
        --gold: #c9a227;
        --white: #f8f9fa;
        --gray: #6c757d;
    }
    
    /* Main container */
    .stApp {
        background: linear-gradient(135deg, #0f2942 0%, #1a3a5c 50%, #081829 100%);
    }
    
    /* Sidebar */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f2942 0%, #081829 100%);
        border-right: 1px solid rgba(201, 162, 39, 0.2);
    }
    
    [data-testid="stSidebar"] .stMarkdown {
        color: #f8f9fa;
    }
    
    /* Headers */
    h1, h2, h3 {
        font-family: 'Libre Baskerville', serif !important;
        color: #f8f9fa !important;
    }
    
    /* Chat messages - dark text on light background */
    [data-testid="stChatMessage"] {
        background: rgba(248, 249, 250, 0.95) !important;
        border-radius: 12px;
        border-left: 4px solid #c9a227;
        padding: 1rem;
        margin: 0.5rem 0;
        color: #1a1a1a !important;
    }
    [data-testid="stChatMessage"] p,
    [data-testid="stChatMessage"] div,
    [data-testid="stChatMessage"] span,
    [data-testid="stChatMessage"] .stMarkdown {
        color: #1a1a1a !important;
    }
    
    /* Source cards */
    .source-card {
        background: rgba(26, 58, 92, 0.6);
        border: 1px solid rgba(201, 162, 39, 0.3);
        border-radius: 8px;
        padding: 12px;
        margin: 8px 0;
        color: #f8f9fa;
    }
    
    .source-card:hover {
        border-color: #c9a227;
        box-shadow: 0 2px 8px rgba(201, 162, 39, 0.2);
    }
    
    /* Buttons */
    .stButton > button {
        background: linear-gradient(135deg, #1a3a5c 0%, #0f2942 100%) !important;
        color: #c9a227 !important;
        border: 1px solid #c9a227 !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
    }
    
    .stButton > button:hover {
        background: linear-gradient(135deg, #c9a227 0%, #a8861f 100%) !important;
        color: #0f2942 !important;
    }
    
    /* Input fields - dark text */
    [data-testid="stTextInput"] input {
        background: rgba(248, 249, 250, 0.9) !important;
        border: 1px solid rgba(201, 162, 39, 0.3) !important;
        border-radius: 8px !important;
        color: #1a1a1a !important;
    }
    /* Chat input placeholder */
    [data-testid="stChatInput"] textarea {
        color: #1a1a1a !important;
    }
    
    /* Expander */
    .streamlit-expanderHeader {
        background: rgba(26, 58, 92, 0.5) !important;
        border-radius: 8px !important;
    }
    /* Expander content (Sources) - dark text */
    [data-testid="stExpander"] .stMarkdown,
    [data-testid="stExpander"] p,
    [data-testid="stExpander"] .stCaption {
        color: #1a1a1a !important;
    }
    
    /* Loading */
    .stSpinner > div {
        border-color: #c9a227 !important;
    }
</style>
""", unsafe_allow_html=True)

# API base URL (set via .streamlit/secrets.toml or env)
import os
API_BASE = os.environ.get("API_BASE", "http://localhost:8000")
try:
    if hasattr(st, "secrets") and st.secrets.get("API_BASE"):
        API_BASE = st.secrets["API_BASE"]
except Exception:
    pass

# Session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "graph_stats" not in st.session_state:
    st.session_state.graph_stats = {}
if "selected_rule" not in st.session_state:
    st.session_state.selected_rule = None
if "auto_show_graph" not in st.session_state:
    st.session_state.auto_show_graph = False


def fetch_graph_stats():
    """Fetch graph node counts from API."""
    try:
        r = httpx.get(f"{API_BASE}/graph/stats", timeout=5)
        if r.status_code == 200:
            return r.json().get("node_counts", {})
    except Exception:
        pass
    return {}


def fetch_graph_neighborhood(rule_id: str):
    """Fetch graph neighborhood for a rule."""
    try:
        r = httpx.get(f"{API_BASE}/graph/{rule_id}", timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def build_pyvis_network(neighborhood: dict) -> str:
    """Build Pyvis network HTML from neighborhood data."""
    net = Network(
        height="400px",
        width="100%",
        bgcolor="#0f2942",
        font_color="#f8f9fa",
        directed=True,
    )
    net.barnes_hut(
        gravity=-8000,
        central_gravity=0.3,
        spring_length=200,
        spring_strength=0.001,
    )

    nodes_added = set()

    def add_node(nid: str, label: str, title: str, color: str = "#1a3a5c"):
        if nid and nid not in nodes_added:
            nodes_added.add(nid)
            net.add_node(nid, label=label[:30], title=title[:200], color=color)

    rule = neighborhood.get("rule")
    chapter = neighborhood.get("chapter")
    article = neighborhood.get("article")
    siblings = neighborhood.get("siblings", [])
    refs = neighborhood.get("references", [])
    defs = neighborhood.get("definitions", [])

    if rule:
        rid = rule.get("rule_id", "rule")
        add_node(rid, rid, rule.get("text", "")[:300], "#c9a227")
        # Clause schema: Chapter -> Article -> Clause
        if article:
            aid = article.get("article_id", "article")
            add_node(aid, str(aid)[:20], article.get("title", ""), "#2d5a87")
            net.add_edge(aid, rid, title="HAS_CLAUSE")
            if chapter:
                cid = chapter.get("chapter_id", chapter.get("chapter_number", "chapter"))
                add_node(cid, str(cid)[:20], chapter.get("title", ""), "#3d6a97")
                net.add_edge(cid, aid, title="HAS_ARTICLE")
        elif chapter:
            cid = chapter.get("chapter_id", chapter.get("chapter_number", "chapter"))
            add_node(cid, str(cid)[:20], chapter.get("title", ""), "#2d5a87")
            net.add_edge(rid, cid, title="BELONGS_TO")
        cid = (chapter or {}).get("chapter_id") or (chapter or {}).get("chapter_number", "chapter") if chapter else None
        aid = (article or {}).get("article_id") if article else None
        for s in siblings:
            sid = s.get("rule_id")
            if sid:
                add_node(sid, sid, s.get("text", "")[:300], "#3d7ab5")
                parent = aid if aid else (cid if cid else rid)
                net.add_edge(parent, sid, title="SIBLING")
        for ref in refs:
            ref_id = ref.get("rule_id")
            if ref_id:
                add_node(ref_id, ref_id, ref.get("text", "")[:300], "#5a9bd5")
                net.add_edge(rid, ref_id, title="REFERENCES")
        for d in defs:
            did = d.get("term", "def")
            add_node(did, did[:20], d.get("text", "")[:200], "#7ab8e8")
            net.add_edge(rid, did, title="USES_TERM")

    return net.generate_html() if nodes_added else "<p style='color:#f8f9fa'>No graph data</p>"


# Sidebar
with st.sidebar:
    st.markdown("## ⚖️ QCAR Assistant")
    st.markdown("---")
    st.markdown("### 📤 Upload PDF")
    uploaded_file = st.file_uploader("Regulation PDF", type=["pdf"], label_visibility="collapsed")
    if uploaded_file:
        if st.button("Ingest PDF"):
            with st.spinner("Parsing and indexing..."):
                try:
                    with httpx.Client(timeout=120) as client:
                        r = client.post(
                            f"{API_BASE}/ingest",
                            files={"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")},
                        )
                    if r.status_code == 200:
                        data = r.json()
                        st.success(f"✅ Ingested {data.get('chunks_count', 0)} chunks")
                        st.session_state.graph_stats = fetch_graph_stats()
                    else:
                        st.error(r.text[:200])
                except Exception as e:
                    st.error(str(e))

    st.markdown("---")
    st.markdown("### 📊 Graph Stats")
    if st.button("Refresh Stats"):
        st.session_state.graph_stats = fetch_graph_stats()
    stats = st.session_state.graph_stats
    if stats:
        for label, cnt in stats.items():
            st.metric(label, cnt)
    else:
        st.info("Ingest a PDF to see graph stats")

# Main area
st.title("Qatar Civil Aviation Regulation AI Assistant")
st.markdown("Ask questions about aviation regulations. Use clause IDs (e.g., Art0_1_2) for graph visualization.")

# Chat
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("📎 Sources"):
                for s in msg["sources"]:
                    st.markdown(f"**{s.get('id', '')}** ({s.get('type', '')})")
                    st.caption(s.get("hierarchy_path", ""))
                    st.text(s.get("text", "")[:300] + ("..." if len(s.get("text", "")) > 300 else ""))

if prompt := st.chat_input("Ask about regulations..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Searching regulations..."):
            try:
                # 120s timeout: embedding + vector search + Neo4j + LLM can be slow behind VPN
                with httpx.Client(timeout=120) as client:
                    r = client.post(f"{API_BASE}/query", json={"question": prompt})
                if r.status_code == 200:
                    data = r.json()
                    answer = data.get("answer", "")
                    sources = data.get("sources", [])
                    st.markdown(answer)
                    if sources:
                        with st.expander("📎 Sources & Related Rules"):
                            for s in sources:
                                sid = s.get("id", "")
                                st.markdown(f"**{sid}** ({s.get('type', '')})")
                                st.caption(s.get("hierarchy_path", ""))
                                st.text(s.get("text", "")[:400] + ("..." if len(s.get("text", "")) > 400 else ""))
                                if sid and "RA." in str(sid):
                                    if st.button(f"Show graph: {sid}", key=f"graph_{sid}"):
                                        st.session_state.selected_rule = sid
                                        st.session_state.auto_show_graph = True
                                        st.rerun()
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer,
                        "sources": sources,
                    })
                else:
                    st.error(r.text[:300])
            except Exception as e:
                st.error(str(e))

# Graph visualization
st.markdown("---")
st.markdown("### 🕸️ Rule Relationship Graph")
if st.session_state.get("selected_rule") and "rule_viz" not in st.session_state:
    st.session_state.rule_viz = st.session_state.selected_rule
rule_input = st.text_input("Enter clause/rule ID (e.g., Art0_1_2) to visualize", key="rule_viz")
rule_to_show = (rule_input or st.session_state.get("selected_rule") or "").strip()
show_graph_clicked = st.button("Show Graph")
if rule_to_show and (show_graph_clicked or st.session_state.get("auto_show_graph")):
    if st.session_state.get("auto_show_graph"):
        st.session_state.auto_show_graph = False
    nb = fetch_graph_neighborhood(rule_to_show)
    if nb:
        html = build_pyvis_network(nb)
        st.components.v1.html(html, height=450, scrolling=False)
    else:
        st.warning("Rule not found or API unavailable")
