"""Standard-library tests, runnable with: python -m unittest discover -s tests -v"""
import tempfile
import unittest
from pathlib import Path
from guard.detector import DetectionConfig, RollingDetector
from guard.monitor import FileStat, compare_snapshots
from guard.paths import UnsafeWorkspaceError, check_owned_file, safe_experiment_dir, setup_workspace
from guard.storage import Store


class FilesystemDeltaTests(unittest.TestCase):
    def test_recognises_file_creation(self):
        before={}
        after={'experiments/R_a/doc.txt':FileStat(11,50,100)}
        diff=compare_snapshots(before,after,123.0)
        self.assertEqual(diff[0]['event_type'],'created')

    def test_recognises_modification(self):
        before={'doc.txt':FileStat(11,50,100)}
        after={'doc.txt':FileStat(11,70,101)}
        diff=compare_snapshots(before,after,123.0)
        self.assertEqual([d['event_type'] for d in diff],['modified'])

    def test_recognises_rename_and_extension_change(self):
        before={'doc.txt':FileStat(11,50,100)}
        after={'doc.demo':FileStat(11,50,100)}
        diff=compare_snapshots(before,after,123.0)
        self.assertEqual([d['event_type'] for d in diff],['moved'])
        self.assertTrue(diff[0]['extension_changed'])

    def test_recognises_deletion(self):
        diff=compare_snapshots({'doc.txt':FileStat(11,50,100)}, {}, 123.0)
        self.assertEqual([d['event_type'] for d in diff],['deleted'])


class DetectorTests(unittest.TestCase):
    def setUp(self):
        self.detector=RollingDetector(DetectionConfig())

    def add(self,typ,number,at=1000.0,run='R_123'):
        for i in range(number):
            self.detector.feed({'timestamp':at,'event_type':typ,'file_path':f'experiments/{run}/{typ}_{i}.txt',
                                'dest_path':None,'extension_changed':typ=='moved',
                                'run_id':run,'session_id':'M_TEST'})

    def test_flags_mixed_high_volume_behaviour(self):
        self.add('created',13); self.add('modified',10); self.add('moved',10)
        alert=self.detector.decide('M_TEST',1000.1)
        self.assertIsNotNone(alert)
        self.assertEqual(alert['level'],'SUSPICIOUS ACTIVITY')
        self.assertIsNone(self.detector.decide('M_TEST',1000.2))  # cooldown

    def test_does_not_flag_legitimate_bulk_copy(self):
        self.add('created',60,run='B_123')
        self.assertIsNone(self.detector.decide('M_TEST',1000.1))

    def test_expires_old_events(self):
        self.add('created',12,at=1000.0); self.add('modified',10,at=1000.0); self.add('moved',10,at=1000.0)
        self.assertEqual(self.detector.snapshot(1010.0)['event_count'],0)


class StorageTests(unittest.TestCase):
    def test_records_and_reads_event(self):
        with tempfile.TemporaryDirectory() as td:
            store=Store(Path(td)/'db.sqlite3')
            store.begin_session('M1',1000.0)
            store.insert_event({'timestamp':1001.0,'event_type':'created','file_path':'x.txt','session_id':'M1'})
            self.assertEqual(store.counts()[0],1)
            self.assertEqual(store.recent_events()[0]['file_path'],'x.txt')
            store.end_session('M1',1002.0)


class SafetyTests(unittest.TestCase):
    def test_path_traversal_run_id_is_rejected(self):
        setup_workspace()
        with self.assertRaises(UnsafeWorkspaceError):
            safe_experiment_dir('../../documents')


if __name__=='__main__':
    unittest.main()
