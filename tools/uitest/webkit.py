#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tiến trình con của test UI: dựng trang bằng WebKit2GTK trên `broadwayd` (không cần màn hình).

stdin: {"url", "khung": [[rộng, cao]], "buoc": [{"ten", "js", "cho_ms", "anh"}]}
stdout (dòng cuối, sau "KQ "): [{"khung", "ten", "kq"}] – `kq` là giá trị chuỗi JSON mà `js` trả về.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time


def main():
    spec = json.load(sys.stdin)
    run = tempfile.mkdtemp(prefix="uitest-")
    n = os.getpid() % 400
    man = f":{100 + n}"
    os.environ["XDG_RUNTIME_DIR"] = run
    bd = subprocess.Popen(["broadwayd", "-p", str(8600 + n), "-a", "127.0.0.1", man],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(0.8)
        os.environ.update(GDK_BACKEND="broadway", BROADWAY_DISPLAY=man, XDG_CACHE_HOME=run, XDG_DATA_HOME=run)
        os.environ.pop("DISPLAY", None)
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("WebKit2", "4.0")
        from gi.repository import Gdk, GLib, Gtk, WebKit2
        if not Gtk.init_check(sys.argv)[0]:
            raise SystemExit("khong mo duoc GTK")
        Gtk.Settings.get_default().set_property("gtk-xft-dpi", 96 * 1024)
        Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
        Gdk.Screen.get_default().set_resolution(96.0)
        ctx = GLib.MainContext.default()

        def doi(xong, han=30.0):
            t = time.monotonic() + han
            while not xong():
                if time.monotonic() > t:
                    raise SystemExit("het gio cho trang")
                if not ctx.iteration(False):
                    time.sleep(0.005)

        def nghi(ms):
            t = time.monotonic() + ms / 1000.0
            doi(lambda: time.monotonic() >= t)

        def js(view, code):
            ra = []

            def xong(v, res):
                try:
                    ra.append(v.run_javascript_finish(res).get_js_value().to_string())
                except GLib.Error as e:
                    ra.append(json.dumps({"loi_js": str(e)}))
            view.run_javascript(code, None, xong)
            doi(lambda: ra)
            return ra[0]

        out = []
        for rong, cao in spec["khung"]:
            win = Gtk.OffscreenWindow()
            view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
            view.set_size_request(rong, cao)
            win.add(view)
            win.show_all()
            xong = []
            view.connect("load-changed", lambda v, ev: ev == WebKit2.LoadEvent.FINISHED and xong.append(1))
            view.load_uri(spec["url"])
            doi(lambda: xong)
            nghi(spec.get("cho_tai_ms", 1500))
            for b in spec["buoc"]:
                kq = js(view, b["js"])
                if b.get("cho_ms"):
                    nghi(b["cho_ms"])
                if b.get("anh"):
                    anh = []
                    view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None,
                                      lambda v, res: anh.append(v.get_snapshot_finish(res)))
                    doi(lambda: anh)
                    anh[0].write_to_png(f"{b['anh']}_{rong}.png")
                out.append({"khung": rong, "ten": b.get("ten", ""), "kq": kq})
            win.destroy()
        print("KQ " + json.dumps(out), flush=True)
    finally:
        bd.terminate()
        shutil.rmtree(run, ignore_errors=True)


if __name__ == "__main__":
    main()
    os._exit(0)          # WebKit đôi khi treo / lỗi khi dọn dẹp lúc thoát
