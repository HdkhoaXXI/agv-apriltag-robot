# AprilTag-Localized AGV · Raspberry Pi 4 + ESP32

**English** · [Tiếng Việt](README.vi.md)

Graduation project, Control & Automation Engineering, UTE – University of Da Nang (2026).
**Team:** Hoang Dang Khoa, Nguyen Tu Luc · **Advisor:** Dr. Cao Nguyen Khoa Nam

<!-- Add media/robot.jpg and media/agv_live.gif, then remove this comment wrapper:
<p align="center">
  <img src="media/robot.jpg" width="45%" alt="The AGV">
  <img src="media/agv_live.gif" width="45%" alt="Web UI driving the AGV">
</p>
-->

A differential-drive AGV that moves inside a measured room on a 0.25 m grid. The user picks a goal or a route in a web
page; the robot plans a path, turns in place and drives to the goal. Its pose comes from wheel encoders and a gyro, and is
corrected by a camera that reads AprilTags on the walls when the robot stops. It halts on a bumper hit, an obstacle
ahead, a critical battery, a lost link or leaving the map.

> This is a cleaned public copy of the project. Lab notes, raw measurement logs and the thesis report are kept private.
> Comments and some docs are in Vietnamese.

## Interactive system map

<p align="center">
  <a href="https://hdkhoaxxi.github.io/agv-apriltag-robot/"><img src="media/agv_wiki.gif" width="85%" alt="Rotating 3D map of the AGV system"></a>
</p>

**[Open the 3D map](https://hdkhoaxxi.github.io/agv-apriltag-robot/)** (in Vietnamese). It runs in any browser, on a phone or a computer. Each of the eight faces is
one part of the system. Drag to rotate, tap a node to read what it does and open its source file, or play a step-by-step flow.
It also has a 12-lesson course, 12 interactive labs (path planning, PID, pose gating, ToF stopping…), flashcards and a fault-finding quiz.

## What I worked on

| Area | Details |
|---|---|
| **Embedded firmware** (ESP32, C++, PlatformIO) | 20 ms wheel-speed PID, 4x quadrature decoding with PCNT, encoder + MPU6050 odometry, trapezoidal speed profile, wavefront path planner on the grid, pose correction from the Pi |
| **Safety layer** | 500 ms command watchdog, VL53L0X stop distance that scales with speed, four corner bumpers, 3S battery cut-off via INA219, tilt cut-off, map-boundary stop |
| **Computer vision** (Raspberry Pi 4, Python, OpenCV) | AprilTag `tag36h11` detection, `solvePnP` camera pose, camera extrinsic calibration tool, tag map of the room, tag survey and trust score, pose filtering against room walls |
| **Pi ↔ ESP32 link** | Custom checksummed UART frame protocol, link daemon with recovery, flashing the ESP32 from the Pi through GPIO (IO0/EN) |
| **Web apps** (Flask, vanilla JS) | Map editor + route control with single-operator lock, live camera with tag overlay, V4L2 camera settings panel |
| **Linux / deployment** | systemd services, auto-start on boot, CPU profiling on the Pi (localization 75 % → 32 % CPU) |
| **Testing & releases** | 328 Unity unit tests for firmware logic (`pio test -e native`), ~2 300 Python unit tests, versioned release notes |
| **Mechanical** | 3D-printed chassis designed in Autodesk Inventor (PLA / PETG) |

## Current version

The `main` branch holds firmware **1.8.2** · Pi software **2.8.0**, an **experimental** build (December 2026).
The stable build used in the thesis is firmware **1.8.1** · Pi **2.7.0**: [browse it at commit de39ba3](https://github.com/HdkhoaXXI/agv-apriltag-robot/tree/de39ba3).

Main additions since the first public copy:

| Version | What changed |
|---|---|
| Pi 2.8.0 (experimental) | Obstacle auto-avoidance after a ToF stop (off by default), speed setting, CAUTION label near obstacles, PAUSE / STOP messages that match the real robot state |
| AGV Live (experimental) | Searches V4L2 camera settings for AprilTag detection and proposes them; the user applies them. Two-step POSE button, not yet tried on the robot |
| Firmware 1.8.2 | The PAUSE event for a ToF stop carries the measured distance |
| Pi 2.7.0 | One browser at a time holds control; others watch and can request it. Any browser on the page can still press PAUSE / STOP. Tested in software only, not yet on the robot |
| Pi 2.6.x | "Localizable area" map layer; tags that are detected but too far to correct the pose are labelled as such |
| Pi 2.5.x | Per-tag trust score that drops tags that seem to have been moved; weighted least squares (Huber) tag survey accumulated over several scans |
| Pi 2.3–2.4 | Tag survey mode: plan a scan route on the map, scored by wall coverage. Uses a separate experimental firmware build |
| Firmware 1.8.1 | Four corner bumpers on two input pins; front / rear is inferred from the motion just before contact, and only the way out is allowed |

> **⚠ Experimental build.** In the 24 December runs the robot still touched obstacles while avoiding them. Automatically marked
> obstacles block only their own grid cell during planning, even with auto-avoidance off, so the robot can brush against them.
> Keep someone next to the robot, ready to cut the battery switch.

## Architecture

<p align="center"><img src="media/block_diagram_en.png" width="55%" alt="Block diagram"></p>

| Folder | Runs on | Role |
|---|---|---|
| [`ESP32_AGV/`](ESP32_AGV) | ESP32 | motor control, odometry, safety, grid planner, unit tests |
| [`pi_link/`](pi_link) | Pi | `agv-link` UART bridge service, terminal tool, GPIO flashing |
| [`pi_nav/`](pi_nav) | Pi | AprilTag localization (`agv-loc`), tag diagnostics page (port 8083) |
| [`pi_map/`](pi_map) | Pi | map & control web app (port 8082) |
| [`pi_cam/`](pi_cam) | Pi | shared camera stream service |
| [`analysis/`](analysis) | PC | plotting scripts for logged runs |
| [`ESP32_AGV_old/`](ESP32_AGV_old) | – | earlier robot code, kept as golden reference for tests |

More detail (Vietnamese): [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), release notes in [docs/releases/](docs/releases).

## Results from real runs

| Test | Result |
|---|---|
| Wheel speed step 0 → 70 rpm | overshoot 0.6 %, rise 0.34 s |
| Odometry, 600 mm square on the floor | loop-closure error 26 mm |
| Go-to-goal on the grid | final error 8 mm |
| AprilTag lateral error | about 10–41 mm depending on the tag |

<p align="center">
  <img src="media/pid_step_en.png" width="32%" alt="PID step response">
  <img src="media/odometry_square_en.png" width="32%" alt="Odometry square test">
  <img src="media/nav_goto_en.png" width="32%" alt="Go-to-goal run">
</p>

## Where to look in the code

| File | What it shows |
|---|---|
| [`ESP32_AGV/src/speed_ctrl.cpp`](ESP32_AGV/src/speed_ctrl.cpp) | wheel speed loop |
| [`ESP32_AGV/src/follower.cpp`](ESP32_AGV/src/follower.cpp) | path following, turn-in-place |
| [`ESP32_AGV/src/safety.cpp`](ESP32_AGV/src/safety.cpp) | safety stops |
| [`ESP32_AGV/src/protocol.cpp`](ESP32_AGV/src/protocol.cpp) | UART protocol |
| [`pi_nav/localize.py`](pi_nav/localize.py), [`pi_nav/geometry.py`](pi_nav/geometry.py) | tag → robot pose |
| [`pi_map/lap_duong.py`](pi_map/lap_duong.py) | route planning in the web app |

## Run the tests

```bash
cd ESP32_AGV && pio test -e native          # firmware logic, no hardware needed
cd pi_link && python3 -m unittest discover -s tests
```
(`pi_nav` and `pi_map` tests also need `opencv-python`, `numpy`, `flask`.)

## What I learned

- Tuning a real control loop against measurements: PWM deadband, gyro scale, wheel base.
- Fitting vision, two web apps and background services into a Raspberry Pi 4 CPU budget.
- Keeping a hardware project safe and repeatable with unit tests, release notes and rollback plans.

---
Contact: [GitHub @HdkhoaXXI](https://github.com/HdkhoaXXI)
<!-- Add later: · [LinkedIn](https://www.linkedin.com/in/...) · Demo video: [YouTube](https://youtu.be/...) -->
