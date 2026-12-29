"""Staged Phase 3 application. Public and local modes use the same evidence pipeline."""
import json
import os
from pathlib import Path

import streamlit as st

from kenya.guarded import VERSION, workspace

MODE=os.getenv("KENYA_PHASE3_MODE","public")
VIEWS=("Research Workspace","Document Library","Indicator Explorer","Source and Citation Inspector",
       "Document Comparison","Evaluation and Limitations")
st.set_page_config(page_title="Kenya Public Data & Policy | ZENIK.AI",layout="wide")
st.markdown("""
<style>
.block-container{max-width:1170px;padding-top:2.4rem}
[data-testid=stSidebar]{background:var(--secondary-background-color)}
[data-testid=stMetric]{border:1px solid #cddfda;border-radius:12px;padding:12px}
@media(max-width:700px){.block-container{padding:1.8rem 1rem} h1{font-size:1.75rem!important;line-height:1.15!important}}
</style>
""",unsafe_allow_html=True)


@st.cache_resource
def model(mode):
    if mode=="local":
        from rag.store import Store
        from kenya.acquire import ROOT
        vault=ROOT/"local.sqlite3"
        fixture=ROOT/"phase2"/"local-series.json"
        if not vault.is_file() or not fixture.is_file():
            raise FileNotFoundError("Build the local vault and provide the historical indicator fixture.")
        return workspace("local",Store(vault),fixture)
    return workspace(mode)


def cite(result, expanded=True):
    for item in result["claims"]:
        with st.expander(f"{item['title']} · {item['location']}",expanded=expanded):
            st.caption(item["publisher"])
            st.write(item["excerpt"])
            st.link_button("Open official source",item["source"])
            if api:=app.docs[item["document"]].get("api"):
                st.link_button("Open indicator API",api)


def display(result):
    st.caption(result["mode"])
    state=result["status"]
    if state=="supported":
        st.write(result["answer"])
    elif state=="partial":
        st.warning(result["answer"])
    else:
        st.info(result["answer"])
    if result["claims"]:
        cite(result)


st.sidebar.title("ZENIK.AI")
view=st.sidebar.radio("Workspace",VIEWS)
st.sidebar.caption("Kenyan public demonstration" if MODE=="public" else "Local research · 39-publication PDF vault")
st.sidebar.markdown("[American archival demonstration](https://zenik-document-intelligence.streamlit.app/)")
st.title("Kenya Public Data & Policy")
st.caption("Enterprise Document Intelligence & RAG")
try:
    app=model(MODE)
except (ValueError,OSError,KeyError):
    st.error("The selected evidence collection could not be verified.")
    st.stop()
st.header(view)
examples={
    "Absolute percentage-point gap":"What was the absolute gap for Kenya's electricity access in 2019 and 2023?",
    "Average then compare":"Compare the average Kenya access to electricity in 2019 and 2020 with 2023.",
    "Rank three annual readings":"Rank Kenya's real GDP growth for 2019, 2020 and 2023.",
    "Compare publication scope":"Summarize the topics in Motorization Management in Kenya and Managing County Assets and Liabilities in Kenya.",
}
if view=="Research Workspace":
    st.write("Ask about Kenyan publication summaries or verified indicators. Results show their source and coverage.")
    example=st.selectbox("Suggested question",["Choose an example"]+list(examples))
    if example in examples and st.button("Run example"):
        st.session_state.phase3_question=examples[example]
        st.session_state.phase3_answer=app.ask(examples[example])
    with st.form("phase3-ask"):
        question=st.text_area("Research question",max_chars=650,key="phase3_question")
        submit=st.form_submit_button("Search and verify",type="primary")
    if submit and question.strip():
        st.session_state.phase3_answer=app.ask(question)
    if "phase3_answer" in st.session_state:
        display(st.session_state.phase3_answer)

elif view=="Document Library":
    query=st.text_input("Search publication titles or subjects").casefold()
    items=[row for row in app.docs.values() if row["id"] not in {series["id"] for series in app.series}]
    topic=st.selectbox("Subject",["All subjects"]+sorted({row["category"] for row in items}))
    shown=[row for row in items if (topic=="All subjects" or row["category"]==topic) and query in
           f"{row['title']} {row['category']} {row.get('summary','')}".casefold()]
    st.caption(f"{len(shown)} matching publications")
    for row in shown:
        with st.expander(row["title"]):
            st.caption(f"{row['publisher']} · {row.get('publication_date') or 'Date unavailable'}")
            if row.get("summary"):
                st.write(row["summary"])
                st.caption("Curated summary of the publisher abstract")
                st.link_button("Licence",row["rights_url"])
            else:
                st.write("Local PDF research source")
            st.link_button("Publisher record",row["source_url"])

elif view=="Indicator Explorer":
    series={row["title"]:row for row in app.series}
    selected=series[st.selectbox("Annual national indicator",list(series))]
    years=sorted(map(int,selected["values"]))
    beginning,end=st.slider("Observation years",min_value=years[0],max_value=years[-1],value=(years[0],years[-1]))
    observations=[{"year":year,"value":float(selected["values"][str(year)])}
                  for year in years if beginning<=year<=end]
    st.line_chart(observations,x="year",y="value",x_label="Reporting year",y_label=selected["unit"])
    st.caption(f"{selected['unit']} · {selected['publisher']}")
    with st.expander("Definition and attribution"):
        st.write(selected["definition"])
        st.caption(selected["attribution"])
        st.link_button("World Bank indicator",selected["source_url"])
        st.link_button("Official API data",selected["api"])

elif view=="Source and Citation Inspector":
    result=st.session_state.get("phase3_answer")
    if result is None:
        st.info("Run a research question to inspect its evidence and calculation.")
    else:
        cite(result)
        if result["values"]:
            with st.expander("Retrieved evidence values"):
                st.dataframe(result["values"],hide_index=True)
        if result["calculation"]:
            with st.expander("Calculation and measurement unit"):
                st.json(result["calculation"])
        if result["reason"]:
            st.info(result["answer"])

elif view=="Document Comparison":
    titles={row["title"]:row for row in app.publications}
    compare=st.multiselect("Choose up to two publication summaries",list(titles),max_selections=2)
    if len(compare)==2:
        query="Summarize the topics in "+ " and ".join(f'"{title}"' for title in compare)
        display(app.ask(query))
    else:
        st.info("Select two publications to compare their recorded scope and open both official sources.")

else:
    coverage=st.columns(3)
    coverage[0].metric("Cleared publisher summaries",len(app.publications))
    coverage[1].metric("Annual indicator series",len(app.series))
    coverage[2].metric("Annual observations",sum(len(item["values"]) for item in app.series))
    st.write("The public demo searches curated summaries and annual national data. The separate local workspace includes the 39-publication PDF vault and selected verified county statistics. The archival demonstration is hosted separately.")
    st.write("Reported calculations use compatible indicator definitions. Missing values and incompatible estimates can trigger clarification, partial evidence or abstention.")
    path=Path("reports")/f"kenya-phase3-final-{MODE}-summary.json"
    if path.exists():
        report=json.loads(path.read_text(encoding="utf-8"))
        st.subheader("Frozen final evaluation")
        st.caption(f"{report['version']} · {report['mode']} scope · {report['cases']} cases")
        st.dataframe([{"Metric":name,"Numerator":value["numerator"], "Denominator":value["denominator"]}
                      for name,value in report["metrics"].items()
                      if name not in {"coverage","error_rate","cross_year"}],hide_index=True)
    st.caption(f"{VERSION} · No external model or paid service required. Scores refer to the earlier frozen engine. Preview guardrails have regression checks only. Independent label review is pending.")
