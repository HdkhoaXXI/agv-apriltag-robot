"""Tim ten /dev/ttyAMA* cua mot UART cua Pi theo NUT DEVICE-TREE, khong doan ten.

Vi sao co module nay (ban 5.20, 2026-11-20):
    Truoc day duong GPIO dung PL011 so 0 tren GPIO14/15, va `dtoverlay=disable-bt` lam no thanh
    `serial0` -> `/dev/ttyAMA0`. Ten do la chac chan nen viet cung duoc.
    Tu ban 5.20 duong GPIO chuyen sang **UART4 tren GPIO8/9** (`dtoverlay=uart4`). UART4 KHONG phai
    `serial0`, va so N trong `/dev/ttyAMAN` do THU TU PROBE cua kernel quyet dinh - phu thuoc nhung
    UART nao dang bat. KHONG DUOC DOAN.

Cach lam: moi cong tty co san `/sys/class/tty/<ten>/device/of_node` tro vao nut device-tree da cap
    cho no. Nut cua UART4 tren BCM2711 la `serial@7e201800` - lay tu device-tree cua chinh may:
        $ cat /proc/device-tree/__symbols__/uart4      ->  /soc/serial@7e201800
    Vay chi can quet `/sys/class/tty/ttyAMA*` va so sanh ten co so cua of_node.

Kiem bang tay sau khi bat overlay (xem docs/G3_GPIO_UART.md muc 13):
    ls -l /dev/ttyAMA*
    for t in /sys/class/tty/ttyAMA*; do
        echo "$(basename $t) -> $(basename $(readlink -f $t/device/of_node))"
    done

Module nay CHI DOC chan de sysfs - khong mo cong, khong cham GPIO, nen test duoc bang cay gia.
"""

import glob
import os

# Nut device-tree cua UART4 tren BCM2711 (Pi 4). Nguon: /proc/device-tree/__symbols__/uart4
# = /soc/serial@7e201800 (doc tren may 2026-11-20). Day la DIA CHI THANH GHI, khong phai ten /dev.
UART4_NODE = "serial@7e201800"

# Nut cua PL011 so 0 (GPIO14/15) - duong CU truoc ban 5.20, giu lai de chan doan / bao loi ro rang.
UART0_NODE = "serial@7e201000"

SYSFS_TTY = "/sys/class/tty"
DEV_DIR = "/dev"


def of_node_name(tty_dir):
    """Ten co so cua nut device-tree cap cho cong tty nay. None neu khong doc duoc.

    `tty_dir` = `/sys/class/tty/ttyAMA1` (hoac goc gia trong test).
    """
    link = os.path.join(tty_dir, "device", "of_node")
    try:
        return os.path.basename(os.path.realpath(link)) if os.path.exists(link) else None
    except OSError:
        return None


def find_by_of_node(node=UART4_NODE, sysfs=SYSFS_TTY, dev_dir=DEV_DIR, pattern="ttyAMA*"):
    """Duong dan `/dev/ttyAMAN` cua UART co nut device-tree `node`. None neu khong thay.

    Co nhieu cong trung nut (khong xay ra tren phan cung thuc) -> lay ten nho nhat cho on dinh.
    KHONG kiem tra quyen mo cong (nguoi goi tu lo) va KHONG mo cong.
    """
    hits = []
    for tty_dir in sorted(glob.glob(os.path.join(sysfs, pattern))):
        if of_node_name(tty_dir) == node:
            hits.append(os.path.basename(tty_dir))
    if not hits:
        return None
    return os.path.join(dev_dir, sorted(hits)[0])


def resolve(cfg_value, node=UART4_NODE, sysfs=SYSFS_TTY, dev_dir=DEV_DIR):
    """Doi gia tri `gpio_dev` cua config.ini thanh duong dan cong that.

    - `cfg_value` = "auto" (hoac rong) -> tu do theo `node`; khong thay -> None.
    - Nguoc lai -> dung y nguyen gia tri trong config.ini (de nguoi dung ep duoc khi can).

    Tra ve (duong_dan_hoac_None, ly_do) - `ly_do` la mot cau NGAN de ghi log.
    """
    val = (cfg_value or "").strip()
    if val and val.lower() != "auto":
        return val, "gpio_dev ep bang tay trong config.ini"
    dev = find_by_of_node(node, sysfs=sysfs, dev_dir=dev_dir)
    if dev:
        return dev, "tu do: of_node %s" % node
    return None, ("khong thay cong nao co of_node %s (thieu dtoverlay=uart4 trong "
                  "/boot/firmware/config.txt, hoac chua reboot?)" % node)
