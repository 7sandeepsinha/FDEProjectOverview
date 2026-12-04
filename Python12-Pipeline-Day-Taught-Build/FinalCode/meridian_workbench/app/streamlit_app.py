"""The operator view: a read-only screen over the files a run already wrote.

Run it locally:   streamlit run app/streamlit_app.py
It never runs a batch and never calls a model, so it needs no key.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # the cloud does not pip-install our package for us

import streamlit as st  # noqa: E402

from meridian_workbench.operator_view import (  # noqa: E402
    check_password,
    find_batches,
    find_pipeline_runs,
    halt_reason,
    headline,
    hide_raw,
    load_batch,
    load_evaluation,
    load_pipeline_run,
    ordered_counts,
    pick_output_dir,
    pipeline_headline,
    shown_rows,
    suggestions_visible,
)

st.set_page_config(page_title="Meridian Workbench", layout="wide")


def password_gate() -> None:
    """Fail closed: no password means no page, unless ALLOW_NO_PASSWORD=1 (local runs only).

    Root-level secrets are also environment variables, so one line works on the cloud and on a
    laptop (where you can `export APP_PASSWORD=...`), and no secrets file is needed to run locally.
    """
    expected = os.environ.get("APP_PASSWORD")
    if st.session_state.get("unlocked"):
        return
    if not expected:
        if os.environ.get("ALLOW_NO_PASSWORD") == "1":
            return
        st.error("APP_PASSWORD is not set. Set it, or set ALLOW_NO_PASSWORD=1 for a local run.")
        st.stop()
    entered = st.text_input("Password", type="password")
    if entered and check_password(entered, expected):
        st.session_state["unlocked"] = True
        st.rerun()
    st.stop()


password_gate()

root = pick_output_dir(ROOT)
folders = find_batches(root)
st.title("Meridian Case Intake Workbench")
st.caption(f"Reading runs from: {root.name}/")

if st.sidebar.radio("View", ["Intake batches", "Pipeline run"]) == "Pipeline run":
    runs = find_pipeline_runs(root)
    if not runs:
        st.info("No finished pipeline run yet. Run `python -m meridian_workbench.pipeline_day`.")
        st.stop()
    picked = st.sidebar.selectbox("Run", [r.parent.name for r in runs])
    run = load_pipeline_run(next(r for r in runs if r.parent.name == picked))
    for line in pipeline_headline(run):
        st.write(line)
    pub = run["publish"]
    if pub is None:
        st.info("The publish gate has not run for this attempt.")
    elif pub["suggestions_published"]:
        st.success("PUBLISHED: facts and suggestions are visible.")
    else:
        st.warning(
            "HELD: facts are published; suggestions are withheld. " + "; ".join(pub["reasons"])
        )
    facts_tab, quality_tab, gate_tab, review_tab = st.tabs(
        ["Candidates", "Quality checks", "Publish gate", "Review queue"]
    )
    with facts_tab:
        st.dataframe(shown_rows(run))
    with quality_tab:
        st.dataframe(run["quality"]["checks"])
    with gate_tab:
        st.dataframe(pub["gates"] if pub else [])
    with review_tab:
        queue = [r for r in run["rows"] if r["review"] == "HUMAN_REVIEW"]
        st.dataframe(queue if suggestions_visible(run) else [])
    st.stop()

if not folders:
    st.info("No runs found yet. Run `python -m meridian_workbench` and reload this page.")
    st.stop()

chosen = st.sidebar.selectbox("Batch", [f.name for f in folders])
batch = load_batch(next(f for f in folders if f.name == chosen))
report = batch["report"]

if report is None:
    st.error(f"This batch halted. {halt_reason(batch['events']) or 'No reason was logged.'}")
    st.dataframe(batch["events"])
    st.stop()

st.subheader(f"Batch {report['batch_id']} · {report['batch_date']} · {report['outcome']}")
st.write(headline(report))
counts = ordered_counts(report)
columns = st.columns(len(counts))
for column, (name, value) in zip(columns, counts, strict=True):
    column.metric(name.capitalize(), value)

fresh = report["freshness"]
if fresh["status"] == "FRESH":
    st.success(f"Shipment data is fresh: newest scan {fresh['newest_scan']}")
else:
    st.warning(f"Shipment data is {fresh['status']}: newest scan {fresh['newest_scan']}")

evaluation = load_evaluation(root)
if evaluation:
    st.markdown(
        f"**AI quality** · {evaluation['eval_set_version']} · prompt {evaluation['prompt_version']}"
    )
    quality = st.columns(4)
    for column, name in zip(
        quality,
        ["structural_validity", "category_correct", "grounded", "abstention_correct"],
        strict=True,
    ):
        measure = evaluation[name]
        column.metric(
            name.replace("_", " ").capitalize(), f"{measure['correct']} of {measure['of']}"
        )

cases_tab, quarantine_tab, files_tab, log_tab = st.tabs(["Cases", "Quarantine", "Files", "Log"])
with cases_tab:
    st.dataframe(report["cases"])
with quarantine_tab:
    if not batch["quarantine"]:
        st.write("Nothing was quarantined in this batch.")
    else:
        show_raw = st.checkbox("Show raw rows (may contain personal text)")
        st.dataframe(hide_raw(batch["quarantine"], show_raw))
with files_tab:
    st.dataframe(report["files"])
with log_tab:
    st.dataframe(batch["events"])
