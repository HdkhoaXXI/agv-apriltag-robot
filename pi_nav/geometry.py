"""Hình học định vị AprilTag – thuần numpy, không phụ thuộc camera / OpenCV.

Hệ trục (quy tắc dự án, quy ước ROS):
  - Bản đồ (map): gốc = điểm xuất phát (bản đồ chính thức 2026-11-14), x tới trước, y sang trái, z lên, yaw dương ngược chiều kim đồng hồ.
  - Xe (base): gốc tâm trục 2 bánh trên mặt sàn, x tới trước, y sang trái, z lên.
  - Camera (quang học OpenCV): z theo trục quang (nhìn ra), x sang phải ảnh, y xuống dưới ảnh.

Phương pháp (tương đương PLAN 3.5 bước 4 `T_map_base = T_map_tag · T_cam_tag⁻¹ · T_base_cam⁻¹`
chiếu xuống mặt sàn): mỗi tag chỉ dùng 2 đại lượng KHÔNG phụ thuộc chiều xoay tag trong mặt tường:
  t_c : vị trí tâm tag trong hệ camera (m)
  n_c : pháp tuyến mặt tag trong hệ camera, chiều hướng VỀ PHÍA camera
Vì vậy tag dán xoay 90°/180° trên tường vẫn cho cùng kết quả, và thứ tự góc của detector không ảnh hưởng.
Giả thiết: tag dán đứng (mặt tag vuông góc sàn) – pháp tuyến nằm ngang.
"""
import math

import numpy as np

# Camera nhìn theo +x của xe, không nghiêng: cột i của R0 = trục i của camera biểu diễn trong hệ xe.
#   cam x (phải ảnh)  = -y xe ;  cam y (xuống)  = -z xe ;  cam z (trục quang) = +x xe
R_BASE_CAM0 = np.array([[0.0, 0.0, 1.0],
                        [-1.0, 0.0, 0.0],
                        [0.0, -1.0, 0.0]])


def wrap_pi(a):
    """Đưa góc (rad) về (-pi, pi]."""
    return math.atan2(math.sin(a), math.cos(a))


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=float)


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def base_cam_rotation(roll_deg=0.0, pitch_deg=0.0, yaw_deg=0.0):
    """R_base_cam (vector camera -> vector xe). roll/pitch/yaw là độ lệch lắp đặt quanh trục x/y/z CỦA XE,
    áp theo thứ tự Rz(yaw)·Ry(pitch)·Rx(roll) lên camera chuẩn nhìn thẳng +x.
    pitch dương = chúi xuống (quanh +y xe, ROS)."""
    r, p, y = (math.radians(v) for v in (roll_deg, pitch_deg, yaw_deg))
    return rot_z(y) @ rot_y(p) @ rot_x(r) @ R_BASE_CAM0


class Extrinsic:
    """T_base_cam: vị trí + hướng camera trong hệ xe."""

    def __init__(self, x_m, y_m, z_m, roll_deg=0.0, pitch_deg=0.0, yaw_deg=0.0):
        self.t = np.array([x_m, y_m, z_m], dtype=float)
        self.rpy_deg = (float(roll_deg), float(pitch_deg), float(yaw_deg))
        self.R = base_cam_rotation(*self.rpy_deg)

    def __repr__(self):
        return (f"Extrinsic(x={self.t[0]:.3f}, y={self.t[1]:.3f}, z={self.t[2]:.3f} m, "
                f"rpy={self.rpy_deg[0]:.2f}/{self.rpy_deg[1]:.2f}/{self.rpy_deg[2]:.2f} deg)")


def normal_towards_camera(n_c, t_c):
    """Pháp tuyến đơn vị, đổi dấu nếu cần để hướng về camera (n·t < 0, vì t là camera -> tag)."""
    n = np.asarray(n_c, dtype=float)
    n = n / np.linalg.norm(n)
    return -n if float(n @ np.asarray(t_c, dtype=float)) > 0 else n


def view_angle_deg(t_c, n_c):
    """Góc giữa pháp tuyến tag và tia tag -> camera (0 = nhìn chính diện)."""
    t = np.asarray(t_c, dtype=float)
    n = normal_towards_camera(n_c, t)
    c = float(-(n @ t) / np.linalg.norm(t))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def robot_pose_from_tag(t_c, n_c, ext, tag_x, tag_y, tag_yaw_rad):
    """Pose xe (x, y, theta) trên bản đồ từ 1 tag.

    tag_x, tag_y : tâm tag trên bản đồ (m); tag_yaw_rad : hướng pháp tuyến tag (chiều vào phòng) so với +x bản đồ.
    Trả về (x, y, theta, info) – info có p_b (tâm tag trong hệ xe) để kiểm tra độ cao.
    """
    t_c = np.asarray(t_c, dtype=float)
    n_c = normal_towards_camera(n_c, t_c)
    p_b = ext.R @ t_c + ext.t           # tâm tag trong hệ xe
    n_b = ext.R @ n_c                   # pháp tuyến trong hệ xe
    psi_b = math.atan2(n_b[1], n_b[0])  # hướng pháp tuyến nhìn từ xe
    theta = wrap_pi(tag_yaw_rad - psi_b)
    c, s = math.cos(theta), math.sin(theta)
    x = tag_x - (c * p_b[0] - s * p_b[1])
    y = tag_y - (s * p_b[0] + c * p_b[1])
    return x, y, theta, {"p_b": p_b, "n_b": n_b}

def tam_tag_ban_do(pose, ext, t_c, n_c):
    """NGHỊCH của `robot_pose_from_tag`: biết pose xe (x, y, theta) trên bản đồ và PnP (t_c, n_c) của một tag,
    suy ra TÂM tag trên bản đồ (x, y, z) và hướng pháp tuyến (chiều vào phòng, rad). Dùng cho khảo sát tag
    (pi_nav/khao_sat.py) – MỘT bản duy nhất của phép đổi này. Trả (x, y, z, yaw, p_b)."""
    x, y, th = pose
    t_c = np.asarray(t_c, dtype=float)
    n_c = normal_towards_camera(n_c, t_c)
    p_b = ext.R @ t_c + ext.t
    n_b = ext.R @ n_c
    c, s = math.cos(th), math.sin(th)
    px = x + c * p_b[0] - s * p_b[1]
    py = y + s * p_b[0] + c * p_b[1]
    return px, py, float(p_b[2]), wrap_pi(th + math.atan2(n_b[1], n_b[0])), p_b


def observe_tag(robot, ext, tag_xyz, tag_yaw_rad):
    """Mô hình thuận (dùng cho test / phủ tầm nhìn): xe ở robot=(x, y, theta), tag ở tag_xyz với pháp tuyến
    tag_yaw_rad -> (t_c, n_c) như camera đo được."""
    x, y, th = robot
    p_map = np.asarray(tag_xyz, dtype=float)
    Rm = rot_z(th)
    p_b = Rm.T @ (p_map - np.array([x, y, 0.0]))
    n_map = np.array([math.cos(tag_yaw_rad), math.sin(tag_yaw_rad), 0.0])
    n_b = Rm.T @ n_map
    t_c = ext.R.T @ (p_b - ext.t)
    n_c = ext.R.T @ n_b
    return t_c, n_c


def fuse_poses(poses, weights):
    """Trung bình có trọng số: x, y tuyến tính; theta qua sin/cos. Trả (x, y, theta, spread_m)."""
    w = np.asarray(weights, dtype=float)
    P = np.asarray(poses, dtype=float).reshape(-1, 3)
    if P.shape[0] == 0 or w.sum() <= 0:
        raise ValueError("khong co pose de gop")
    w = w / w.sum()
    x = float(w @ P[:, 0])
    y = float(w @ P[:, 1])
    th = math.atan2(float(w @ np.sin(P[:, 2])), float(w @ np.cos(P[:, 2])))
    spread = float(np.sqrt(w @ ((P[:, 0] - x) ** 2 + (P[:, 1] - y) ** 2)))
    return x, y, th, spread


# ----------------------------------------------------------------------- tối ưu chung 3 bậc tự do (x, y, theta)
def tag_corners_map(x, y, z, yaw_rad, size_m):
    """4 góc viền đen của tag trên bản đồ, thứ tự TRÊN-TRÁI, TRÊN-PHẢI, DƯỚI-PHẢI, DƯỚI-TRÁI khi đứng trong phòng
    nhìn vào tag (tag dán đứng, cạnh nằm ngang / thẳng đứng)."""
    n = np.array([math.cos(yaw_rad), math.sin(yaw_rad), 0.0])
    up = np.array([0.0, 0.0, 1.0])
    right = np.cross(up, n)
    c = np.array([x, y, z], dtype=float)
    h = size_m / 2
    return np.array([c - h * right + h * up, c + h * right + h * up, c + h * right - h * up, c - h * right - h * up])


def classify_corners(P_b, center_b, n_b):
    """P_b (4x3): 4 góc tag trong hệ xe (từ PnP). Trả hoán vị idx sao cho P_b[idx] theo thứ tự TL, TR, BR, BL,
    hoặc None nếu tag xoay lưng chừng (~45°) không phân loại được."""
    up = np.array([0.0, 0.0, 1.0])
    nh = np.array([n_b[0], n_b[1], 0.0])
    right = np.cross(up, nh / np.linalg.norm(nh))
    slot = {(False, True): 0, (True, True): 1, (True, False): 2, (False, False): 3}
    idx = [None] * 4
    for k in range(4):
        d = P_b[k] - center_b
        idx[slot[(float(d @ right) > 0, float(d @ up) > 0)]] = k
    return None if None in idx else idx


def project_points(pose, ext, K, P_map):
    """Chiếu điểm bản đồ (Nx3) lên ảnh đã khử méo khi xe ở pose=(x, y, theta). Trả (uv Nx2, z camera N)."""
    x, y, th = pose
    P_b = (np.asarray(P_map, dtype=float) - np.array([x, y, 0.0])) @ rot_z(th)      # = Rz(th)^T · (P - t)
    P_c = (P_b - ext.t) @ ext.R                                                     # = R^T · (P_b - t_bc)
    z = np.where(P_c[:, 2] > 1e-3, P_c[:, 2], 1e-3)
    uv = np.stack([K[0, 0] * P_c[:, 0] / z + K[0, 2], K[1, 1] * P_c[:, 1] / z + K[1, 2]], axis=1)
    return uv, P_c[:, 2]


def tilt_extrinsic(ext, d_pitch_deg, d_roll_deg):
    """Extrinsic với pitch / roll lệch thêm (độ) so với cấu hình – ẩn phụ của refine_planar.
    CHỈ dùng trong một lần giải; KHÔNG BAO GIỜ ghi lại vào apriltag.yaml."""
    r, p, y = ext.rpy_deg
    return Extrinsic(ext.t[0], ext.t[1], ext.t[2], r + float(d_roll_deg), p + float(d_pitch_deg), y)


def refine_planar(pose0, ext, K, P_map, uv, iters=20, tilt_prior_deg=0.0, sigma_px=1.0, out=None):
    """Levenberg–Marquardt trên (x, y, theta) cực tiểu sai số chiếu lại (px) của mọi góc tag.
    Trả (pose, rms_px, JTJ) – JTJ để ước lượng độ bất định: cov ≈ sigma_px² · JTJ⁻¹.

    tilt_prior_deg > 0: thêm 2 ẩn phụ Δpitch / Δroll của extrinsic, có ràng buộc mềm (prior) lệch chuẩn
    `tilt_prior_deg` độ. BẮT BUỘC khi tag dán CAO hơn camera: pitch / roll lắp đặt luôn còn sai số, và nếu
    coi chúng là CHÍNH XÁC thì toạ độ dọc của góc tag trong ảnh bị hiểu thành KHOẢNG CÁCH – 1° nghiêng
    biến thành ~50 mm sai vị trí và hàng chục độ sai hướng (lỗi 2026-11-22 trên ID3). Cỡ tag đã khoá được
    tỉ lệ nên nới 2 ẩn này KHÔNG làm tăng độ bất định vị trí, chỉ bỏ liên kết giả pitch ↔ khoảng cách.
    `sigma_px` = nhiễu góc tag giả định (để cân prior với phần dư pixel). `out`: dict nhận Δpitch / Δroll.

    JTJ trả về LUÔN là 3x3 của (x, y, theta); khi có ẩn phụ thì đã KHỬ (marginalize) 2 ẩn đó bằng phần bù
    Schur, nên công thức cov = sigma_px² · JTJ⁻¹ của phía gọi không đổi.
    """
    uv = np.asarray(uv, dtype=float)
    npx = uv.size
    tilt = float(tilt_prior_deg or 0.0) > 0
    nvar = 5 if tilt else 3
    eps = np.array([1e-5, 1e-5, 1e-5, 1e-4, 1e-4])[:nvar]
    w_prior = float(sigma_px) / float(tilt_prior_deg) if tilt else 0.0

    def resid(p):
        proj, z = project_points(p[:3], tilt_extrinsic(ext, p[3], p[4]) if tilt else ext, K, P_map)
        r = (proj - uv).ravel()
        if np.any(z <= 1e-3):
            r = r + 1e3
        return np.concatenate([r, w_prior * p[3:5]]) if tilt else r

    def jac(p, r0):
        J = np.empty((r0.size, nvar))
        for i in range(nvar):
            q = p.copy()
            q[i] += eps[i]
            J[:, i] = (resid(q) - r0) / eps[i]
        return J

    p = np.concatenate([np.asarray(pose0, dtype=float), np.zeros(nvar - 3)])
    r = resid(p)
    cost = float(r @ r)
    lam = 1e-3
    for _ in range(iters):
        J = jac(p, r)
        A, g = J.T @ J, J.T @ r
        try:
            dp = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
        except np.linalg.LinAlgError:
            break
        r_new = resid(p + dp)
        cost_new = float(r_new @ r_new)
        if cost_new < cost:
            p, r, lam = p + dp, r_new, lam * 0.3
            done = cost - cost_new < 1e-10
            cost = cost_new
            if done:
                break
        else:
            lam *= 10
            if lam > 1e8:
                break
    J = jac(p, r)
    p[2] = wrap_pi(p[2])
    A = J.T @ J
    if tilt:
        # phần bù Schur: thông tin của (x, y, theta) sau khi khử Δpitch / Δroll (= nghịch đảo khối 3x3 của cov)
        try:
            A = A[:3, :3] - A[:3, 3:] @ np.linalg.solve(A[3:, 3:], A[3:, :3])
        except np.linalg.LinAlgError:
            A = A[:3, :3]
        if out is not None:
            out["d_pitch_deg"], out["d_roll_deg"] = float(p[3]), float(p[4])
    rpx = resid(p)[:npx]
    return (float(p[0]), float(p[1]), float(p[2])), math.sqrt(float(rpx @ rpx) / npx), A


def mirror_hypothesis(pose, ext, tag_x, tag_y, tag_yaw_rad):
    """Nghiệm 'gương' của bài toán 1 tag: camera đối xứng qua đường pháp tuyến tag, góc lệch tag trong ảnh giữ
    nguyên. Dùng làm điểm khởi tạo thứ hai để phát hiện nghiệm mơ hồ."""
    x, y, th = pose
    c, s = math.cos(th), math.sin(th)
    cam = np.array([x + c * ext.t[0] - s * ext.t[1], y + s * ext.t[0] + c * ext.t[1]])
    n = np.array([math.cos(tag_yaw_rad), math.sin(tag_yaw_rad)])
    d = cam - np.array([tag_x, tag_y])
    cam2 = np.array([tag_x, tag_y]) + 2 * (d @ n) * n - d
    alpha = math.atan2(tag_y - cam[1], tag_x - cam[0])
    alpha2 = math.atan2(tag_y - cam2[1], tag_x - cam2[0])
    th2 = alpha2 - (alpha - th)
    c2, s2 = math.cos(th2), math.sin(th2)
    return (cam2[0] - (c2 * ext.t[0] - s2 * ext.t[1]), cam2[1] - (s2 * ext.t[0] + c2 * ext.t[1]), wrap_pi(th2))
