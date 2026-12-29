# -*- coding: utf-8 -*-
"""Nút sang AGV Live: chạy đúng bộ ca dùng chung ở pi_nav/tests/test_chuyen_trang.py (một file JS cho hai trang)."""
import importlib.util
import os

_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pi_nav", "tests", "test_chuyen_trang.py")
_s = importlib.util.spec_from_file_location("chuyen_trang_chung", _P)
_m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(_m)
TestHtml, TestJs, DO_NUT, muon = _m.TestHtml, _m.TestJs, _m.DO_NUT, _m.muon
