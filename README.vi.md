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
xe dừng bằng cách đọc thẻ AprilTag dán trên tường. Xe dừng khi chạm cản, có vật phía trước, pin nguy kịch, mất liên lạc
hoặc ra ngoài bản đồ.

> Đây là bản công khai đã làm gọn. Ghi chú nội bộ, dữ liệu đo thô và báo cáo đồ án được giữ riêng.

## Bản đồ hệ thống tương tác

<p align="center">
  <a href="https://hdkhoaxxi.github.io/agv-apriltag-robot/"><img src="media/agv_wiki.gif" width="85%" alt="Bản đồ 3D xoay của hệ thống AGV"></a>
</p>

**[Mở bản đồ 3D](https://hdkhoaxxi.github.io/agv-apriltag-robot/)**. Chạy trên mọi trình duyệt, cả điện thoại lẫn máy tính. Mỗi mặt trong tám mặt là một phần của hệ
thống. Kéo để xoay, bấm một nút để xem nó làm gì và mở tệp mã nguồn, hoặc chạy từng bước một luồng hoạt động.
Trang còn có 12 bài học, 12 phòng thí nghiệm bấm thử được (tìm đường, PID, cổng POSE, dừng vì ToF…), thẻ ôn và trò bắt bệnh.

## Phần việc đã làm

| Mảng | Chi tiết |
|---|---|
| **Firmware nhúng** (ESP32, C++, PlatformIO) | PID tốc độ bánh chu kỳ 20 ms, giải mã encoder 4x bằng PCNT, odometry encoder + MPU6050, profile tốc độ hình thang, lập đường wavefront trên lưới, nhận pose sửa từ Pi |
| **Lớp an toàn** | Watchdog lệnh 500 ms, khoảng dừng VL53L0X theo tốc độ, bốn công tắc cản ở góc, cắt khi pin 3S thấp (INA219), cắt khi xe ngóc, dừng khi ra biên bản đồ |
| **Thị giác máy tính** (Raspberry Pi 4, Python, OpenCV) | Nhận thẻ AprilTag `tag36h11`, ước lượng pose bằng `solvePnP`, công cụ hiệu chuẩn vị trí camera, bảng toạ độ thẻ trong phòng, khảo sát và chấm tin cậy thẻ, lọc pose theo tường |
| **Liên kết Pi ↔ ESP32** | Giao thức khung UART có checksum, dịch vụ liên kết tự phục hồi, nạp firmware ESP32 từ Pi qua GPIO (IO0/EN) |
| **Ứng dụng web** (Flask, JavaScript) | Vẽ bản đồ + điều khiển lộ trình, khoá một người lái, xem camera trực tiếp có vẽ thẻ, bảng chỉnh camera V4L2 |
| **Linux / triển khai** | Dịch vụ systemd, tự chạy khi bật Pi, đo và giảm CPU trên Pi (định vị 75 % → 32 % CPU) |
| **Kiểm thử và phát hành** | 328 unit test Unity cho logic firmware (`pio test -e native`), khoảng 2 300 unit test Python, ghi chú phát hành theo phiên bản |
| **Cơ khí** | Khung xe in 3D, thiết kế trên Autodesk Inventor (PLA / PETG) |

## Phiên bản hiện tại

Mã ở nhánh `main`: firmware **1.8.2** · phần mềm Pi **2.8.0**, là **bản thử nghiệm** (12/2026).
Bản ổn định dùng trong đồ án là firmware **1.8.1** · Pi **2.7.0**: [xem mã tại commit de39ba3](https://github.com/HdkhoaXXI/agv-apriltag-robot/tree/de39ba3).

Thay đổi chính so với bản công khai đầu tiên:

| Bản | Nội dung |
|---|---|
| Pi 2.8.0 (thử nghiệm) | Tự né vật cản khi ToF dừng xe (mặc định tắt), ô đặt tốc độ, nhãn CAUTION khi sát vật, thông báo PAUSE / STOP theo đúng trạng thái xe |
| AGV Live (thử nghiệm) | Tự dò bộ thông số camera V4L2 cho AprilTag rồi đề xuất, người dùng bấm mới áp dụng. Nút đặt POSE hai bước, chưa thử trên xe |
| Firmware 1.8.2 | Sự kiện PAUSE vì ToF kèm khoảng cách đo được |
| Pi 2.7.0 | Một thời điểm chỉ một trình duyệt giữ quyền điều khiển, máy khác xem và xin quyền; PAUSE / STOP thì máy nào mở trang cũng bấm được. Mới kiểm bằng phần mềm, chưa chạy trên xe |
| Pi 2.6.x | Lớp bản đồ "Vùng định vị được"; thẻ nhìn thấy nhưng quá xa để sửa pose được ghi rõ |
| Pi 2.5.x | Điểm tin cậy từng thẻ, loại thẻ nghi đã bị dời; khảo sát vị trí thẻ bằng bình phương tối thiểu có trọng số (Huber), cộng dồn qua nhiều lần quét |
| Pi 2.3–2.4 | Chế độ khảo sát thẻ: lập lộ trình dò trên bản đồ, chấm theo độ phủ tường. Dùng firmware thử nghiệm riêng |
| Firmware 1.8.1 | Bốn công tắc cản ở 4 góc trên hai chân đọc; suy trước / sau từ hướng chuyển động ngay trước lúc chạm, chỉ cho chạy ra hướng thoát |

> **⚠ Bản thử nghiệm.** Trong các lượt chạy ngày 24/12 xe vẫn chạm vật trên đường né. Ô vật cản tự động chỉ chặn đúng ô của nó
> khi lập đường, kể cả khi đã tắt Tự né, nên xe có thể quẹt hông vào vật. Khi thử phải có người đứng cạnh để ngắt công tắc pin.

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

| Bài đo | Kết quả |
|---|---|
| Đáp ứng bậc tốc độ bánh 0 → 70 vòng/phút | vọt lố 0,6 %, thời gian lên 0,34 s |
| Odometry, chạy hình vuông 600 mm trên sàn | sai số khép vòng 26 mm |
| Đi tới đích trên lưới | sai số cuối 8 mm |
| Sai số ngang định vị AprilTag | khoảng 10–41 mm tuỳ thẻ |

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
