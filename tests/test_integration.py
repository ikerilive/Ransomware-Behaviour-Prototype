"""End-to-end test that creates only disposable files in the project sandbox."""
import tempfile
import time
import unittest
from pathlib import Path
from guard.monitor import MonitorService
from guard.simulator import ScenarioRunner
from guard.storage import Store
from guard.paths import setup_workspace


class IntegratedTest(unittest.TestCase):
    def test_monitor_raises_alert_on_safe_simulation(self):
        setup_workspace()
        with tempfile.TemporaryDirectory() as td:
            store=Store(Path(td)/'test.sqlite3')
            monitor=MonitorService(store,poll_interval=0.06)
            runner=ScenarioRunner(store)
            monitor.start()
            try:
                time.sleep(0.2)
                rid=runner.run('ransomware_like',count=36,delay=0.07,async_run=True)
                until=time.time()+20
                while runner.running and time.time()<until:
                    time.sleep(0.1)
                self.assertFalse(runner.running,"Scenario did not complete")
                time.sleep(0.4)
                self.assertGreater(len(store.all_experiment_events(rid)),30)
                self.assertGreater(len(store.all_alerts_for_run(rid)),0)
            finally:
                monitor.stop()


if __name__=='__main__':
    unittest.main()
