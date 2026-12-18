"""Test đọc trạng thái AGV (khoá trang)."""
import sys, os, json, tempfile, shutil, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import agv_state
from pathlib import Path


class TestAgvState(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._orig_phien = agv_state.PHIEN_FILE
        self._orig_status = agv_state.STATUS_FILE
        agv_state.PHIEN_FILE = Path(self._tmp) / "phien.json"
        agv_state.STATUS_FILE = Path(self._tmp) / "status.json"

    def tearDown(self):
        agv_state.PHIEN_FILE = self._orig_phien
        agv_state.STATUS_FILE = self._orig_status
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_missing_files_nghi(self):
        """Thiếu file = NGHI."""
        st = agv_state.get_lock_state()
        self.assertEqual(st["lock"], "nghi")

    def test_nghi_state(self):
        agv_state.PHIEN_FILE.write_text(json.dumps({"state": "NGHI"}))
        st = agv_state.get_lock_state()
        self.assertEqual(st["lock"], "nghi")

    def test_chay_xe_no_proto(self):
        agv_state.PHIEN_FILE.write_text(json.dumps({"state": "CHAY_XE"}))
        agv_state.STATUS_FILE.write_text(json.dumps({"proto": False}))
        st = agv_state.get_lock_state()
        self.assertEqual(st["lock"], "no_esp")

    def test_chay_xe_proto_ok(self):
        agv_state.PHIEN_FILE.write_text(json.dumps({"state": "CHAY_XE"}))
        agv_state.STATUS_FILE.write_text(json.dumps({"proto": True, "state": "PROTO"}))
        st = agv_state.get_lock_state()
        self.assertEqual(st["lock"], "ok")


if __name__ == "__main__":
    unittest.main()
