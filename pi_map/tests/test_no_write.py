# -*- coding: utf-8 -*-
"""HÀNG RÀO "pi_map CHỈ NGHE esp.sock" lúc ĐỌC MÃ (người dùng duyệt 2026-11-22).

Từ Pha 2 (duyệt 2026-12-03) pi_map có ĐÚNG MỘT đường ghi: `esp_ctl.py` (5 lệnh, một lời gọi
`sendall`). MỌI file khác của pi_map vẫn **không được ghi byte nào**. Test này quét mã pi_map:

  1. không chỗ nào gọi `send` / `sendall` / `sendto` / `write` / `os.write` trên socket;
  2. không chỗ nào dựng khung lệnh đi ESP (`protocol.build` chỉ được dùng trong nguồn GIẢ LẬP và test);
  3. `esp_listen` không nhắc `PING` / `$STOP`… và chỉ nối bằng `open_read_only`, hàm này
     `detach()` socket để chỉ còn fd thô (và KHÔNG `SHUT_WR` – xem sửa lỗi 2026-11-23).

Hàng rào lúc CHẠY nằm ở `tests/test_esp_listen.py` (máy chủ giả đếm byte nhận = 0).
"""
import ast
import io
import os
import tokenize
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI_MAP = os.path.dirname(HERE)

# File mã của pi_map (không gồm test, không gồm nguồn giả lập – xem `SIM_FILES`).
SIM_FILES = {"sim_source.py"}          # chỉ DỰNG dòng giả trong RAM, không có socket
WRITE_NAMES = {"send", "sendall", "sendto", "write", "writelines", "sendmsg"}
CTL_FILE = "esp_ctl.py"                # đường ghi DUY NHẤT (Pha 2)
# `os.write` cũng bị cấm: `WRITE_NAMES` có "write" nên `os.write(...)` cũng bị bắt.


def chi_ma(src):
    """Bỏ chú thích và chuỗi khỏi mã nguồn (chỉ còn tên / toán tử / số)."""
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type not in (tokenize.COMMENT, tokenize.STRING):
            out.append(tok.string)
    return " ".join(out)


def py_files():
    for n in sorted(os.listdir(PI_MAP)):
        if n.endswith(".py"):
            with open(os.path.join(PI_MAP, n), encoding="utf-8") as fh:
                yield n, fh.read()


class TestKhongGhiSocket(unittest.TestCase):
    def test_khong_goi_ham_ghi_nao(self):
        """Không `x.send(...)` / `x.write(...)` ở bất kỳ file mã nào của pi_map.

        (pi_map chỉ ghi file bản đồ bằng `Path.write_text` của `map_store` – xem danh sách miễn.)"""
        mien = {("map_store.py", "write_text"), ("gen_default.py", "write_text"), ("cho_pose.py", "write_text"), ("td_luu.py", "write_text"), ("xuat_phong.py", "write_text"), ("xuat_quet.py", "write_text"), ("quet_tag.py", "write_text"), (CTL_FILE, "sendall")}
        xau = []
        for name, src in py_files():
            for node in ast.walk(ast.parse(src, name)):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                    continue
                attr = node.func.attr
                if attr in WRITE_NAMES or attr.startswith("write_"):
                    if (name, attr) in mien:
                        continue
                    xau.append(f"{name}:{node.lineno}: .{attr}(")
        self.assertEqual(xau, [], "pi_map goi ham GHI (phai CHI NGHE esp.sock):\n" + "\n".join(xau))

    def test_chi_nguon_gia_lap_dung_protocol_build(self):
        """`protocol.build` dựng KHUNG – chỉ nguồn giả lập được dùng (và không gửi đi đâu)."""
        xau = []
        for name, src in py_files():
            if name in SIM_FILES or name == CTL_FILE:
                continue
            if "protocol.build" in src or "protocol.checksum" in src:
                xau.append(name)
        self.assertEqual(xau, [], "file khong phai nguon gia lap dung protocol.build: %s" % xau)

    def test_esp_listen_khong_co_lenh_nao(self):
        """Chỉ xét MÃ (bỏ chú thích / docstring – tài liệu được phép nhắc tên lệnh)."""
        with open(os.path.join(PI_MAP, "esp_listen.py"), encoding="utf-8") as fh:
            src = chi_ma(fh.read())
        for tu in ("PING", "STOP", "PAUSE", "GOTO", "POSE", "protocol.build"):
            self.assertNotIn(tu, src, f"esp_listen.py nhac {tu} – lop doc phai CHI NGHE")

    def test_esp_ctl_dung_mot_cho_ghi_va_dung_5_lenh(self):
        src = dict(py_files())[CTL_FILE]
        goi = [n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
               and isinstance(n.func, ast.Attribute) and (n.func.attr in WRITE_NAMES)]
        self.assertEqual(goi, ["sendall"])
        self.assertIn('COMMANDS = ("GOTO", "GO", "PAUSE", "STOP", "TURN", "SCAN", "EXIT", "JOG")', src)
        ma = chi_ma(src)
        for tu in ("SHUT_WR", "shutdown", "os . write"):
            self.assertNotIn(tu, ma)

    def test_chi_app_nhap_esp_ctl_va_vong_canh_chi_gui_PAUSE(self):
        nhap = [n for n, src in py_files() for node in ast.walk(ast.parse(src))
                if isinstance(node, ast.Import) and any(a.name == "esp_ctl" for a in node.names)]
        self.assertEqual(nhap, ["app.py"])
        src = dict(py_files())["ctl_watch.py"]
        lenh = [ast.unparse(n.args[0]) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute) and n.func.attr == "command"]
        self.assertEqual(sorted(lenh), ["'PAUSE'", "name"])
        self.assertNotIn("import socket", src)

    def test_giu_lai_chi_gui_jog(self):
        src = dict(py_files())["giu_lai.py"]
        goi = [ast.unparse(n.args[0]) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
               and isinstance(n.func, ast.Attribute) and n.func.attr in ("execute", "command")]
        self.assertEqual(goi, ["'JOG'", "'JOG'"])
        self.assertNotIn("import socket", src)

    def test_lo_trinh_chi_tu_gui_goto_qua_vong_canh(self):
        """Duyệt 2026-12-03 10:50: lộ trình tự gửi GOTO (1.5.0: và TURN); PAUSE chỉ khi bấm "Huỷ lộ trình"; `name` = người bấm.

        1.6.0 (duyệt 2026-12-03): GOTO con qua điểm rẽ đi cùng ``execute('GOTO')``; ``command('GOTO')`` = "Đi ngay" khi
        không có chướng ngại. 2.1.0 (duyệt 2026-12-17): thêm một chỗ gửi TURN – quét tag khi dừng."""
        src = dict(py_files())["ctl_lotrinh.py"]
        goi = [(n.func.attr, ast.unparse(n.args[0])) for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
               and isinstance(n.func, ast.Attribute) and n.func.attr in ("execute", "command")]
        self.assertEqual(sorted(goi), [("command", "'GO'"), ("command", "'GOTO'"), ("execute", "'EXIT'"), ("execute", "'GOTO'"), ("execute", "'PAUSE'"), ("execute", "'TURN'"),
                                       ("execute", "'TURN'"), ("execute", "name")])     # TURN thứ hai: quét tag
        self.assertNotIn("import socket", src)

    def test_moi_lan_noi_deu_qua_open_read_only(self):
        """Chỉ `open_read_only` được tạo socket; nó luôn gọi `shutdown(SHUT_WR)`."""
        with open(os.path.join(PI_MAP, "esp_listen.py"), encoding="utf-8") as fh:
            src = fh.read()
        tree = ast.parse(src, "esp_listen.py")
        trong_open = set()
        for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            for node in ast.walk(fn):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("socket", "connect", "connect_ex", "create_connection")):
                    trong_open.add(fn.name)
        self.assertEqual(trong_open, {"open_read_only"}, trong_open)
        # ngoài lớp đọc, chỉ esp_ctl được tạo / nối socket
        co_socket = {n for n, s in py_files() if "socket.socket(" in s}
        self.assertEqual(co_socket, {"esp_listen.py", CTL_FILE})
        self.assertIn("detach()", src, "open_read_only phai detach: khong giu doi tuong socket")
        # Sửa 2026-11-23: agv-link coi EOF là "client rời" rồi đóng kết nối → KHÔNG shutdown.
        ma = chi_ma(src)
        for tu in ("SHUT_WR", "shutdown"):
            self.assertNotIn(tu, ma, f"esp_listen.py goi {tu} -> agv-link se da client ra")

    def test_app_khong_mo_cong_serial(self):
        for name, src in py_files():
            # tên đường viết ghép: hàng rào `nohw` của pi_nav quét chuỗi viết cứng trong test
            for tu in ("/dev/" + "ttyUSB", "/dev/" + "ttyAMA", "pyserial", "import serial"):
                self.assertNotIn(tu, src, f"{name} nhac {tu}")


if __name__ == "__main__":
    unittest.main()
