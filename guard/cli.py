"""Headless operation for repeatable testing and thesis demonstrations."""
from __future__ import annotations

import argparse
import json
import time
from .paths import setup_workspace
from .storage import Store, iso_utc
from .monitor import MonitorService
from .simulator import ScenarioRunner
from .evaluation import export_evaluation


def main() -> None:
    p=argparse.ArgumentParser(description="Safe ransomware-like file-behaviour prototype")
    p.add_argument('command',choices=['init','monitor','demo','evaluate','ml'])
    p.add_argument('--scenario',choices=['normal','benign_bulk','ransomware_like'],default='ransomware_like')
    p.add_argument('--count',type=int,default=36)
    p.add_argument('--delay',type=float,default=0.06)
    args=p.parse_args()
    setup_workspace()
    store=Store()
    if args.command=='init':
        print('Sandbox created. Only synthetic files will be used for the demonstration.')
    elif args.command=='monitor':
        monitor=MonitorService(store)
        monitor.start()
        print('Continuous monitoring active. Press Ctrl+C to stop.')
        try:
            while True:
                time.sleep(0.7)
                if monitor.last_error:
                    raise RuntimeError(monitor.last_error)
        except KeyboardInterrupt:
            print('Stopping...')
        finally:
            monitor.stop()
    elif args.command=='demo':
        monitor=MonitorService(store)
        monitor.start()
        try:
            time.sleep(0.3)
            runner=ScenarioRunner(store)
            rid=runner.run(args.scenario,args.count,args.delay,async_run=True)
            print('Safe experiment started:',rid)
            while runner.running:
                time.sleep(0.2)
            time.sleep(1)
            alerts=store.all_alerts_for_run(rid)
            print('Scenario:',runner.message)
            print('Alerts:',len(alerts))
            for a in alerts:
                print(iso_utc(a['timestamp']),a['reason'])
        finally:
            monitor.stop()
    elif args.command=='evaluate':
        print(json.dumps(export_evaluation(store),indent=2))
    else:
        from .ml_experiment import train_optional_model
        print(json.dumps(train_optional_model(),indent=2))


if __name__=='__main__':
    main()
