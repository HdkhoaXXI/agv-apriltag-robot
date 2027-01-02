# AGV định vị bằng AprilTag · Raspberry Pi 4 + ESP32

[English](README.md) · **Tiếng Việt**

Đồ án tốt nghiệp ngành Kỹ thuật Điều khiển và Tự động hoá, Trường ĐH Sư phạm Kỹ thuật – ĐH Đà Nẵng (2026).
**Sinh viên:** Hoàng Đăng Khoa, Nguyễn Tự Lực · **GVHD:** TS. Cao Nguyễn Khoa Nam

<!-- Thêm media/robot.jpg và media/agv_live.gif rồi bỏ dòng chú thích bao quanh:
<p align="center">
  <img src="media/robot.jpg" width="45%" alt="Xe AGV">
  <img src="media/agv_live.gif" width="45%" alt="Điều khiển xe trên web">
</p>
-->

Xe AGV hai bánh vi sai chạy trong một phòng đã đo toạ độ, trên lưới ô 0,25 m. Người dùng chọn đích hoặc lộ trình trên
trang web; xe lập đường, quay tại chỗ rồi đi tới đích. Vị trí ước lượng bằng encoder và gyro, được camera sửa lại khi
xe dừng bằng cách đọc thẻ AprilTag dán trên tường. Xe dừng khi chạm cản, có vật phía trước, pin cạn, mất liên lạc
hoặc ra ngoài bản đồ.

> Đây là bản công khai đã làm gọn. Ghi chú nội bộ, dữ liệu đo thô và báo cáo đồ án được giữ riêng.

## Bản đồ hệ thống tương tác

<p align="center">
  <a href="https://hdkhoaxxi.github.io/agv-apriltag-robot/"><img src="media/ban_do_tau_dien.gif" width="95%" alt="Bản đồ tàu điện của hệ thống AGV, tàu mang hình thứ đang được chở trên bảy tuyến"></a>
</p>

**[Mở bản đồ tàu điện](https://hdkhoaxxi.github.io/agv-apriltag-robot/)**. Chạy trên mọi trình duyệt, cả điện thoại lẫn máy tính. Mỗi tuyến là một việc xe làm, mỗi ga là một
bộ phận, hình đang chạy là thứ được chở trên tuyến: ảnh, thẻ, vị trí, lệnh, điện. Bấm một tuyến để đi từng ga. Bấm một ga để xem nó
làm gì, hỏng thì kéo theo chỗ nào, và mở tệp mã nguồn.

## Phần việc đã làm

| Mảng | Chi tiết |
|---|---|
| **Firmware nhúng** (ESP32, C++, PlatformIO) | PID tốc độ bánh chu kỳ 20 ms, giải mã encoder 4x bằng PCNT, odometry encoder + MPU6050, profile tốc độ hình thang, lập đường wavefront trên lưới, nhận pose sửa từ Pi |
| **Lớp an toàn** | Watchdog lệnh 500 ms, khoảng dừng VL53L0X theo tốc độ, bốn công tắc cản ở góc, cắt khi pin 3S thấp (INA219), cắt khi xe ngóc, dừng khi ra biên bản đồ |
| **Thị giác máy tính** (Raspberry Pi 4, Python, OpenCV) | Nhận thẻ AprilTag `tag36h11`, ước lượng pose bằng `solvePnP`, hiệu chuẩn vị trí camera ba cách có kiểm chéo, bảng toạ độ thẻ trong phòng, khảo sát và chấm tin cậy thẻ, lọc pose theo tường |
| **Liên kết Pi ↔ ESP32** | Giao thức khung UART có checksum, dịch vụ liên kết tự phục hồi, nạp firmware ESP32 từ Pi qua GPIO (IO0/EN) |
| **Ứng dụng web** (Flask, JavaScript) | Vẽ bản đồ + điều khiển lộ trình, khoá một người lái, xem camera trực tiếp có vẽ thẻ, bảng chỉnh camera V4L2 |
| **Linux / triển khai** | Dịch vụ systemd, tự chạy khi bật Pi, đo và giảm CPU trên Pi (định vị 75 % → 32 % CPU) |
| **Kiểm thử và phát hành** | 383 unit test Unity cho logic firmware (`pio test -e native`), khoảng 2 700 unit test Python, ghi chú phát hành theo phiên bản |
| **Cơ khí** | Khung xe in 3D, thiết kế trên Autodesk Inventor (PLA / PETG) |

## Phiên bản hiện tại

Mã ở nhánh `main`: firmware **1.8.6-giu** · phần mềm Pi **2.8.0** · AGV Live **2.3.0** (12/2026). Từ 02/01/2027 xe chạy phần mềm Pi **3.0.0**, firmware và AGV Live giữ nguyên; đó là bản hiện hành ghi trong báo cáo đồ án. Mã 3.0.0 chưa có trong kho công khai này.
10 lượt so sánh bật/tắt AprilTag trong báo cáo đo bằng **1.8.3-bien**: [xem mã tại commit 63e2d63](https://github.com/HdkhoaXXI/agv-apriltag-robot/tree/63e2d63). Phần ghi "thử nghiệm" là chưa đạt hoặc chưa thử đủ trên xe.
Bản trước, firmware **1.8.1** · Pi **2.7.0**: [xem mã tại commit de39ba3](https://github.com/HdkhoaXXI/agv-apriltag-robot/tree/de39ba3).

Thay đổi chính so với bản công khai đầu tiên:

| Bản | Nội dung |
|---|---|
| Firmware 1.8.6-giu (thử nghiệm) | Lái tay: nhấn giữ một trong bốn nút (tới, lùi, xoay trái, xoay phải), thả là dừng. Quá 300 ms không có tín hiệu thì ESP32 tự dừng, mỗi lần giữ tối đa 15 s. Đã thử trên xe khi đang giữ nút: ToF làm xe dừng (30/12/2026); từng cản trước, STOP và mất kết nối trang web đều làm xe dừng (31/12/2026). Phía sau không có cảm biến khoảng cách, chỉ có cản; vật cản vẽ trên bản đồ không chặn lái tay. Trang điều khiển cũng được xếp lại: chú thích ngắn cho từng ô, nút khoá, SCAN và POSE luôn nằm trên đầu |
| Firmware 1.8.5-quay (thử nghiệm) | Nút "Xoay tại chỗ" trên bản đồ: góc tới 100 vòng, tốc độ quay riêng 30 đến 200 °/s (mặc định 86). Dùng được khi cách biên từ 200 mm; lộ trình vẫn cần 350 mm và giữ ±180°. Ngày 29/12/2026, đang quay nhiều vòng thì bấm STOP và chạm cản bằng tay đều làm xe dừng. ToF không dừng xe khi đang quay. Quay nhiều vòng thì vị trí lệch dần: sau 20 s ở khoảng 136 °/s, lần sửa đầu tiên bằng AprilTag chỉnh khoảng 19 cm và 14°, nên phải để xe định vị lại rồi mới chạy. Chưa thử: tốc độ quay gần 200 °/s, quay khi cách biên 200 đến 350 mm, quay trọn 100 vòng |
| Trang bản đồ, 29/12/2026 | Ô gia tốc và giảm tốc (100 đến 600 mm/s²). Tốc độ đặt được tới 300 mm/s sau khi hỏi lại; trần mặc định vẫn 200, mức 300 chưa đo trên xe. Hình xe chạy mượt, đi sau vị trí thật khoảng 0,1 s khi mạng tốt (đo bằng xe mô phỏng); chữ số và các luật an toàn vẫn dùng vị trí mới nhất |
| Firmware 1.8.3-bien (thử nghiệm) | Lệnh `$EXIT`: xe đang sát biên thì tiến thẳng ra, tối đa 300 mm ở 60 mm/s, tự kiểm luật mỗi 20 ms. Trên bản đồ là nút "Ra khỏi biên" |
| AGV Live, 26–27/12/2026 (trang vẫn ghi v2.3.0) | Mục "Đo và hiệu chuẩn": hiệu chuẩn vị trí camera ba cách, đo xe bằng thước tới mọi tường, so với camera trước khi lưu. Cảnh báo pin yếu, pin cạn trên cả hai trang |
| Cấu hình 28/12/2026 (từ 01/01/2027 xe dùng 12 thẻ) | Bảng 11 thẻ đo lại bằng thước, góc camera ước lượng lại từ 8 vị trí |
| Pi 2.8.0 | Tự né vật cản khi ToF dừng xe (thử nghiệm, mặc định tắt), ô đặt tốc độ, nhãn CAUTION khi sát vật, thông báo PAUSE / STOP theo đúng trạng thái xe. Từ 29/12: nút "Xoay" ở danh sách mốc cho xe quay tại chỗ theo góc trong ô, có hỏi lại trước khi quay |
| AGV Live (thử nghiệm) | Tự dò bộ thông số camera V4L2 cho AprilTag rồi đề xuất, người dùng bấm mới áp dụng. Nút đặt POSE hai bước |
| Firmware 1.8.2 | Sự kiện PAUSE vì ToF kèm khoảng cách đo được |
| Pi 2.7.0 | Một thời điểm chỉ một trình duyệt giữ quyền điều khiển, máy khác xem và xin quyền; PAUSE / STOP thì máy nào trong mạng riêng cũng bấm được. Đã thử trên laptop và điện thoại ngày 23/12/2026 |
| Pi 2.6.x | Lớp bản đồ "Vùng định vị được"; thẻ nhìn thấy nhưng quá xa để sửa pose được ghi rõ |
| Pi 2.5.x | Điểm tin cậy từng thẻ, loại thẻ nghi đã bị dời; khảo sát vị trí thẻ bằng bình phương tối thiểu có trọng số (Huber), cộng dồn qua nhiều lần quét |
| Pi 2.3–2.4 | Chế độ khảo sát thẻ: lập lộ trình dò trên bản đồ, chấm theo độ phủ tường. Dùng firmware thử nghiệm riêng |
| Firmware 1.8.1 | Bốn công tắc cản ở 4 góc trên hai chân đọc; suy trước / sau từ hướng chuyển động ngay trước lúc chạm, chỉ cho chạy ra hướng thoát |

> **⚠ Tự né mới đạt ở một kiểu đặt thùng.** Ngày 24/12/2026, 6 lượt với thùng thật: chạm cản 4 lần, không lượt nào tới mốc. Ngày 02/01/2027 (Pi 2.9.3): 3/3 lượt tới đủ hai mốc, không chạm. Vẫn mặc định tắt.
> Ô vật cản tự động chỉ chặn đúng ô của nó khi lập đường, kể cả khi đã tắt Tự né, nên xe có thể quẹt hông vào vật. Khi thử phải có người
> đứng cạnh để ngắt công tắc pin. Nút STOP trên web không phải dừng khẩn cấp.

## Kiến trúc

<p align="center"><img src="media/so_do_khoi.png" width="55%" alt="Sơ đồ khối"></p>

| Thư mục | Chạy trên | Vai trò |
|---|---|---|
| [`ESP32_AGV/`](ESP32_AGV) | ESP32 | điều khiển motor, odometry, an toàn, lập đường lưới, unit test |
| [`pi_link/`](pi_link) | Pi | dịch vụ cầu UART `agv-link`, công cụ gõ lệnh, nạp qua GPIO |
| [`pi_nav/`](pi_nav) | Pi | định vị AprilTag (`agv-loc`), trang chẩn đoán thẻ (cổng 8083) |
| [`pi_map/`](pi_map) | Pi | web bản đồ và điều khiển (cổng 8082) |
| [`pi_cam/`](pi_cam) | Pi | dịch vụ luồng camera dùng chung |
| [`analysis/`](analysis) | PC | script vẽ đồ thị từ log chạy |
| [`ESP32_AGV_old/`](ESP32_AGV_old) | – | mã xe cũ, dùng làm mốc so sánh trong test |

Chi tiết: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), ghi chú phát hành ở [docs/releases/](docs/releases).

## Kết quả đo trên xe thật

Khung xe hiện tại, đo bằng thước, tháng 12/2026:

| Bài đo | Kết quả |
|---|---|
| Lộ trình 12 m (6 vòng), **tắt** hiệu chỉnh AprilTag, 5 lượt, tại một đích | sai số vị trí 11,5 ± 4,5 mm, hướng 2,0° |
| Cùng lộ trình, **bật** hiệu chỉnh AprilTag, 5 lượt | sai số vị trí 18,9 ± 4,1 mm, hướng 0,9° |
| Định vị tĩnh bằng AprilTag, 7 điểm | RMS 24,0 mm và 1,87° |
| Cố ý khai sai tư thế đầu 100 mm, vòng 2 m, 3 lượt mỗi chế độ (01/01/2027) | tắt AprilTag: lệch đích 97–107 mm; bật: 4–7 mm |
| Qua tâm ô, năm mốc, mỗi mốc đo thước một lần (01–02/01/2027) | 15–31 mm |
| PID tốc độ bánh, 22 lượt kê bánh (02/01/2027) | xác lập nhanh nhất 1,56 s, **chưa đạt** chỉ tiêu 0,5 s |
| Vị trí camera so với thước, ngưỡng 25 mm (01–02/01/2027) | lệch tới 54 mm, **chưa đạt** |

Cả 10 lượt chạy 12 m đều dưới 30 mm. Bật AprilTag thì hướng có tốt hơn, nhưng 5 lượt mỗi chế độ chưa đủ để khẳng định. Vị trí thì chưa tốt hơn:
cả 5 lượt bật đều dừng thiếu khoảng 18 mm theo y.

Các phép đo trước đó, xe và khung cũ, tháng 11/2026:

| Bài đo | Kết quả | Số lấy từ |
|---|---|---|
| Đáp ứng bậc tốc độ bánh phải 0 → 70 vòng/phút, kê bánh, không tải (12/11) | vọt lố 0,6 %, thời gian lên 0,34 s | encoder |
| Chạy hình vuông 600 mm trên sàn (21/11) | sai số khép vòng 26 mm | odometry của xe |
| Đi tới đích trên lưới (23/11) | sai số cuối 8 mm | odometry của xe |
| Sai số ngang định vị AprilTag, bảng thẻ cũ (28/11) | khoảng 10–41 mm tuỳ thẻ | thước |

Số "odometry của xe" là xe tự tính, không phải sai số thật trên sàn.

<p align="center">
  <img src="media/pid_step.png" width="32%" alt="Đáp ứng bậc PID">
  <img src="media/odometry_square.png" width="32%" alt="Bài odometry hình vuông">
  <img src="media/nav_goto.png" width="32%" alt="Bài đi tới đích">
</p>

## Nên xem file nào

| File | Nội dung |
|---|---|
| [`ESP32_AGV/src/speed_ctrl.cpp`](ESP32_AGV/src/speed_ctrl.cpp) | vòng điều khiển tốc độ bánh |
| [`ESP32_AGV/src/follower.cpp`](ESP32_AGV/src/follower.cpp) | bám đường, quay tại chỗ |
| [`ESP32_AGV/src/safety.cpp`](ESP32_AGV/src/safety.cpp) | các điều kiện dừng an toàn |
| [`ESP32_AGV/src/protocol.cpp`](ESP32_AGV/src/protocol.cpp) | giao thức UART |
| [`pi_nav/localize.py`](pi_nav/localize.py), [`pi_nav/geometry.py`](pi_nav/geometry.py) | từ thẻ ra pose xe |
| [`pi_map/lap_duong.py`](pi_map/lap_duong.py) | lập lộ trình trên web |

## Chạy test

```bash
cd ESP32_AGV && pio test -e native          # logic firmware, không cần xe
cd pi_link && python3 -m unittest discover -s tests
```
(Test của `pi_nav` và `pi_map` cần thêm `opencv-python`, `numpy`, `flask`.)

## Bài học rút ra

- Chỉnh vòng điều khiển thật dựa trên số đo: deadband PWM, hệ số gyro, khoảng cách hai bánh.
- Đưa thị giác máy, hai ứng dụng web và các dịch vụ nền chạy vừa CPU của Raspberry Pi 4.
- Giữ dự án phần cứng an toàn và lặp lại được nhờ unit test, ghi chú phát hành và phương án quay lui.

---
Liên hệ: [GitHub @HdkhoaXXI](https://github.com/HdkhoaXXI)
<!-- Thêm sau: · [LinkedIn](https://www.linkedin.com/in/...) · Video demo: [YouTube](https://youtu.be/...) -->
