// soc/pcnt_struct.h - STUB cho env native: chi 2 thanh ghi encoder.cpp doc.
#pragma once
#include <cstdint>
struct PcntDevStub {
    struct { uint32_t val; } status_unit[8];
    struct { uint32_t val; } int_raw;
};
inline PcntDevStub PCNT;
