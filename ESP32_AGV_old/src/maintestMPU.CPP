#include <Arduino.h>
#include <Wire.h>

#define SDA_PIN 21
#define SCL_PIN 22
#define MPU_ADDR 0x68

// Máy trạng thái (State Machine) để quản lý luồng hoạt động
enum State { WAITING_Z, RUNNING, PAUSED };
State currentState = WAITING_Z;

unsigned long lastReadTime = 0;
int scanInterval = 250; // Mặc định 250ms (0.25s)

void scanI2C() {
    byte error, address;
    int nDevices = 0;
    Serial.println("\n[SYSTEM] Dang quet cac thiet bi tren bus I2C...");
    for(address = 1; address < 127; address++ ) {
        Wire.beginTransmission(address);
        error = Wire.endTransmission();
        if (error == 0) {
            Serial.printf("[SUCCESS] Tim thay thiet bi I2C tai dia chi: 0x%02X\n", address);
            nDevices++;
        }
    }
    if (nDevices == 0) Serial.println("[ERROR] Khong tim thay thiet bi I2C nao!");
    else Serial.println("[SYSTEM] Quet I2C hoan tat.\n");
}

void setupMPU() {
    Wire.beginTransmission(MPU_ADDR);
    Wire.write(0x6B); 
    Wire.write(0x00); 
    Wire.endTransmission(true);
}

void setup() {
    Serial.begin(115200);
    Wire.begin(SDA_PIN, SCL_PIN);
    Wire.setClock(400000); 

    Serial.println("=========================================");
    Serial.println("    AGV MPU6050 TEST (REAL UNITS)        ");
    Serial.println("=========================================");
    scanI2C();
    setupMPU();

    Serial.println(">>> YEU CAU: Nhap 'z' tren Terminal de bat dau doc <<<");
}

void loop() {
    // 1. Lắng nghe phím bấm lập tức
    if (Serial.available() > 0) {
        char cmd = Serial.peek(); // Nhìn trước ký tự đầu tiên

        if (currentState == WAITING_Z && (cmd == 'z' || cmd == 'Z')) {
            Serial.read(); // Đọc để xóa bộ đệm
            currentState = RUNNING;
            Serial.println("\n[SYSTEM] Bat dau doc du lieu... (Nhan 'x' de TAM DUNG)");
        } 
        else if (currentState == RUNNING && (cmd == 'x' || cmd == 'X')) {
            Serial.read(); // Đọc để xóa bộ đệm
            currentState = PAUSED;
            Serial.println("\n=========================================");
            Serial.println("[PAUSED] TEMINAL DA DUNG.");
            Serial.println(">>> Nhap toc do quet moi (bo so cua 100, vd: 500) de tiep tuc:");
        }
    }

    // 2. Xử lý logic khi tạm dừng (Đợi nhập số)
    if (currentState == PAUSED) {
        if (Serial.available() > 0) {
            String input = Serial.readStringUntil('\n'); // Đọc toàn bộ dòng chữ số
            input.trim(); // Cắt khoảng trắng/xuống dòng thừa
            
            if (input.length() > 0) {
                int newSpeed = input.toInt();
                
                // Kiểm tra điều kiện: Lớn hơn 0 và chia hết cho 100
                if (newSpeed > 0 && newSpeed % 100 == 0) {
                    scanInterval = newSpeed;
                    Serial.printf("[SYSTEM] Da cap nhat toc do quet: %d ms\n", scanInterval);
                    Serial.println("[SYSTEM] Tiep tuc doc... (Nhan 'x' de TAM DUNG)");
                    currentState = RUNNING;
                } else {
                    Serial.println("[LOI] Toc do khong hop le! Phai la bo so cua 100 (VD: 100, 200, 1000). Nhap lai:");
                }
            }
        }
    }

    // 3. Xử lý việc in dữ liệu (Không dùng delay để tránh đơ phím)
    if (currentState == RUNNING) {
        if (millis() - lastReadTime >= scanInterval) {
            lastReadTime = millis();
            
            Wire.beginTransmission(MPU_ADDR);
            Wire.write(0x3B);  
            Wire.endTransmission(false);
            Wire.requestFrom((uint16_t)MPU_ADDR, (uint8_t)14, true);  

            if (Wire.available() == 14) {
                // Đọc dữ liệu Raw
                int16_t rawAcX = Wire.read() << 8 | Wire.read();
                int16_t rawAcY = Wire.read() << 8 | Wire.read();
                int16_t rawAcZ = Wire.read() << 8 | Wire.read();
                int16_t rawTemp = Wire.read() << 8 | Wire.read();
                int16_t rawGyX = Wire.read() << 8 | Wire.read();
                int16_t rawGyY = Wire.read() << 8 | Wire.read();
                int16_t rawGyZ = Wire.read() << 8 | Wire.read();

                // Chuyển đổi sang đơn vị Vật lý
                float AcX = rawAcX / 16384.0;
                float AcY = rawAcY / 16384.0;
                float AcZ = rawAcZ / 16384.0;
                
                float GyX = rawGyX / 131.0;
                float GyY = rawGyY / 131.0;
                float GyZ = rawGyZ / 131.0;

                // In định dạng 2 hàng với đơn vị rõ ràng (%.2f: lấy 2 số thập phân)
                Serial.printf("Accel(g)   : %5.2f | %5.2f | %5.2f\r\n", AcX, AcY, AcZ);
                Serial.printf("Gyro(deg/s): %5.2f | %5.2f | %5.2f\r\n", GyX, GyY, GyZ);
                Serial.println("---------------------------------------------------------");
            }
        }
    }
}