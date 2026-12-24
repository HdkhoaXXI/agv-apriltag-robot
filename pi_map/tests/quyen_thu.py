# -*- coding: utf-8 -*-
"""Cho các test KHÔNG nói về quyền điều khiển: một tab "w1" đã giữ quyền (test_quyen_lai.py kiểm chính cái khoá)."""
import app as webapp
import quyen_lai

CID = "w1"


def cap(cid=CID):
    """Đặt quyền về một người giữ là `cid`; đồng hồ đứng yên nên không hết hạn giữa chừng."""
    webapp.QUYEN = quyen_lai.QuyenLai(clock=lambda: 0.0)
    webapp.QUYEN.xin(cid, "máy thử", "127.0.0.1")
    webapp.QUYEN.chuyen = webapp._chuyen_quyen


def may(cid=CID):
    """Trình duyệt giả đang giữ quyền; mọi yêu cầu kèm mã tab ở đầu đề như static/quyen_id.js."""
    cap(cid)
    c = webapp.app.test_client()
    c.environ_base["HTTP_X_AGV_CID"] = cid
    return c
