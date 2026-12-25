# -*- coding: utf-8 -*-
"""Gói test pi_map. Cài HÀNG RÀO "test không chạm phần cứng" cho CẢ tiến trình test ngay khi nạp gói:
mọi lần nối socket tới `~/agv_link/esp.sock`, PTY `esp` hay `/dev/tty*` đều FAIL ngay.

Hàng rào dùng chung với pi_nav (`pi_nav/tests/nohw.py` – CHỈ ĐỌC, không sửa). pi_map nối esp.sock ở
chế độ CHỈ NGHE khi chạy thật, nhưng TEST thì chỉ được dùng socket giả trong thư mục tạm.
"""
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.dirname(_HERE))                                    # pi_map/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(_HERE)), "pi_nav", "tests"))

import nohw          # noqa: E402  (pi_nav/tests/nohw.py)

nohw.install()
# chế độ camera (Thủ công / Agent tự chỉnh): không đọc / ghi file trạng thái thật của Agvtag
os.environ["AGV_V4L2_CHE_DO"] = os.path.join(tempfile.mkdtemp(prefix="agv_che_do_test_"), "che_do.json")
os.environ["AGV_ROOM_FORCE_DEFAULT"] = "1"     # test không phụ thuộc ESP32_AGV/include/config_room.h cục bộ

# Cùng loại hàng rào cho cấu hình thật (2.0.0): test KHÔNG được ghi pi_nav/config/apriltag.yaml.
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(_HERE)), "pi_nav"))
import tag_table     # noqa: E402

_YAML_THAT = os.path.realpath(os.path.join(os.path.dirname(os.path.dirname(_HERE)), "pi_nav", "config",
                                           "apriltag.yaml"))
_ghi_goc = tag_table._write_atomic


def _ghi_co_rao(path, data):
    if os.path.realpath(path) == _YAML_THAT:
        raise AssertionError("TEST dinh ghi apriltag.yaml THAT")
    return _ghi_goc(path, data)


tag_table._write_atomic = _ghi_co_rao


# Test KHÔNG phụ thuộc trạng thái máy thật: mọi đường dẫn mặc định tới file mà web / dịch vụ đang ghi được
# trỏ sang thư mục tạm TRƯỚC khi test nạp `app` (app chép vài đường dẫn lúc import).
import atexit        # noqa: E402
import shutil        # noqa: E402
import subprocess    # noqa: E402
import tempfile      # noqa: E402
from pathlib import Path    # noqa: E402

import agv_state     # noqa: E402
import cho_pose      # noqa: E402
import gen_default   # noqa: E402
import map_store     # noqa: E402
import navconfig     # noqa: E402
import td_luu        # noqa: E402
import tuong_phong   # noqa: E402

TAM = Path(tempfile.mkdtemp(prefix="pi_map_test_"))
atexit.register(shutil.rmtree, str(TAM), True)

# Bản đồ người dùng: thư mục trống = bản đang dùng là khung mặc định.
map_store.USER_DIR = tuong_phong.THU_MUC = TAM / "agv_maps"

# apriltag.yaml: bản đã commit ở HEAD, không phải file trên đĩa (web ghi room_* / bảng tag vào đó).
_yaml_tam = TAM / "apriltag.yaml"
_yaml_tam.write_bytes(subprocess.run(["git", "-C", str(gen_default.REPO), "show", "HEAD:pi_nav/config/apriltag.yaml"],
                                     check=True, stdout=subprocess.PIPE).stdout)
gen_default.APRILTAG_YAML = _yaml_tam
navconfig.DEFAULT_CONFIG = str(_yaml_tam)

# Cấu hình chờ ở mốc (bỏ qua *.local.json của web), tiến độ lộ trình, trạng thái agv-link.
shutil.copy(str(cho_pose.CAU_HINH), str(TAM / "cho_on_dinh.json"))
cho_pose.CAU_HINH = TAM / "cho_on_dinh.json"
td_luu.TEP = TAM / "lo_trinh_tien_do.local.json"
agv_state.PHIEN_FILE = TAM / ("agv" + "_link") / "phien.json"
agv_state.STATUS_FILE = TAM / ("agv" + "_link") / "status.json"
