// include/cfg-teminal.h
#ifndef CFG_TEMINAL_H
#define CFG_TEMINAL_H

#include <Arduino.h>
#include "cfg-readECD.h"
#include "cfg-motor.h"

int globalDPI = 300; // Gia tri mac dinh ban dau ban yeu cau

inline void initTerminal() {
    Serial.begin(115200);
}

inline void logSys(const char* tag, const char* msg) {
    Serial.printf("[%s] %s\r\n", tag, msg);
}

// Thuc thi kiem tra quay thu 1 vong theo thong so xung
inline void runTestRevolution(int pulsesToRun) {
    pulseCountL = 0;
    pulseCountR = 0;
    logSys("CALIB", "Dang quay thu nghiem 1 vong moto...");
    
    // Quay tien voi luong xung chan duoi 35% de xac dinh dung luc keo
    while (abs(pulseCountL) < pulsesToRun) {
        driveHardware(1, 35, 35);
        delay(10);
    }
    driveHardware(0, 0, 0); // Thuc hien khoa phanh
    logSys("CALIB", "Da hoan thanh chu ky quay thu.");
}

inline void calibrateDPI() {
    while (true) {
        // Chay thu nghiem luot dau tien
        runTestRevolution(globalDPI);
        
        Serial.println("Xac nhan dong truc banh xe da quay dung 1 vong chua? (y/n):");
        while (!Serial.available()) { delay(10); }
        
        char response = Serial.read();
        // Xoa ky tu rac khoi dem nhan cua Serial
        while(Serial.available() > 0) { Serial.read(); }

        if (response == 'y' || response == 'Y') {
            Serial.printf("[SUCCESS] DPI duoc luu tru tai muc: %d\r\n", globalDPI);
            break;
        } else {
            Serial.println("Nhap lai gia tri DPI mong muon tu ban phim:");
            while (!Serial.available()) { delay(10); }
            
            globalDPI = Serial.parseInt();
            while(Serial.available() > 0) { Serial.read(); }
            
            // Log dem nguoc thoi gian thuc 3 giay phan phoi lai
            for (int i = 3; i > 0; i--) {
                Serial.printf("He thong se chay thu lai sau: %d giay...\r\n", i);
                delay(1000);
            }
        }
    }
}

#endif