"""Windows desktop interface. Uses Python's built-in tkinter; no pip packages needed."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import tkinter as tk
from datetime import datetime, timezone
from tkinter import messagebox, ttk
from pathlib import Path

from guard.paths import WORKSPACE_DIR, setup_workspace
from guard.storage import Store, iso_utc
from guard.monitor import MonitorService
from guard.simulator import ScenarioRunner
from guard.evaluation import export_evaluation

BG="#f4f7fb"; INK="#152941"; MUTED="#587088"; ACCENT="#145d88"; RED="#ac263c"; GREEN="#247a55"


def local_time(epoch: float | None) -> str:
    if epoch is None:
        return "—"
    return datetime.fromtimestamp(epoch).strftime("%H:%M:%S")


class GuardApp:
    def __init__(self):
        setup_workspace()
        self.store=Store()
        self.monitor=MonitorService(self.store)
        self.runner=ScenarioRunner(self.store)
        self.root=tk.Tk()
        self.root.title("File Behaviour Guard | Ransomware-like Activity Detection")
        self.root.geometry("1170x780")
        self.root.minsize(870,610)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.style=ttk.Style()
        self.style.theme_use("clam")
        self.style.configure("TFrame",background=BG)
        self.style.configure("TLabel",background=BG,foreground=INK,font=("Segoe UI",10))
        self.style.configure("Heading.TLabel",font=("Segoe UI Semibold",21),foreground=INK)
        self.style.configure("Sub.TLabel",font=("Segoe UI",9),foreground=MUTED)
        self.style.configure("Metric.TLabel",font=("Segoe UI Semibold",18),foreground=ACCENT)
        self.style.configure("TButton",padding=(10,7),font=("Segoe UI",10))
        self.style.configure("Treeview",font=("Consolas",9),rowheight=28)
        self.style.configure("Treeview.Heading",font=("Segoe UI Semibold",9))
        self._build()
        self.refresh()

    def _build(self):
        outer=ttk.Frame(self.root,padding=22)
        outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="File Behaviour Guard",style="Heading.TLabel").pack(anchor="w")
        ttk.Label(outer,text="Final-year cybersecurity proof of concept  |  Continuous monitoring of a safe test folder  |  Not commercial antivirus",style="Sub.TLabel").pack(anchor="w",pady=(2,12))

        control=ttk.Frame(outer)
        control.pack(fill="x",pady=(2,12))
        self.status_text=tk.StringVar(value="Stopped")
        self.status_label=tk.Label(control,textvariable=self.status_text,font=("Segoe UI Semibold",12),fg=RED,bg=BG,padx=12)
        self.status_label.pack(side="left")
        self.start_btn=ttk.Button(control,text="▶ Start monitoring",command=self.start)
        self.start_btn.pack(side="left",padx=5)
        self.stop_btn=ttk.Button(control,text="■ Stop monitoring",command=self.stop)
        self.stop_btn.pack(side="left",padx=5)
        ttk.Button(control,text="Open safe test folder",command=self.open_folder).pack(side="right",padx=5)
        ttk.Button(control,text="Export thesis results (CSV)",command=self.export).pack(side="right",padx=5)
        self.path_text=ttk.Label(outer,text=f"Monitored directory: {WORKSPACE_DIR}",style="Sub.TLabel")
        self.path_text.pack(anchor="w")

        metrics=ttk.Frame(outer)
        metrics.pack(fill="x",pady=(12,14))
        self.metric_values=[]
        for name in ("FILE EVENTS RECORDED","SUSPICIOUS ALERTS","COMPLETED TEST RUNS","MONITOR SESSION"):
            block=ttk.Frame(metrics,padding=(2,2))
            block.pack(side="left",fill="x",expand=True)
            ttk.Label(block,text=name,style="Sub.TLabel").pack(anchor="w")
            var=tk.StringVar(value="—")
            ttk.Label(block,textvariable=var,style="Metric.TLabel").pack(anchor="w")
            self.metric_values.append(var)

        experiments=ttk.LabelFrame(outer,text="Controlled experiments — synthetic files only",padding=(12,10))
        experiments.pack(fill="x",pady=(0,12))
        self.normal_btn=ttk.Button(experiments,text="Normal editing",command=lambda:self.simulate('normal'))
        self.normal_btn.pack(side="left",padx=4)
        self.bulk_btn=ttk.Button(experiments,text="Benign bulk file activity",command=lambda:self.simulate('benign_bulk'))
        self.bulk_btn.pack(side="left",padx=4)
        self.safe_btn=ttk.Button(experiments,text="Simulate ransomware-like behaviour (safe)",command=lambda:self.simulate('ransomware_like'))
        self.safe_btn.pack(side="left",padx=4)
        self.sim_status=tk.StringVar(value="Start monitoring before running an experiment.")
        ttk.Label(experiments,textvariable=self.sim_status,style="Sub.TLabel").pack(side="left",padx=12)

        self.latest_alert=tk.StringVar(value="No suspicious activity detected yet.")
        banner=tk.Label(outer,textvariable=self.latest_alert,anchor="w",justify="left",wraplength=1000,
                        bg="#fff7e9",fg="#774900",padx=14,pady=12,font=("Segoe UI",10))
        banner.pack(fill="x",pady=(0,12))

        notebook=ttk.Notebook(outer)
        notebook.pack(fill="both",expand=True)
        columns_specs=[
            ("Recent events",("time","event","file","run"),("Time","Operation","File path","Experiment run"),(120,125,470,170)),
            ("Alerts",("time","level","reason","run"),("Time","Classification","Reason","Experiment run"),(120,185,510,160)),
            ("Experiments",("run","scenario","label","status"),("Run ID","Scenario","Ground truth","Status"),(165,190,180,130)),
        ]
        self.trees=[]
        for tab,cols,headers,widths in columns_specs:
            frame=ttk.Frame(notebook,padding=8)
            notebook.add(frame,text=tab)
            tree=ttk.Treeview(frame,columns=cols,show="headings",height=12)
            for key,header,width in zip(cols,headers,widths):
                tree.heading(key,text=header)
                tree.column(key,width=width,anchor="w",stretch=True)
            scroll=ttk.Scrollbar(frame,orient="vertical",command=tree.yview)
            tree.configure(yscrollcommand=scroll.set)
            tree.pack(side="left",fill="both",expand=True)
            scroll.pack(side="right",fill="y")
            self.trees.append(tree)
        ttk.Label(outer,text="Only the marked project sandbox is monitored. The simulator never encrypts files and cannot access your personal folders.",style="Sub.TLabel").pack(anchor="w",pady=(10,0))

    def start(self):
        try:
            self.monitor.start()
        except Exception as exc:
            messagebox.showerror("Could not start monitoring",str(exc))

    def stop(self):
        try:
            self.monitor.stop()
        except Exception as exc:
            messagebox.showerror("Could not stop monitoring",str(exc))

    def simulate(self,scenario):
        if not self.monitor.running:
            messagebox.showinfo("Start monitoring first","Click Start monitoring before running test scenarios.")
            return
        try:
            count=7 if scenario=='normal' else 36
            self.runner.run(scenario,count=count,delay=0.06,async_run=True)
        except Exception as exc:
            messagebox.showerror("Scenario not started",str(exc))

    def export(self):
        try:
            info=export_evaluation(self.store)
            def fmt(value):
                return "N/A" if value is None else f"{value:.1%}"
            msg=(f"Results exported to data/processed/\n\n"
                 f"Completed experiments: {info['completed_experiments']}\n"
                 f"Detected suspicious scenarios: {info['true_positives']}\n"
                 f"Missed suspicious scenarios: {info['false_negatives']}\n"
                 f"False alerts in benign runs: {info['false_positives']}\n"
                 f"Detection rate: {fmt(info['detection_rate'])}\n"
                 f"False-positive rate: {fmt(info['false_positive_rate'])}\n\n"
                 "Note: These are results for your safe simulations, not real ransomware.")
            messagebox.showinfo("Experimental CSV export",msg)
        except Exception as exc:
            messagebox.showerror("Export failed",str(exc))

    def open_folder(self):
        path=str(WORKSPACE_DIR)
        try:
            if sys.platform.startswith('win'):
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform=='darwin':
                subprocess.Popen(['open',path])
            else:
                subprocess.Popen(['xdg-open',path])
        except Exception as exc:
            messagebox.showinfo("Safe test folder",path)

    def _update_tree(self,tree,rows):
        for child in tree.get_children():
            tree.delete(child)
        for row in rows:
            tree.insert("", "end", values=row)

    def refresh(self):
        try:
            status=self.monitor.status
            self.status_text.set(f"● {status}")
            self.status_label.configure(fg=GREEN if status=='Monitoring' else RED)
            self.start_btn.configure(state='disabled' if self.monitor.running else 'normal')
            self.stop_btn.configure(state='normal' if self.monitor.running else 'disabled')
            disabled=not self.monitor.running or self.runner.running
            for btn in (self.normal_btn,self.bulk_btn,self.safe_btn):
                btn.configure(state='disabled' if disabled else 'normal')
            self.sim_status.set(self.runner.message)
            events_count,alerts_count,completed=self.store.counts()
            for var,val in zip(self.metric_values,
                               [f"{events_count:,}",str(alerts_count),str(completed), (self.monitor.session_id or "—")[-9:]]):
                var.set(val)
            events=self.store.recent_events(50)
            alerts=self.store.recent_alerts(20)
            runs=self.store.recent_experiments(35)
            self._update_tree(self.trees[0],[(local_time(e['timestamp']),e['event_type'].upper(),e['file_path'],e['run_id'] or 'manual') for e in events])
            self._update_tree(self.trees[1],[(local_time(a['timestamp']),a['level'],a['reason'],a['run_id'] or 'manual') for a in alerts])
            self._update_tree(self.trees[2],[(r['run_id'],r['scenario'],r['label'],r['status']) for r in runs])
            if alerts:
                a=alerts[0]
                self.latest_alert.set(f"⚠ Suspicious behaviour recorded at {local_time(a['timestamp'])}. "
                                      f"{a['reason']}  |  Experiment: {a['run_id'] or 'manual activity'}")
            elif self.monitor.last_error:
                self.latest_alert.set(f"Monitor error: {self.monitor.last_error}")
        except Exception as exc:
            self.sim_status.set(f"Interface refresh warning: {exc}")
        self.root.after(900,self.refresh)

    def close(self):
        if self.runner.running:
            messagebox.showinfo("Experiment in progress","Allow the short synthetic test run to finish before closing the application.")
            return
        try:
            self.monitor.stop()
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__=='__main__':
    GuardApp().run()
