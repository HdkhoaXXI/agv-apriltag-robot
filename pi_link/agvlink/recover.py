"""Bac tu phuc hoi khi do PROTO that bai (pi_link/README "Tu phuc hoi", 2026-11-14).

Nguyen nhan goc (bao cao pha 2A): lan mo cong dau tien luc khoi dong nguoi co the roi vao trang thai
loi cua driver cp210x -> mat ~94 % byte, 100 % dong rac, ca chieu ghi cung timeout; chi het khi fd bi
dong va mo lai. Truoc day daemon chi danh dau "hong" + backoff tren DUNG fd dang mo -> loi khong bao gio tu het.

Module nay THUAN Python (khong I/O, khong serial) de test duoc: chi quyet dinh "lam gi tiep".
"""

REOPEN = "reopen"      # dong/mo lai cong (fd moi, nap lai termios + baud)
BAUD = "baud"          # mo lai + nhap baud 9600 -> baud that (buoc cp210x cau hinh lai)
RESET = "reset"        # reset ESP (usb: RTS; gpio: PI_EN) roi mo lai cong
ASK_STA = "ask_sta"    # mo lai cong + HOI `$GET,<seq>,STA` roi cho tra loi (CHUA duoc reset)

# Trang thai nav cho phep reset ESP (nguoi dung chot 2026-11-14).
RESET_OK_MODES = ("IDLE", "DONE", "FAULT")

# Cua so dem so lan reset ESP (gioi han 3 lan / 10 phut, nguoi dung chot 2026-11-16)
WINDOW_S = 600.0


def plan_recovery(fail_streak, ever_up, last_sta_mode, resets_done, since_last_reset,
                  max_resets, min_gap_s, reset_enabled=True, resets_in_window=0,
                  max_in_window=0, window_s=WINDOW_S,
                  saw_frame=False, sta_asks=0, min_sta_asks=0):
    """Tra ve (hanh_dong, ly_do) cho lan do that bai thu `fail_streak` (>= 1).

    Thang bac: 1 -> REOPEN, 2 -> BAUD, 3 -> RESET (hoac ASK_STA truoc), roi quay lai bac 1.

    Bac 3 chi duoc RESET khi ESP IM LANG THAT. Hang rao, theo thu tu (nguoi dung duyet 2026-11-22,
    viec E-13 - sua lo hong `ever_up`):
      (a) `last_sta_mode` da doc duoc va KHONG thuoc RESET_OK_MODES (dang READY/RUN/PAUSE) -> KHONG
          reset, BAT KE `ever_up`. Truoc day hang rao nay chi co dang `ever_up and ...` nen mot daemon MOI
          (sau khi Pi reboot: `ever_up = False`) duoc phep reset ESP dang PAUSE giua duong -> mat path + pose.
          Da tung UP ma CHUA doc duoc $STA nao (`last_sta_mode is None`) thi van chan nhu truoc 2026-11-14.
      (b) `saw_frame` = dang nhan duoc khung hop le tu ESP (cua so tuoi do daemon tinh) -> ESP SONG,
          khong reset o bat ky mode nao (ke ca IDLE/DONE/FAULT). Nguoi goi dat `ever_up = True`.
      (c) Chua tung UP va chua hoi du `min_sta_asks` lan -> ASK_STA: mo lai cong + hoi `$GET,<seq>,STA`
          roi cho tra loi. Chi khi hoi du so lan ma van im lang moi sang cac hang rao tan suat.
    Gioi han tan suat (nguoi dung chot 2026-11-16, KHONG doi): >= `min_gap_s` giua 2 lan, toi da
    `max_in_window` lan trong `window_s` (mac dinh 3 lan / 10 phut), va tran `max_resets` cho ca lan chay daemon.
    Phien NGHI thi daemon khong goi ham nay (chi mo lai cong - xem daemon.recover_link).
    """
    if fail_streak < 1:
        return REOPEN, "do that bai -> dong/mo lai cong"
    step = (fail_streak - 1) % 3
    if step == 0:
        return REOPEN, "do that bai lan %d -> dong/mo lai cong" % fail_streak
    if step == 1:
        return BAUD, "do that bai lan %d -> mo lai cong + nhap baud (buoc cp210x cau hinh lai)" % fail_streak

    # Bac 3: muon reset ESP.
    tail = "chi mo lai cong"
    if not reset_enabled:
        return REOPEN, "do that bai lan %d, reset ESP bi tat trong cau hinh -> %s" % (fail_streak, tail)
    # (a) Da tung UP nhung $STA cuoi khong cho reset (ke ca CHUA doc duoc $STA nao) -> nhu truoc 2026-11-14.
    if ever_up and last_sta_mode not in RESET_OK_MODES:
        return REOPEN, "CAN RESET NHUNG XE DANG %s - cho nguoi dung; %s" % (last_sta_mode or "KHONG RO", tail)
    # (a2) E-13: CHUA tung UP nhung DA doc duoc $STA bao READY/RUN/PAUSE -> ESP dang song va dang giu
    #      path + pose giua duong; truoc day hang rao chi co ve `ever_up and ...` nen bi reset oan.
    if last_sta_mode is not None and last_sta_mode not in RESET_OK_MODES:
        return REOPEN, "CAN RESET NHUNG XE DANG %s - cho nguoi dung; %s" % (last_sta_mode, tail)
    # (b) ESP con gui khung hop le -> dang song, khong duoc reset.
    if saw_frame:
        return REOPEN, "CAN RESET NHUNG ESP CON TRA LOI (khung hop le moi nhan) -> dang song; %s" % tail
    # (c) Chua tung UP: phai hoi GET,STA du so lan roi moi duoc ket luan "im lang that".
    if not ever_up and sta_asks < min_sta_asks:
        return ASK_STA, "do that bai lan %d, chua tung UP -> hoi GET,STA lan %d/%d truoc khi reset" % (
            fail_streak, sta_asks + 1, min_sta_asks)
    if resets_done >= max_resets:
        return REOPEN, "da reset ESP %d lan (tran %d/lan chay) -> %s" % (resets_done, max_resets, tail)
    if max_in_window and resets_in_window >= max_in_window:
        return REOPEN, "da reset ESP %d lan trong %.0f phut (tran %d) -> %s" % (
            resets_in_window, window_s / 60.0, max_in_window, tail)
    if since_last_reset < min_gap_s:
        return REOPEN, "moi reset ESP %.0f s truoc (toi thieu %.0f s) -> %s" % (
            since_last_reset, min_gap_s, tail)
    if not ever_up:
        why = ("im lang sau %d lan hoi GET;STA" % sta_asks) if min_sta_asks else "chua tung UP"
    else:
        why = "xe %s" % (last_sta_mode or "KHONG RO")
    return RESET, "do that bai lan %d, %s -> reset ESP" % (fail_streak, why)
