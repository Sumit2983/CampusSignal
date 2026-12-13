import os
import httpx
import streamlit as st
def _get_api_url() -> str:
    try:
        if "CAMPUSSIGNAL_API_URL" in st.secrets:
            return str(st.secrets["CAMPUSSIGNAL_API_URL"]).rstrip("/")
    except Exception:
        pass
    return os.getenv("CAMPUSSIGNAL_API_URL", "http://127.0.0.1:8000").rstrip("/")


API_URL = _get_api_url()



st.set_page_config(page_title="CampusSignal", page_icon="📡", layout="wide")
st.title("📡 CampusSignal")
st.caption("College Opportunity Intelligence — Placement Notices, Internships, Scholarships & Policies")

with st.sidebar:
    st.header("Student Profile (Optional)")
    st.caption("Used as defaults if not mentioned in your question.")

    use_profile = st.checkbox("Apply profile defaults", value=True)
    semester = st.selectbox("Semester", [None, 1, 2, 3, 4, 5, 6, 7, 8], index=5)
    branch = st.selectbox("Branch", [None, "CSE", "IT", "ECE", "EE", "ME", "CE", "AIDS", "AIML"], index=1)
    cgpa = st.number_input("CGPA", min_value=0.0, max_value=10.0, value=7.8, step=0.1)
    has_backlogs = st.checkbox("I have an active backlog", value=False)
    include_expired = st.checkbox("Include expired notices", value=False)

    st.divider()
    st.header("Upload New Notice")
    uploaded = st.file_uploader("PDF, TXT, or MD", type=["pdf", "txt", "md"])
    force_reingest = st.checkbox("Force re-index if already exists", value=False)

    if uploaded is not None and st.button("Ingest Notice", use_container_width=True):
        with st.spinner("Parsing, extracting metadata, and indexing..."):
            try:
                resp = httpx.post(
                    f"{API_URL}/ingest",
                    params={"force": str(force_reingest).lower()},
                    files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type or "application/octet-stream")},
                    timeout=120.0,
                )
                resp.raise_for_status()
                data = resp.json()
                if data["status"] == "indexed":
                    st.success(f"Indexed {data['chunks']} chunk(s) from {data['source_file']}")
                    st.json(data["metadata"])
                else:
                    st.info(f"Skipped ({data.get('reason')})")
            except Exception as exc:
                st.error(f"Ingest failed: {exc}")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander(f"Verified Sources ({len(msg['sources'])})"):
                for src in msg["sources"]:
                    st.markdown(
                        f"**{src['source_file']}** (p. {src['page_number']}) · "
                        f"Category: `{src['category']}` · Deadline: `{src['deadline_iso'] or 'N/A'}` · "
                        f"Score: `{src['score']}`"
                    )
                    if src.get("apply_link"):
                        st.markdown(f"Apply: {src['apply_link']}")
                    st.caption(src["excerpt"])
                    st.divider()
        if msg.get("parsed_filters"):
            with st.expander("Parsed Qdrant Filters"):
                st.json(msg["parsed_filters"])

prompt = st.chat_input("Ask e.g. 'Which internships am I eligible for and what is the deadline?'")
if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    payload: dict = {"query": prompt}
    if use_profile:
        payload.update(
            {
                "semester": semester,
                "branch": branch,
                "cgpa": cgpa,
                "has_active_backlogs": True if has_backlogs else None,
                "include_expired": include_expired,
            }
        )

    with st.chat_message("assistant"):
        with st.spinner("Filtering notices and generating answer (first request may take ~45s if backend is waking up)..."):
            try:
                resp = httpx.post(f"{API_URL}/ask", json=payload, timeout=60.0)
                resp.raise_for_status()
                data = resp.json()
                st.markdown(data["answer"])

                if data["sources"]:
                    with st.expander(f"Verified Sources ({len(data['sources'])})"):
                        for src in data["sources"]:
                            st.markdown(
                                f"**{src['source_file']}** (p. {src['page_number']}) · "
                                f"Category: `{src['category']}` · Deadline: `{src['deadline_iso'] or 'N/A'}` · "
                                f"Score: `{src['score']}`"
                            )
                            if src.get("apply_link"):
                                st.markdown(f"Apply: {src['apply_link']}")
                            st.caption(src["excerpt"])
                            st.divider()

                with st.expander("Parsed Qdrant Filters"):
                    st.json(data["parsed_filters"])

                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "content": data["answer"],
                        "sources": data["sources"],
                        "parsed_filters": data["parsed_filters"],
                    }
                )
            except Exception as exc:
                st.error(f"Request failed: {exc}")