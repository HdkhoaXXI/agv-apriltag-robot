#ifndef CFG_WIFI_H
#define CFG_WIFI_H
#include <WiFi.h>

const char* ssid = "<WIFI_SSID>";  
// Điền mật khẩu thật khi build, không commit giá trị thật.
const char* password = "<WIFI_PASSWORD>";      

inline void setupWiFi() {
    IPAddress local_IP(192, 0, 2, 1);
    IPAddress gateway(192, 0, 2, 1);    
    IPAddress subnet(255, 255, 255, 0);

    WiFi.softAPConfig(local_IP, gateway, subnet);
    if (WiFi.softAP(ssid, password, 6)) {
        Serial.println("[WIFI] Da bat phat song.");
    }
}
#endif