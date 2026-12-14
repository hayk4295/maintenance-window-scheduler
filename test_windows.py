from datetime import timedelta
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from windows import wall_to_utc

ROOT = Path(__file__).resolve().parent


def cli(plan, *args):
    return subprocess.run([sys.executable, str(ROOT / "windows.py"), str(plan), *args],
                          capture_output=True, text=True, timeout=10)


class WindowTests(unittest.TestCase):
    def test_active_and_next_include_local_zone_conversion(self):
        result = cli(ROOT / "plan.json", "--at", "2027-01-12T09:00:00Z", "--service", "api")
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(result.stdout)
        self.assertEqual([w["id"] for w in state["active"]], ["api-test"])
        self.assertEqual(state["active"][0]["duration_minutes"], 30)
        self.assertEqual(state["overlaps"], [])
        self.assertIsNone(state["next"])

    def test_nonexistent_dst_time_rejected(self):
        with self.assertRaisesRegex(ValueError, "Nonexistent"):
            wall_to_utc("2027-03-14T02:30", ZoneInfo("America/New_York"))

    def test_ambiguous_dst_time_requires_fold(self):
        zone = ZoneInfo("America/New_York")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            wall_to_utc("2027-11-07T01:30", zone)
        self.assertEqual(wall_to_utc("2027-11-07T01:30", zone, 1)
                         - wall_to_utc("2027-11-07T01:30", zone, 0), timedelta(hours=1))

    def test_overlap_detected_by_utc_in_same_service(self):
        with TemporaryDirectory() as temp:
            p = Path(temp) / "test.json"
            first = {"id":"a","service":"api","zone":"Asia/Yerevan",
                     "start":"2027-01-12T12:00","end":"2027-01-12T13:00"}
            second = {"id":"b","service":"api","zone":"Etc/UTC",
                      "start":"2027-01-12T08:30","end":"2027-01-12T09:30"}
            p.write_text(json.dumps([first, second, second | {"id":"c","service":"storage"}]))
            result = cli(p, "--at", "2027-01-12T07:00:00Z")
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual([row["windows"] for row in report["overlaps"]], [["a","b"]])
            self.assertEqual(report["next"]["id"], "a")

    def test_reference_time_requires_offset(self):
        result = cli(ROOT / "plan.json", "--at", "2027-01-12T08:00")
        self.assertEqual(result.returncode, 2)
        self.assertIn("UTC offset", result.stderr)
