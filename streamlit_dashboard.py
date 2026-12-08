"""Optional Streamlit dashboard, uses same tested core as desktop version.

Install optional requirements, then run:
    python -m streamlit run streamlit_dashboard.py
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import streamlit as st

from guard.paths import DATA_DIR, WORKSPACE_DIR, setup_workspace
from guard.storage import Store
from guard.monitor import MonitorService
from guard.simulator import ScenarioRunner
from guard.evaluation import export_evaluation

st.set_page_config(page_title="File Behaviour Guard",page_icon="🛡️",layout="wide")
setup_workspace()

@st.cache_resource
def services():
    store=Store()
    return store,MonitorService(store),ScenarioRunner(store)

store, monitor, runner=services()
st.title("🛡️ File Behaviour Guard")
st.caption("Educational proof of concept · Continuous file monitoring · Synthetic activity only · Not production antivirus")
st.code(str(WORKSPACE_DIR),language=None)

left,right=st.columns([2,3])
with left:
    if st.button("▶ Start monitoring",disabled=monitor.running,use_container_width=True):
        try: monitor.start(); st.success("The observer is running continuously in the background.")
        except Exception as exc: st.error(str(exc))
with right:
    if st.button("■ Stop monitoring",disabled=not monitor.running,use_container_width=True):
        try: monitor.stop(); st.info("Monitoring stopped.")
        except Exception as exc: st.error(str(exc))

st.subheader("Run safe experiments")
c1,c2,c3=st.columns(3)
for column,kind,title in [(c1,'normal','Normal editing'),(c2,'benign_bulk','Benign bulk file activity'),
                          (c3,'ransomware_like','Simulate ransomware-like activity')]:
    with column:
        if st.button(title,disabled=not monitor.running or runner.running,use_container_width=True):
            try:
                rid=runner.run(kind,count=7 if kind=='normal' else 36,delay=0.06)
                st.toast(f"Started {kind.replace('_',' ')}: {rid}")
            except Exception as exc:
                st.error(str(exc))

st.caption("The simulator does not encrypt, spread, persist, or access personal files. It only touches disposable synthetic test files.")

@st.fragment(run_every="2s")
def live_view():
    status=monitor.status
    if status=='Monitoring': st.success("● Monitoring continuously")
    elif status=='Error': st.error(f"Monitor error: {monitor.last_error}")
    else: st.warning("● Monitoring stopped")
    if runner.running: st.info(runner.message)
    n_events,n_alerts,n_runs=store.counts()
    a,b,c=st.columns(3)
    a.metric("File events",n_events)
    b.metric("Suspicious alerts",n_alerts)
    c.metric("Completed experiments",n_runs)
    alerts=store.recent_alerts(10)
    if alerts:
        st.warning(f"Latest alert: {alerts[0]['reason']} (Run: {alerts[0]['run_id'] or 'manual'})")
    s1,s2=st.tabs(["Recent file events","Alert history"])
    with s1:
        events=store.recent_events(80)
        if events:
            st.dataframe([{'Time':datetime.fromtimestamp(e['timestamp']).strftime('%H:%M:%S'),
                           'Event':e['event_type'],'File':e['file_path'],'Run ID':e['run_id'] or ''}
                          for e in events],hide_index=True,use_container_width=True)
        else: st.info("Start monitoring and create a test file to see events.")
    with s2:
        if alerts: st.dataframe(alerts,hide_index=True,use_container_width=True)
        else: st.info("No suspicious patterns have been detected yet.")

live_view()

st.divider()
if st.button("Export results to CSV",disabled=runner.running):
    try:
        result=export_evaluation(store)
        st.session_state['result']=result
        st.success(f"Saved {result['completed_experiments']} complete experiments to data/processed/.")
    except Exception as exc:
        st.error(str(exc))
if 'result' in st.session_state:
    result=st.session_state['result']
    st.json(result,expanded=False)
    p=Path(result['results_path'])
    if p.exists():
        st.download_button("Download experiment results",data=p.read_bytes(),file_name="scenario_results.csv",mime="text/csv")
    p=Path(result['features_path'])
    if p.exists():
        st.download_button("Download behavioural feature data",data=p.read_bytes(),file_name="features.csv",mime="text/csv")
