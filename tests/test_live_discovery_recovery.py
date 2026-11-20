import json
import tempfile
import unittest
from pathlib import Path
from screener.compact import consistent_quotes, paged_quotes, recover_discovery, discovery_frame

class LiveDiscoveryTests(unittest.TestCase):
    def test_actual_count_drift_does_not_abort(self):
        pages = iter([dict(total=2594 if offset < 1750 else 2596, quotes=[
            dict(symbol=f"T{i}") for i in range(offset,min(offset+250,2594 if offset < 1750 else 2596))])
            for offset in range(0,2596,250)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"discovery.json"
            rows = consistent_quotes(lambda *a,**kw: next(pages),None,path)
            self.assertEqual(len(rows),2596)
            self.assertTrue(json.loads(path.read_text())["one_row_drift"])

    def test_overlap_with_unchanged_total_is_deduplicated(self):
        pages = iter([dict(total=501,quotes=[dict(symbol=f"T{i}") for i in range(250)]),
            dict(total=501,quotes=[dict(symbol=f"T{i}") for i in range(249,499)]),
            dict(total=501,quotes=[dict(symbol="T499")])])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"x.json"
            self.assertEqual(len(consistent_quotes(lambda *a,**kw:next(pages),None,path)),500)
            self.assertEqual(json.loads(path.read_text())["duplicates_skipped"],1)

    def test_malformed_duplicate_page_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp,self.assertRaises(RuntimeError):
            paged_quotes(lambda *a,**kw:dict(total=2,quotes=[dict(symbol="A")]*2),None,Path(tmp)/"x.json")

    def test_failure_preserves_rows_with_partial_coverage(self):
        calls=[]
        def screen(*a,**kw):
            if calls:
                raise TimeoutError("provider stopped")
            calls.append(True)
            return dict(total=500,quotes=[dict(symbol=f"T{i}",exchange="NMS",shortName=f"Company {i}") for i in range(250)])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"x.json"
            with self.assertRaises(TimeoutError):
                consistent_quotes(screen,None,path)
            record=recover_discovery(path,"2026-11-19",TimeoutError())
            self.assertEqual(len(discovery_frame(record,"2026-11-19")),250)
            self.assertEqual(record["status"],"PARTIAL")
            self.assertIn("UNKNOWN",record["completeness"])
            with self.assertRaises(ValueError):
                discovery_frame(record,"2026-11-20")

    def test_large_membership_change_is_bounded_and_saved(self):
        pages=iter([dict(total=501,quotes=[dict(symbol=f"A{i}") for i in range(250)]),
            dict(total=900,quotes=[dict(symbol="B")]),
            dict(total=501,quotes=[dict(symbol=f"C{i}") for i in range(250)]),
            dict(total=1000,quotes=[dict(symbol="D")])])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"x.json"
            with self.assertRaises(RuntimeError):
                consistent_quotes(lambda *a,**kw:next(pages),None,path)
            self.assertTrue(path.with_suffix(".attempt1.json").exists())
            self.assertEqual(len(recover_discovery(path,"2026-11-19",RuntimeError())["quotes"]),250)

    def test_empty_provider_never_becomes_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"x.json"
            with self.assertRaises(RuntimeError):
                consistent_quotes(lambda *a,**kw:dict(total=0,quotes=[]),None,path)
            with self.assertRaises(OSError):
                recover_discovery(path,"2026-11-19",RuntimeError())

if __name__=="__main__":
    unittest.main()
