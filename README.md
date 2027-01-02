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
ahead, an empty battery, a lost link or leaving the map.

> This is a cleaned public copy of the project. Lab notes, raw measurement logs and the thesis report are kept private.
> Comments and some docs are in Vietnamese.

## Interactive system map

<p align="center">
  <a href="https://hdkhoaxxi.github.io/agv-apriltag-robot/"><img src="media/ban_do_tau_dien.gif" width="95%" alt="Metro map of the AGV system, with emoji trains carrying data along seven lines"></a>
</p>

**[Open the metro map](https://hdkhoaxxi.github.io/agv-apriltag-robot/)** (in Vietnamese). It runs in any browser, on a phone or a computer. Each line is one
job of the robot, each station is one part of the system, and the moving icons are what the line carries: images, tags, poses, commands, power.
Tap a line to ride it station by station. Tap a station to read what it does, see what fails with it, and open its source files.

## What I worked on

| Area | Details |
|---|---|
| **Embedded firmware** (ESP32, C++, PlatformIO) | 20 ms wheel-speed PID, 4x quadrature decoding with PCNT, encoder + MPU6050 odometry, trapezoidal speed profile, wavefront path planner on the grid, pose correction from the Pi |
| **Safety layer** | 500 ms command watchdog, VL53L0X stop distance that scales with speed, four corner bumpers, 3S battery cut-off via INA219, tilt cut-off, map-boundary stop |
| **Computer vision** (Raspberry Pi 4, Python, OpenCV) | AprilTag `tag36h11` detection, `solvePnP` camera pose, three-way camera extrinsic calibration with cross-validation, tag map of the room, tag survey and trust score, pose filtering against room walls |
| **Pi ↔ ESP32 link** | Custom checksummed UART frame protocol, link daemon with recovery, flashing the ESP32 from the Pi through GPIO (IO0/EN) |
| **Web apps** (Flask, vanilla JS) | Map editor + route control with single-operator lock, live camera with tag overlay, V4L2 camera settings panel |
| **Linux / deployment** | systemd services, auto-start on boot, CPU profiling on the Pi (localization 75 % → 32 % CPU) |
| **Testing & releases** | 383 Unity unit tests for firmware logic (`pio test -e native`), ~2 700 Python unit tests, versioned release notes |
| **Mechanical** | 3D-printed chassis designed in Autodesk Inventor (PLA / PETG) |

## Current version

The `main` branch holds firmware **1.8.6-giu** · Pi software **2.8.0** · AGV Live **2.3.0** (December 2026). Since 2 January 2027 the robot runs Pi software **3.0.0** with the same firmware and AGV Live, and the thesis
lists that as current; the 3.0.0 source is not in this public copy yet. The ten AprilTag on / off runs in the thesis were measured with **1.8.3-bien**: [browse it at commit 63e2d63](https://github.com/HdkhoaXXI/agv-apriltag-robot/tree/63e2d63). Items marked "experimental" have not met their target yet or need more testing on the robot.
Previous build, firmware **1.8.1** · Pi **2.7.0**: [browse it at commit de39ba3](https://github.com/HdkhoaXXI/agv-apriltag-robot/tree/de39ba3).

Main additions since the first public copy:

| Version | What changed |
|---|---|
| Firmware 1.8.6-giu (experimental) | Drive by hand: hold one of four buttons (forward, backward, turn left, turn right) and release to stop. The ESP32 stops by itself when no signal arrives for 300 ms, and one hold lasts at most 15 s. Tried on the robot with the button held: the ToF sensor stopped it (30 December 2026); each front bumper, STOP and losing the web page stopped it (31 December 2026). There is no distance sensor at the back, only bumpers, and obstacles drawn on the map do not block hand driving. The control page was also rearranged: short help for each field, and the lock, SCAN and POSE buttons stay on top |
| Firmware 1.8.5-quay (experimental) | "Xoay tại chỗ" (rotate in place) button on the map: any angle up to 100 turns, with its own turning speed of 30 to 200 °/s (86 by default). It works down to 200 mm from the boundary; routes still need 350 mm and stay within ±180°. On 29 December 2026, during turns of many revolutions, STOP and a hand-pressed bumper each stopped the robot. The ToF sensor does not stop it while turning. The pose drifts over many turns: after 20 s at about 136 °/s, the first AprilTag fix corrected it by about 19 cm and 14°, so let the robot localize again before driving. Not tried yet: turning near 200 °/s, turning at 200 to 350 mm from the boundary, a full 100-turn run |
| Map page, 29 December 2026 | Fields for acceleration and deceleration (100 to 600 mm/s²). Speed up to 300 mm/s after a confirmation; the default limit is still 200, and 300 has not been measured on the robot. The robot drawing now moves smoothly, about 0.1 s behind the real pose on a good network (measured with a simulated robot); numbers and safety checks still use the latest pose |
| Firmware 1.8.3-bien (experimental) | `$EXIT` command: when the robot sits too close to the boundary it drives straight out, up to 300 mm at 60 mm/s, checking its rules every 20 ms. On the map it is the "Ra khỏi biên" (leave the boundary) button |
| AGV Live, 26–27 December 2026 (the page still shows v2.3.0) | "Measure and calibrate" section: three-way camera extrinsic calibration, tape measurement of the robot to any wall, comparison with the camera before saving. Low and empty battery warnings on both pages |
| Configuration, 28 December 2026 (the robot has used 12 tags since 1 January 2027) | Map of 11 tags re-measured with a tape, camera angles re-estimated from 8 positions |
| Pi 2.8.0 | Obstacle auto-avoidance after a ToF stop (experimental, off by default), speed setting, CAUTION label near obstacles, PAUSE / STOP messages that match the real robot state. Since 29 December: a "Xoay" (rotate) button in the route list turns the robot in place by the typed angle, after a confirmation |
| AGV Live (experimental) | Searches V4L2 camera settings for AprilTag detection and proposes them; the user applies them. Two-step POSE button |
| Firmware 1.8.2 | The PAUSE event for a ToF stop carries the measured distance |
| Pi 2.7.0 | One browser at a time holds control; others watch and can request it. Any device on the private network can still press PAUSE / STOP. Tried on a laptop and a phone on 23 December 2026 |
| Pi 2.6.x | "Localizable area" map layer; tags that are detected but too far to correct the pose are labelled as such |
| Pi 2.5.x | Per-tag trust score that drops tags that seem to have been moved; weighted least squares (Huber) tag survey accumulated over several scans |
| Pi 2.3–2.4 | Tag survey mode: plan a scan route on the map, scored by wall coverage. Uses a separate experimental firmware build |
| Firmware 1.8.1 | Four corner bumpers on two input pins; front / rear is inferred from the motion just before contact, and only the way out is allowed |

> **⚠ Auto-avoidance is not proven in general.** In 6 runs with a real box on 24 December 2026 the robot hit a bumper 4 times on the detour and never
> reached the waypoint. On 2 January 2027 (Pi 2.9.3) 3 of 3 runs reached both waypoints without contact, but with one box layout only, so it stays off by default. Automatically marked obstacles block only their own grid cell during planning, even with
> auto-avoidance off, so the robot can brush against them. Keep someone next to the robot, ready to cut the battery switch.
> The STOP button in the web page is not an emergency stop.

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

Current chassis, measured with a tape, December 2026:

| Test | Result |
|---|---|
| 12 m route (6 laps), AprilTag correction **off**, 5 runs, one goal point | position error 11.5 ± 4.5 mm, heading 2.0° |
| Same route, AprilTag correction **on**, 5 runs | position error 18.9 ± 4.1 mm, heading 0.9° |
| Static AprilTag localization, 7 points | RMS 24.0 mm and 1.87° |
| Start pose entered 100 mm wrong on purpose, 2 m loop, 3 runs per mode (1 January 2027) | AprilTag off: 97–107 mm from the goal; on: 4–7 mm |
| Passing cell centres, five waypoints, one tape reading each (1–2 January 2027) | 15–31 mm |
| Wheel speed PID, 22 runs with wheels lifted (2 January 2027) | fastest settling 1.56 s, **target of 0.5 s not met** |
| Camera pose against the tape, 25 mm threshold (1–2 January 2027) | up to 54 mm, **not met** |

All ten 12 m runs ended within 30 mm. Heading was better with AprilTag on, although 5 runs per mode are too few to be sure. Position was not better:
all 5 runs with it on stopped about 18 mm short along y.

Earlier tests, previous robot and chassis, November 2026:

| Test | Result | Read from |
|---|---|---|
| Right wheel speed step 0 → 70 rpm, wheels lifted, no load (12 Nov) | overshoot 0.6 %, rise 0.34 s | encoder |
| 600 mm square on the floor (21 Nov) | loop-closure error 26 mm | the robot's own odometry |
| Go-to-goal on the grid (23 Nov) | final error 8 mm | the robot's own odometry |
| AprilTag lateral error, old tag map (28 Nov) | about 10–41 mm depending on the tag | tape measure |

Values read from the robot's own odometry are not the true error on the floor.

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
