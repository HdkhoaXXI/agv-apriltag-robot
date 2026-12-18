# analysis/ – công cụ phân tích phía Pi

Chạy trên Raspberry Pi, **chỉ đọc file**. Mọi lệnh có `--help`
theo `docs/HELP_TEMPLATE.md`.

| Tool | Việc | Đầu vào | Đầu ra |
|---|---|---|---|
| `plot_speed.py` | bước 5 – PID tốc độ | CSV `SWEEP` / `STEP` | `<tên>.png` + `<tên>.md` |
| `plot_move.py` | bước 6 – `fwd` / `turn` trên sàn | CSV `MOVE` | `<tên>.png` + `<tên>.md` |
| `plot_odom.py` | bước 7 – odometry hình vuông; bước 8 – bám đường | CSV `ODOM` / `NAV` | `<tên>.png` + `<tên>.md` |
| `plot_pwr.py` | PHA A – đo tải pin 3S (env `new_t09_power`) | CSV `PWR` | `<tên>.png` + `<tên>.md` |
| `seg_check.py` | kiểm từng đoạn của một lượt chạy | CSV | bảng in ra màn hình |

`plot_odom.py` tự nhận loại theo `# loai=` trong CSV:

- **ODOM** (lệnh `sq` của `t07_odom`): quỹ đạo x–y kèm hình vuông lý thuyết, góc encoder / gyro / hợp nhất theo
  thời gian (nền cam = đoạn quay tại chỗ), bảng sai số đóng vòng (pose cuối − pose đầu).
- **NAV** (lệnh `goto` của `t08_path`): quỹ đạo trên lưới ô 250 mm + biên bản đồ (tường thật nét liền, giới hạn y
  nét đứt, lề `MAP_MARGIN_MM` màu đỏ, nền xanh = ô được lập đường), đánh dấu node đang bám và đích; bên dưới là
  khoảng cách tới node / tới đích và góc xe, tô nền theo pha. `--zoom` để phóng to quanh quỹ đạo.

Hằng số bản đồ đọc từ `ESP32_AGV/include/config.h` (`MAP_X_*`, `MAP_Y_LIMIT_*`, `GRID_CELL_MM`, `MAP_MARGIN_MM`,
`MAP_TURN_CLEAR_MM`), đổi bằng `--config` / `--bien` / `--o-mm` / `--le-mm`.

```
python3 analysis/plot_odom.py data/2026-11-21/odom_173550.csv data/2026-11-21/nav_193802.csv
python3 analysis/plot_odom.py --tong /tmp/tong.md data/2026-11-21/nav_*.csv
```

Vị trí trong hình là pose **theo odometry của ESP32**; sai số thật vẫn phải đo bằng thước từ gốc bản đồ.

`plot_pwr.py` vẽ áp pin 3S + dòng theo thời gian (vùng xám = 1 s đầu mỗi pha tăng tốc), kèm 2 mức đề xuất
10 500 / 9 900 mV; `--gop` chồng nhiều lượt lên một hình. **Dòng / công suất của INA219 CHƯA hiệu chuẩn**
(`INA_SHUNT_OHM`, `INA_MAX_A`) – chỉ dùng để so sánh tương đối giữa các lượt; áp bus thì có đối chiếu đồng hồ.

```
python3 analysis/plot_pwr.py data/2026-11-24/pwr_*.csv          # mỗi lượt 1 hình
python3 analysis/plot_pwr.py --gop data/2026-11-24/pwr_*.csv    # chồng 4 lượt
```

## Lệnh tắt

| Lệnh tắt | Công cụ | Tác động |
|---|---|---|
| `Agvplot odom\|speed\|move\|pwr` | `plot_odom.py` / `plot_speed.py` / `plot_move.py` / `plot_pwr.py` | ghi `<tên>.png` + `<tên>.md` |
| `Agvseg` | `seg_check.py` | chỉ đọc, in bảng |

`Agvplot <loại> --help` = `--help` của chính công cụ đó; `Agvplot --help` liệt kê 4 loại. Định nghĩa:
`tools/bashrc.d/63-agvtools.sh`.

## Ghi CSV

CSV do **`Agvterm`** ghi (bản 1.9.0; `analysis/agv_rec.py` đã bỏ, phần ghi file nằm ở `pi_link/agvlink/termrec.py`):
`data/<ngày>/term/term_<HHMMSS>.csv` (+ `_2`, `_3` nếu một phiên có nhiều khối). Loại dữ liệu đọc ở dòng
`# loai=` đầu file, không theo tên file. File cũ `data/<ngày>/<loại>_<giờ>.csv` vẫn đọc được.

```
Agvterm --note "8.2 goto 615 125"
Agvplot odom data/<ngay>/term/term_<HHMMSS>.csv
```
