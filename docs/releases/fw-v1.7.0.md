# Firmware 1.7.0 — phòng lớn, còi ToF 3 mức (14–17/12/2026)

Tag `fw-v1.7.0` (`ea0e373`). **Đã nạp 17/12 17:27**; `tof buzz` đã thử lúc xe đứng; **chưa chạy lộ trình**.
Không nhầm với `v1.7.0.md` (phần mềm Pi 03/12).

| HM | Nội dung |
|---|---|
| A | Phòng tới 12 × 12 m (`MAX_GRID` 48, `MAP_OBST_MAX` 48), hạn pha theo chặng, `planbench` |
| B | Còi ToF 3 mức (≤ 300 / 200 / 100 mm), còn kêu 30 s khi `PAUSE` vì ToF |
| C | Lệnh `tof buzz [giây|off]` |

- Kho: `fm1.7.0-phong_thu_mac_dinh_sao_5b81` (khoá). Build lại từ tag + `config_room.h` phòng `5b819dc3` cho
  `firmware.bin` sha256 `5c0dd8f3de9adc8871fed75cd3ea4e132712f46b2aea999a9d60669f37614e97`, trùng bản đã nạp
  (cần đúng đường dẫn repo gốc).
- `fm1.7.0-141226-cu`, `fm1.7.0-141226-cu-f887`: bản build 14/12, **chưa có B và C, không dùng để nạp**.
