// pathfinder.h - wavefront BFS. KHOI NGUYEN VAN (PLAN_AGV_NEW.md A1-A3).
// Nguon: ESP32_AGV_old/include/cfg-pathfinder.h:5-63.
// Thay doi DUY NHAT so voi ban cu:
//   - `#include <Arduino.h>` (cfg-pathfinder.h:3) -> `#include "config.h"` (de bien dich duoc tren PC).
//   - `#define MAX_GRID 20` (cfg-pathfinder.h:5) -> MAX_GRID dinh nghia trong config.h.
//   - Ban 1.7.0 (nguoi dung duyet 14/12/2026, CHI phan lien quan kich thuoc luoi): MAX_GRID tang (config.h) va mang
//     `queue` thanh `static` (truoc do nam tren stack 8 KB cua task loop: MAX_GRID^2 x 8 byte).
// Ngoai hai diem do than ham giu nguyen tung ky tu. KHONG sua neu chua hoi (quy tac du an). Test golden: test/test_pathfinder.
#pragma once  // (guard cu CFG_PATHFINDER_H doi ten de khong trung header cu trong test)
#include "config.h"

struct Node { int x, y; };

extern int obstacleMap[MAX_GRID][MAX_GRID];
extern int waveMap[MAX_GRID][MAX_GRID];

inline void addObstacle(int x, int y) {
    if(x < MAX_GRID && y < MAX_GRID) obstacleMap[x][y] = 1;
}

inline void clearObstacles() {
    for(int i=0; i<MAX_GRID; i++) for(int j=0; j<MAX_GRID; j++) obstacleMap[i][j] = 0;
}

inline bool planWavefront(int startX, int startY, int goalX, int goalY, Node* path, int& pathLen, int gridW, int gridH) {
    for(int i=0; i<gridW; i++) for(int j=0; j<gridH; j++) waveMap[i][j] = -1;

    static Node queue[MAX_GRID * MAX_GRID];   // 1.7.0: stack -> bo nho tinh (MAX_GRID lon); chi task loop goi
    int head = 0, tail = 0;

    queue[tail++] = {goalX, goalY};
    waveMap[goalX][goalY] = 0;

    while(head < tail) {
        Node curr = queue[head++];
        if(curr.x == startX && curr.y == startY) break;

        int dx[] = {1, -1, 0, 0}; int dy[] = {0, 0, 1, -1};
        for(int i=0; i<4; i++) {
            int nx = curr.x + dx[i], ny = curr.y + dy[i];
            if(nx >=0 && nx < gridW && ny >=0 && ny < gridH && obstacleMap[nx][ny] == 0 && waveMap[nx][ny] == -1) {
                waveMap[nx][ny] = waveMap[curr.x][curr.y] + 1;
                queue[tail++] = {nx, ny};
            }
        }
    }

    pathLen = 0;
    Node curr = {startX, startY};
    if(waveMap[curr.x][curr.y] == -1) return false;

    while(curr.x != goalX || curr.y != goalY) {
        path[pathLen++] = curr;
        int minVal = waveMap[curr.x][curr.y];
        Node next = curr;

        int dx[] = {1, -1, 0, 0}; int dy[] = {0, 0, 1, -1};
        for(int i=0; i<4; i++) {
            int nx = curr.x + dx[i], ny = curr.y + dy[i];
            if(nx >=0 && nx < gridW && ny >=0 && ny < gridH && waveMap[nx][ny] >= 0 && waveMap[nx][ny] < minVal) {
                minVal = waveMap[nx][ny];
                next = {nx, ny};
            }
        }
        curr = next;
    }
    path[pathLen++] = {goalX, goalY};
    return true;
}
