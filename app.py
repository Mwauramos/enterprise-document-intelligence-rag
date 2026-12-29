"""The local document intelligence workspace."""
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from rag.corpus import trusted
from deployment.fixed_demo import public_url
from rag.service import get_service

st.set_page_config(page_title="Document Intelligence · ZENIK.AI", page_icon=":material/library_books:", layout="wide")
service = get_service()
documents = service.store.documents()
titles = {item["id"]: item["title"] for item in documents}
demo = os.getenv("RAG_DEMO") == "1"
examples = {
    "In the 2022 Mombasa County fact sheet, what was the drinking water figure?": ["kdhs-mombasa"],
    "Compare the 2022 sanitation figures for Kilifi and Turkana counties.": ["kdhs-kilifi", "kdhs-turkana"],
    "When was the 2022 Key Indicators Report published?": ["kdhs-pr143"],
}


if demo:
    examples = {
        "What does the Constitution say about the Senate and each state?": ["loc-constitution-1920"],
        "What powers does the Constitution describe for Congress?": ["loc-constitution-1920"],
    }


def heading(title, description):
    st.title(title)
    st.caption(description)


def safe_url(url):
    return bool(url) and (trusted(url) or demo and public_url(url))


def reference(source, number=None):
    if number is not None:
        st.text(f"[{number}] {source['title']}")
    st.caption(" · ".join(filter(None, [source["location"], source.get("section", "")])))
    if safe_url(source["source"]):
        st.link_button("Open publisher PDF", source["source"] + f"#page={source['location'].split()[-1]}",
                       icon=":material/open_in_new:")


def scores(label, columns):
    with st.container(horizontal=True, gap="medium"):
        for title, value, help_text in columns:
            with st.container(border=True, width=220):
                st.metric(title, value, help=help_text)
    if label:
        st.caption(label)


def publication_type(row):
    if row.get("type") == "pdf" and safe_url(row.get("url", "")):
        return "fact sheet" if "Fact Sheet" in row["title"] else "report"
    return row["type"]


def library():
    heading("Document Library", "Browse four historical documents and open the original scans." if demo else "Browse official survey publications and inspect local ingestion status.")
    official = sum(safe_url(row.get("url", "")) for row in documents)
    scores("", [("Registered documents", len(documents), "Distinct document versions, including unreadable scans."),
                ("Official publications", official, "Pinned official publisher PDFs."),
                ("PDF pages", f"{sum(row.get('page_count', 0) for row in documents):,}", "Physical PDF page count.")])
    if not demo and os.getenv("RAG_UI_UPLOAD") == "1":
        with st.expander("Add a local document", icon=":material/upload_file:"):
            files = st.file_uploader("Upload PDF, DOCX, XLSX, CSV, TXT or Markdown",
                                     type=["pdf", "docx", "xlsx", "csv", "txt", "md"])
            ocr = st.checkbox("Use local Tesseract for image-only pages")
            if st.button("Index document", disabled=not files):
                try:
                    result = service.ingest(files.getvalue(), files.name, ocr)
                    st.session_state["ingest"] = "Already indexed" if result.get("duplicate") else result["status"].capitalize()
                    st.rerun()
                except Exception:
                    st.error("The document could not be indexed. Check its format and size.")
        if st.session_state.get("ingest"):
            st.success(st.session_state.pop("ingest"))
    if not documents:
        st.info("Build the local corpus with python -m rag.cli bootstrap.")
        return
    with st.container(horizontal=True, gap="medium"):
        query = st.text_input("Find a publication", placeholder="Search titles or publishers", width=340)
        years = sorted({row.get("publication_year") or row.get("survey_year") for row in documents} - {None}, reverse=True)
        year = st.selectbox("Year", ["All years", *years], width=170)
        doc_type = st.selectbox("Publication type", ["All types", *sorted({publication_type(row) for row in documents})], width=220)
    filtered = [row for row in documents if query.lower() in f"{row['title']} {row.get('publisher','')}".lower()
                and (year == "All years" or year == (row.get("publication_year") or row.get("survey_year")))
                and (doc_type == "All types" or doc_type == publication_type(row))]
    st.subheader("Publications")
    if not filtered:
        st.info("No publications match these filters.")
    with st.container(horizontal=True, gap="medium"):
        for row in filtered:
            with st.container(border=True, width=320):
                st.text(row["title"])
                publication = row.get("publication_year")
                year_text = f"Published {publication}" if publication else f"Survey {row['survey_year']}" if row.get("survey_year") else "Local upload"
                st.caption(f"{year_text} · {row.get('page_count', 0)} PDF pages · {row['status'].capitalize()}")
                st.text(row.get("publisher") or "Local document")
                if row.get("warnings"):
                    with st.expander(f"{len(row['warnings'])} processing warnings"):
                        for warning in row["warnings"][:30]:
                            st.text(warning)
                if safe_url(row.get("url", "")):
                    st.link_button("Publisher PDF", row["url"], icon=":material/open_in_new:")


def render_chat(question, result):
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        response = result["answer"]
        if response["status"] == "insufficient":
            st.info(response["summary"])
        else:
            for number, claim in enumerate(response["claims"], 1):
                with st.container(border=True):
                    reference(claim, number)
                    st.text(claim["quote"])
        st.caption(f"{len(result['hits'])} retrieved passages · {result['timings']['total_ms']:.0f} ms")


def research():
    heading("Research Workspace", "Search the indexed collection and trace each result to a source page.")
    with st.expander("Retrieval settings", icon=":material/tune:"):
        mode = st.selectbox("Retrieval method", ["dense", "lexical", "hybrid"], key="research_mode")
        selected = st.multiselect("Restrict to publications", titles, format_func=titles.get)
        rerank = st.checkbox("Rerank passages by term coverage", value=True)
    history = st.session_state.setdefault("conversation", [])
    if not history:
        with st.container(border=True):
            st.subheader("Explore the public-domain archive" if demo else "Explore the Kenya DHS collection")
            st.caption("Start with a suggested question or enter your own. Results are quoted from publisher evidence.")
            for number, item in enumerate(examples):
                if st.button(item, key=f"suggest{number}", icon=":material/arrow_outward:"):
                    st.session_state["suggestion"] = item
    for question, result in history:
        render_chat(question, result)
    question = st.chat_input("Ask about the indexed documents", max_chars=600) or st.session_state.pop("suggestion", None)
    if question:
        with st.spinner("Retrieving publisher evidence…"):
            result = service.execute(question, mode=mode, documents=selected or examples.get(question, []), rerank=rerank)
        history.append((question, result))
        st.session_state["latest_hits"] = result["hits"]
        st.rerun()


def source_inspector():
    heading("Source Inspector", "Compare ranked evidence, page anchors and retrieval scores.")
    with st.form("source_search", border=True):
        query = st.text_input("Search for evidence", value="Senate and each state" if demo else "Mombasa basic drinking water", max_chars=600)
        with st.container(horizontal=True, gap="medium"):
            mode = st.selectbox("Retrieval method", ["lexical", "hybrid", "dense"], width=195)
            selected = st.selectbox("Publication", ["All", *titles], format_func=lambda key: titles.get(key, key), width=280)
            year = st.selectbox("Year", [None, *sorted({item.get("publication_year") or item.get("survey_year") for item in documents} - {None}, reverse=True)],
                                format_func=lambda value: "All years" if value is None else str(value), width=160)
            count = st.selectbox("Results", [5, 10, 20], width=130)
        submitted = st.form_submit_button("Find passages", icon=":material/search:")
    if submitted and query.strip():
        st.session_state["inspector_hits"] = service.execute(query, mode=mode, k=count,
                                                            documents=[] if selected == "All" else [selected], year=year,
                                                            generate=False)["hits"]
    hits = st.session_state.get("inspector_hits", st.session_state.get("latest_hits", []))
    st.subheader("Ranked passages")
    if not hits:
        st.info("Search for a passage or ask a question in the Research Workspace.")
    for number, row in enumerate(hits, 1):
        chunk = row["chunk"]
        with st.expander(f"{number}. {chunk['title']} · {chunk['location']} · score {row['score']:.3f}", expanded=number == 1):
            reference(chunk)
            st.text(chunk["text"])
            st.caption(f"Chunk {chunk['id'][:12]} · version {chunk['version']}")


@st.cache_data(show_spinner=False, max_entries=64)
def intelligence_rows(signature):
    chunks = service.store.chunks("table")
    return [chunk for chunk in chunks if (chunk.document, chunk.version) == signature]


def intelligence():
    heading("Document Intelligence", "Inspect document structure and compare source tables.")
    if not documents:
        st.info("Index documents to enable analysis.")
        return
    with st.container(horizontal=True, gap="medium"):
        primary = st.selectbox("Primary publication", list(titles), format_func=titles.get, width=340)
        comparison = st.selectbox("Compare with", ["None", *(key for key in titles if key != primary)],
                                  format_func=lambda key: titles.get(key, key), width=340)
    for identifier in (primary, comparison):
        if identifier == "None":
            continue
        doc = next(item for item in documents if item["id"] == identifier)
        chunks = intelligence_rows((identifier, doc["version"]))
        with st.container(border=True):
            st.subheader(doc["title"])
            st.caption(f"{doc.get('publisher', 'Local upload')} · {doc.get('page_count', 0)} PDF pages · version {doc['version']}")
            st.write(f"{len(chunks):,} table-aware index passages. {sum(chunk.kind == 'table' for chunk in chunks):,} were identified as table rows.")
            distribution = sorted({chunk.section for chunk in chunks if chunk.section})[:8]
            if distribution:
                st.caption("Indexed headings include " + ", ".join(distribution))
            rows = [chunk for chunk in chunks if chunk.kind == "table"]
            if rows:
                with st.expander("Preview extracted tables"):
                    st.dataframe(pd.DataFrame([{"Location": c.location, "Section": c.section, "Extracted row": c.text}
                                               for c in sorted(rows, key=lambda c: (c.location, c.text))[:25]]),
                                 hide_index=True, alt="Preview of extracted rows with source location")
            if safe_url(doc.get("url", "")):
                st.link_button("Open official publication", doc["url"])
            st.caption(doc.get("reuse", "Local document. Check ownership before exporting."))


def evaluation():
    heading("Evaluation Dashboard", "Compare retrieval strategies and answer quality on the locked benchmark.")
    runs = service.runs()
    if not runs:
        st.info("Run python -m rag.evaluate to generate evaluation records.")
        return
    runs.sort(key=lambda run: ({"final": 2, "heldout": 1}.get(run["split"], 0), run["timestamp"]), reverse=True)
    pick = st.selectbox("Evaluation run", list(range(len(runs))), format_func=lambda index:
                        f"{'Historical selection' if runs[index]['split'] == 'heldout' else runs[index]['split'].capitalize()} · {runs[index]['run_id']}")
    run = runs[pick]
    full = pd.DataFrame(run["combinations"])
    strategy = st.radio("Chunking", list(dict.fromkeys(full["strategy"])), horizontal=True,
                        index=list(dict.fromkeys(full["strategy"])).index("table") if "table" in set(full["strategy"]) else 0)
    frame = full[full["strategy"] == strategy].copy()
    ranked = frame.sort_values(["recall", "citation_correctness"], ascending=False)
    passing = ranked[ranked["gates"].map(lambda gates: all(gates.values()))]
    best = (passing if not passing.empty else ranked).iloc[0]
    scores("Top recall among configurations meeting all quality gates, when available.",
           [("Recall@" + str(run["k"]), f"{best['recall']:.1%}", "Mean relevant source-page recall."),
            ("Citation correctness", f"{best['citation_correctness']:.1%}" if pd.notna(best['citation_correctness']) else "N/A", "Share of citations supporting a labelled fact."),
            ("Abstention accuracy", f"{best['abstention_accuracy']:.1%}", "Share of unanswerable questions correctly declined."),
            ("API spend", f"${best['api_cost_usd']:.2f}", "Offline generation run.")])
    frame["Experiment"] = frame["mode"].str.capitalize() + frame["rerank"].map({True: " + rerank", False: ""})
    chart = alt.Chart(frame).mark_bar(cornerRadiusEnd=3, color="#00796B").encode(
        x=alt.X("recall:Q", title="Mean recall", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
        y=alt.Y("Experiment:N", sort="-x", title=None),
        tooltip=[alt.Tooltip("Experiment"), alt.Tooltip("recall", format=".1%"), alt.Tooltip("p95_ms", format=".1f")],
    ).properties(height=210)
    st.altair_chart(chart, alt="Mean source-page recall by retrieval configuration")
    display = frame[["Experiment", "recall", "citation_correctness", "answerable_correctness", "abstention_accuracy", "p95_ms"]]
    st.dataframe(display, hide_index=True, alt="Benchmark metrics and p95 latency by configuration",
                 column_config={name: st.column_config.NumberColumn(label, format="percent")
                                for name, label in (("recall", "Recall"), ("citation_correctness", "Citations"),
                                                    ("answerable_correctness", "Answer correctness"), ("abstention_accuracy", "Abstention"))})
    st.caption(f"{best['n']} questions · {best['n_answerable']} answerable · {best['n_unanswerable']} negative · benchmark {run['benchmark_sha256'][:12]}")
    with st.expander("Representative cases and quality gates"):
        st.write(best["key"])
        st.json(best["gates"], expanded=True)
        cases = run["cases"][best["key"]]
        examples = [row for row in cases if row["correct"]][:3] + [row for row in cases if not row["correct"]][:3]
        st.dataframe(pd.DataFrame([{"Question": row["id"], "Category": row["category"],
                                    "Outcome": "Correct" if row["correct"] else "Needs review",
                                    "Facts found": row["facts_found"], "Expected facts": row["expected_facts"]}
                                   for row in examples]), hide_index=True, alt="Sample benchmark successes and failures")
    st.download_button("Export run metrics", data=frame.to_csv(index=False).encode(), file_name="evaluation-metrics.csv", mime="text/csv")


def monitor():
    heading("System Monitoring", "Inspect index health, processing warnings and local performance.")
    events = service.store.events()
    count = sum(item.get("chunks", {}).get("table", 0) for item in documents)
    warning_count = sum(len(item.get("warnings", [])) for item in documents)
    scores("Timings reflect this local vault. The first retrieval also builds its index.",
           [("Document versions", len(documents), "Registered document versions."),
            ("Table-aware chunks", f"{count:,}", "Source-addressable index rows."),
            ("Page warnings", warning_count, "Blank or unreadable pages are retained in metadata."),
            ("Failed ingestions", sum(item["status"] == "error" and item["event"] == "ingest" for item in events),
             "Recent local ingestion failures.")])
    with st.container(border=True):
        st.subheader("Recent query timings")
        data = pd.DataFrame([item for item in reversed(events) if item["event"] in ("answer", "search")])
        if data.empty:
            st.info("Run a local search to collect timing data.")
        else:
            st.line_chart(data, y="milliseconds", y_label="Milliseconds", x_label="Query sequence",
                          alt="Recent local search and answer latency")
    with st.container(border=True):
        st.subheader("Evaluation history")
        rows = [{"Run": run["run_id"], "Split": run["split"], "Timestamp": run["timestamp"]} for run in service.runs()]
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Local evaluation run history")
        else:
            st.caption("No evaluation runs recorded.")


st.sidebar.markdown("### ZENIK.AI")
st.sidebar.caption("Public archive" if demo else "Document Intelligence")
pages = [
    st.Page(research, title="Research Workspace", icon=":material/manage_search:", default=True),
    st.Page(library, title="Document Library", icon=":material/library_books:"),
    st.Page(source_inspector, title="Source Inspector", icon=":material/find_in_page:"),
    st.Page(intelligence, title="Document Intelligence", icon=":material/table_view:"),
    st.Page(evaluation, title="Evaluation Dashboard", icon=":material/assessment:"),
    st.Page(monitor, title="System Monitoring", icon=":material/monitor_heart:"),
]
navigation = st.navigation(pages, position="sidebar")
st.sidebar.divider()
st.sidebar.caption(f"{len(documents)} document versions · Local evidence mode")
navigation.run()
