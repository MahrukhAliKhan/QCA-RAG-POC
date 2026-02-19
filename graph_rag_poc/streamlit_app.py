import os

import requests
import streamlit as st


API_URL = os.getenv("RAG_API_URL", "http://localhost:8000/query")


st.set_page_config(page_title="Graph-Enhanced RAG POC", layout="wide")

st.title("Graph-Enhanced Hybrid RAG for Aviation Regulations")
st.markdown(
    "Ask questions about the regulation. The system uses **Azure AI Search** + **Neo4j graph** "
    "to retrieve and expand relevant clauses, then answers with **Azure OpenAI**."
)

question = st.text_area("Question", value="What are the pilot licensing requirements?")
top_k = st.slider("Number of context chunks", min_value=3, max_value=10, value=5)

if st.button("Ask"):
    if not question.strip():
        st.warning("Please enter a question.")
    else:
        with st.spinner("Querying backend..."):
            try:
                response = requests.post(
                    API_URL,
                    json={"question": question, "top_k": top_k},
                    timeout=60,
                )
                if response.status_code != 200:
                    st.error(f"Request failed: {response.status_code} - {response.text}")
                else:
                    data = response.json()
                    st.subheader("Answer")
                    st.write(data["answer"])

                    st.subheader("Context Chunks")
                    for c in data.get("context_chunks", []):
                        with st.expander(
                            f"{c.get('chunk_id')} | Article {c.get('article')} | Clause {c.get('clause')} | Source {c.get('source')}"
                        ):
                            st.write(c.get("text", ""))
                            if c.get("references"):
                                st.caption(f"References: {', '.join(c['references'])}")
            except Exception as exc:  # pragma: no cover - UI convenience
                st.error(f"Error calling backend: {exc}")

