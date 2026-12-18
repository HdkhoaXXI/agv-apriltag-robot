# Firmware 1.6.0 — phòng nạp kèm (09/12/2026)

Tag `fw-v1.6.0` (`a76ad4a`). **Đã build, CHƯA nạp.** Không nhầm với `v1.6.0.md` (phần mềm Pi 03/12).

- Biên vùng chạy và hình không chạy lấy từ `include/config_room.h` (không có file → hằng số như 1.5.2).
- Thêm khung `$EVT,…,ROOM`. Điều khiển, PID, bám đường không đổi.
- Kho: `fm1.6.0-macdinh` (build trước commit, còn thay đổi chưa commit lúc build).

Chi tiết: [CHANGELOG](../CHANGELOG.md).
