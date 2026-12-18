#include <Arduino.h>
#include "cfg-pinIO.h"

int monitorPin = -1; // Biến lưu chân đang được theo dõi liên tục

// --- HÀM KIỂM TRA AN TOÀN BẢO VỆ PHẦN CỨNG ---
bool isOutputPin(int pin) {
    return (pin == MOTOR_A_IN1 || pin == MOTOR_A_IN2 || pin == MOTOR_B_IN1 || pin == MOTOR_B_IN2);
}

bool isInputPin(int pin) {
    return (pin == ENC_A_A || pin == ENC_A_B || pin == ENC_B_A || pin == ENC_B_B);
}

// Chống chập mạch cầu H (Shoot-through protection) cho L9110s
void lockComplementaryPin(int pin) {
    if(pin == MOTOR_A_IN1) digitalWrite(MOTOR_A_IN2, LOW);
    if(pin == MOTOR_A_IN2) digitalWrite(MOTOR_A_IN1, LOW);
    if(pin == MOTOR_B_IN1) digitalWrite(MOTOR_B_IN2, LOW);
    if(pin == MOTOR_B_IN2) digitalWrite(MOTOR_B_IN1, LOW);
}

void setup() {
    Serial.begin(115200);
    initPinIO();
    
    Serial.println("\r\n=========================================");
    Serial.println("  AGV IO TESTER - TERMINAL TUONG TAC     ");
    Serial.println("=========================================");
    Serial.println(" DANH SACH LENH:");
    Serial.println(" 1. SET <chan> <0/1>   : Xuat HIGH/LOW");
    Serial.println(" 2. PWM <chan> <0-255> : Xuat bam xung PWM (1kHz)");
    Serial.println(" 3. READ <chan>        : Doc trang thai Input 1 lan");
    Serial.println(" 4. MON <chan>         : Monitor Input lien tuc (200ms/lan)");
    Serial.println(" 5. STOP               : Dung moi hoat dong & Reset IO");
    Serial.println("-----------------------------------------");
    Serial.println(" [!] Chan Output an toan: 32, 33, 25, 26");
    Serial.println(" [!] Chan Input an toan: 36, 39, 34, 35");
    Serial.println(" Vi du: Nhap 'PWM 32 150' de quay banh trai");
    Serial.print("AGV-CLI> ");
}

void loop() {
    // 1. Chế độ Monitor (Đọc liên tục nếu được kích hoạt)
    if (monitorPin != -1) {
        int state = digitalRead(monitorPin);
        Serial.printf("[MONITOR] Chan %d -> Tin hieu: %s\r\n", monitorPin, state ? "HIGH (1)" : "LOW (0)");
        delay(200); // Tránh trôi log quá nhanh trên Minicom
    }

    // 2. Xử lý lệnh từ Minicom
    if (Serial.available()) {
        String input = Serial.readStringUntil('\n');
        input.trim(); // Xóa ký tự \r thừa
        if (input.length() == 0) return;

        // Tạm dừng Monitor nếu có lệnh mới
        monitorPin = -1; 
        Serial.println(); // Xuống dòng cho đẹp log
        
        // --- ĐOẠN BÓC TÁCH CHUỖI ĐÃ VÁ LỖI ---
        int space1 = input.indexOf(' ');
        int space2 = input.indexOf(' ', space1 + 1);
        
        String cmd = "";
        int pin = -1;
        int val = -1;

        if (space1 == -1) {
            cmd = input; // Bắt lệnh 1 chữ (như STOP)
        } else {
            cmd = input.substring(0, space1);
            if (space2 != -1) {
                pin = input.substring(space1 + 1, space2).toInt();
                val = input.substring(space2 + 1).toInt();
            } else {
                pin = input.substring(space1 + 1).toInt();
            }
        }
        cmd.toUpperCase();
        // ----------------------------------------

        // --- XỬ LÝ LỆNH ---
        if (cmd == "STOP") {
            digitalWrite(MOTOR_A_IN1, LOW); digitalWrite(MOTOR_A_IN2, LOW);
            digitalWrite(MOTOR_B_IN1, LOW); digitalWrite(MOTOR_B_IN2, LOW);
            Serial.println("[OK] Da DUNG tat ca dong co. He thong an toan.");
        } 
        else if (cmd == "SET") {
            if (!isOutputPin(pin)) {
                Serial.printf("[LOI] Chan %d khong phai chan Output hoac khong duoc phep!\r\n", pin);
            } else {
                lockComplementaryPin(pin); // Khóa chân đối nghịch
                digitalWrite(pin, val > 0 ? HIGH : LOW);
                Serial.printf("[OK] Da xuat %s ra chan %d\r\n", val > 0 ? "HIGH" : "LOW", pin);
            }
        }
        else if (cmd == "PWM") {
            if (!isOutputPin(pin)) {
                Serial.printf("[LOI] Chan %d khong ho tro PWM Output an toan!\r\n", pin);
            } else {
                if (val < 0 || val > 255) {
                    Serial.println("[LOI] Gia tri PWM phai tu 0 - 255!");
                } else {
                    lockComplementaryPin(pin);
                    analogWriteFrequency(1000); // Set tần số 1kHz
                    analogWrite(pin, val);
                    Serial.printf("[OK] Da xuat PWM (%d/255) ra chan %d\r\n", val, pin);
                }
            }
        }
        else if (cmd == "READ") {
            if (!isInputPin(pin)) {
                Serial.printf("[LOI] Chan %d khong phai la Input an toan de doc!\r\n", pin);
            } else {
                int state = digitalRead(pin);
                Serial.printf("[OK] Tinh hieu tai chan %d hien tai la: %d\r\n", pin, state);
            }
        }
        else if (cmd == "MON") {
            if (!isInputPin(pin)) {
                Serial.printf("[LOI] Chan %d khong hop le de Monitor!\r\n", pin);
            } else {
                Serial.printf("[OK] Dang theo doi lien tuc chan %d. Nhap 'STOP' de dung.\r\n", pin);
                monitorPin = pin; 
            }
        }
        else {
            Serial.println("[LOI] Lenh khong hop le! Vui long dung SET, PWM, READ, MON hoac STOP.");
        }
        
        if (monitorPin == -1) Serial.print("AGV-CLI> ");
    }
}