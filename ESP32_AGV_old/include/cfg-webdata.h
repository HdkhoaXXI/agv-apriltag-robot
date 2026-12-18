#ifndef CFG_WEB_H
#define CFG_WEB_H
#include <WebServer.h>
#include "cfg-pathfinder.h" 
#include "cfg-control.h"
#include "cfg-webUI.h"
extern WebServer server;

inline void handleRoot() {
    server.send(200, "text/html", index_html);
}

inline void handleSetPath() {
    if (!server.hasArg("plain")) {
        server.send(400, "text/plain", "Empty Body"); return;
    }
    
// --- BẮT ĐẦU ĐOẠN CODE BÓC TÁCH JSON ---
    String rawJson = server.arg("plain");
    
    int pStartIndex = rawJson.indexOf("[");
    int pEndIndex = rawJson.lastIndexOf("]");
    
    if(pStartIndex == -1 || pEndIndex == -1) {
        server.send(400, "text/plain", "Loi dinh dang JSON");
        return;
    }

    String pointsBlob = rawJson.substring(pStartIndex + 1, pEndIndex);
    totalWaypoints = 0;
    int pos = 0;

    // Quét vòng lặp để lấy từng cụm {"x":..., "y":...}
    while ((pos = pointsBlob.indexOf("{", pos)) != -1) {
        int endPos = pointsBlob.indexOf("}", pos);
        if (endPos == -1) break;
        
        String singlePoint = pointsBlob.substring(pos, endPos);
        
        int xKey = singlePoint.indexOf("\"x\":");
        int yKey = singlePoint.indexOf("\"y\":");
        
        if (xKey != -1 && yKey != -1) {
            int comma = singlePoint.indexOf(",", xKey);
            if(comma == -1) comma = singlePoint.length(); 
            
            // Ép kiểu từ float (ví dụ 1.0) sang int (1) cho bản đồ lưới Wavefront
            int vx = (int)singlePoint.substring(xKey + 4, comma).toFloat();
            int vy = (int)singlePoint.substring(yKey + 4).toFloat();
            
            pathList[totalWaypoints] = {vx, vy};
            totalWaypoints++;
            
            if(totalWaypoints >= 50) break; // Khóa an toàn chống tràn mảng RAM
        }
        pos = endPos + 1;
    }
    // --- KẾT THÚC ĐOẠN CODE BÓC TÁCH JSON ---
    finalPathLen = 0;
    clearObstacles(); // Gọi hàm làm sạch trước khi tính map mới
    
    for(int i = 0; i < totalWaypoints - 1; i++) {
        int segLen = 0;
        // Chạy Wavefront từng chặng (Node A -> Node B)
        planWavefront(pathList[i].x, pathList[i].y, pathList[i+1].x, pathList[i+1].y, 
                     &finalPath[finalPathLen], segLen, 10, 10);
        finalPathLen += segLen;
    }
    
    pathIdx = 1;
    isPathRunning = true;
    server.send(200, "text/plain", "WAVEFRONT OK");
}

inline void setupWeb() {
    server.on("/", handleRoot);
    server.on("/set_path", HTTP_POST, handleSetPath);
    server.begin();
}
#endif