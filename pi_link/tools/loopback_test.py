#!/usr/bin/env python3
"""Kiem tra Pi gui/nhan tren cong UART4 bang loopback (noi tat TX-RX, H60 chan 5-6).

BAN 5.20: cong la UART4 (Pi-GPIO8 TX / GPIO9 RX, ALT4), do tu dong theo of_node serial@7e201800;
truoc la ttyAMA0 tren GPIO14/15. Khong dua cong o dong lenh thi script tu do.

Yeu cau: da reboot voi `dtoverlay=uart4` (va DA TAT `dtparam=spi=on` - SPI0 chiem GPIO8/9);
agv-link DUNG (sudo systemctl stop agv-link).
Script tu dat GPIO8/9 = ALT4 qua module gpiomux (co log, doc lai xac nhan).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import serial  # noqa: E402
from agvlink import protocol  # noqa: E402
from agvlink import uartdev  # noqa: E402
from agvlink.config import Config  # noqa: E402
from agvlink.gpiomux import GpioMux  # noqa: E402

cfg = Config()
dev = sys.argv[1] if len(sys.argv) > 1 else cfg.gpio_dev
if not dev:
    sys.exit("khong tim duoc cong UART4: %s\n"
             "Sua /boot/firmware/config.txt (them dtoverlay=uart4, BO dtparam=spi=on) roi reboot."
             % uartdev.resolve("auto", cfg.gpio_uart_node)[1])
m = GpioMux(pins=cfg.pins)
m.uart_gpio_mode()
print("GPIO%d (TX):" % cfg.pins.tx, m.describe(cfg.pins.tx),
      "| GPIO%d (RX):" % cfg.pins.rx, m.describe(cfg.pins.rx))
s = serial.Serial(dev, 115200, timeout=0.2)
s.reset_input_buffer()
ok = 0
N = 50
t0 = time.time()
for i in range(N):
    msg = protocol.build("PING", 60000 + i)
    s.write(msg)
    got = s.read(len(msg))
    if got == msg:
        ok += 1
    elif i < 3:
        print("  lan %d: gui %r nhan %r" % (i, msg, got))
dt = time.time() - t0
s.close()
print("Loopback %s: %d/%d khung dung (%.0f ms/khung)" % (dev, ok, N, dt / N * 1000))
sys.exit(0 if ok == N else 1)
