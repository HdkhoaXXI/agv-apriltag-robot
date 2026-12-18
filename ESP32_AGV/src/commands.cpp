// commands.cpp - xu ly lenh Pi -> ESP32 (PLAN_AGV_NEW.md 3.3).
// Khung: PING da xu ly (agv-link can ACK de o che do PROTO). Cac lenh khac: TODO theo tung buoc.
#include <string.h>
#include "commands.h"
#include "uart_link.h"
#include "safety.h"

static proto::Dedupe s_dedupe;
static CmdNavHandler s_nav = nullptr;

void cmdSetNavHandler(CmdNavHandler h) { s_nav = h; }

void cmdHandle(const proto::Frame& f) {
    uint16_t seq = 0;
    const proto::CmdSpec* spec = nullptr;
    proto::Nak nak = proto::checkCommand(f, seq, spec);
    if (nak != proto::Nak::NONE) {
        if (proto::frameSeq(f, seq)) linkNak(seq, f.cmd, proto::nakName(nak));
        return;
    }
    if (s_dedupe.seenOrRemember(seq, f.cmd)) {   // lenh lap: ACK lai, khong thuc hien lan 2
        linkAck(seq, f.cmd, nullptr);
        return;
    }

    if (strcmp(f.cmd, "PING") == 0) {
        linkAck(seq, "PING", nullptr);
        return;
    }

    // CLR (2026-11-14): xoa co loi safety + dem loi khung UART, de Pi khong phai reset ESP chi vi
    // uart_err/err_hex con dinh tu luc khoi dong.
    if (strcmp(f.cmd, "CLR") == 0) {
        linkClearFrameErrors();
        if (safetyClear()) linkAck(seq, "CLR", nullptr);
        else linkNak(seq, "CLR", proto::nakName(proto::Nak::STATE));
        return;
    }

    if (s_nav && s_nav(f, seq)) return;   // buoc 8: STOP, PAUSE, GO, POSE, GOTO, GET (nav.cpp)

    // TODO: MAPCLR, OBS, PATHCLR, WP, PLAN, SPD, VEL, WHL, PWM, PID, CAL, TLM, BEEP, PIOFF
    // (PIOFF -> NOHW khi HAS_PI_PWR_CUT = 0).
    linkNak(seq, f.cmd, proto::nakName(proto::Nak::STATE));
}
