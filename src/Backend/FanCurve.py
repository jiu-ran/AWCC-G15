# (c) GPLv3
# Temperature-to-fan-speed smooth monotone cubic Hermite spline (PCHIP, 4 control points) and hysteresis filter

import math
from typing import Dict, List, Optional, Sequence, Tuple


DEFAULT_CURVES: Dict[str, List[Tuple[int, int]]] = {
    # 电池模式：优先续航，55°C 以下极低速/停转，满载封顶较低以节省风扇功耗
    "battery_saver": [(0, 0), (55, 15), (80, 45), (100, 75)],
    # 安静模式：声学优先，50°C 以下停转，中高负载平缓爬升，噪音受控
    "quiet": [(0, 0), (50, 20), (78, 52), (100, 82)],
    # 平衡模式：Dell 日常默认档，48°C 以下静默，中高温线性稳定拉升
    "balanced": [(0, 0), (48, 28), (75, 65), (100, 92)],
    # 性能模式：低温保持约 20% 主动基础风量，48°C 起积极拉升，高温满转
    "performance": [(0, 20), (48, 48), (72, 82), (100, 100)],
    # G 模式：全速爆发覆盖，全温段 100% 满转
    "g_mode": [(0, 100), (45, 100), (75, 100), (100, 100)],
}


def _eval_points(points: Sequence[Tuple[int, int]], temp: float) -> int:
    if temp <= points[0][0]:
        return points[0][1]
    if temp >= points[-1][0]:
        return points[-1][1]
    for i in range(len(points) - 1):
        t0, s0 = points[i]
        t1, s1 = points[i + 1]
        if t0 <= temp <= t1:
            if t1 == t0:
                return s1
            ratio = (temp - t0) / (t1 - t0)
            return max(0, min(100, int(round(s0 + ratio * (s1 - s0)))))
    return points[-1][1]


def _compute_pchip_tangents(points: Sequence[Tuple[int, int]]) -> List[float]:
    """Compute Fritsch-Carlson monotone cubic Hermite tangents for sorted control points."""
    n = len(points)
    if n < 2:
        return [0.0] * n

    h = [float(points[k + 1][0] - points[k][0]) for k in range(n - 1)]
    d = [
        (points[k + 1][1] - points[k][1]) / h[k] if h[k] > 0 else 0.0
        for k in range(n - 1)
    ]

    if n == 2:
        return [d[0], d[0]]

    m = [0.0] * n

    # Interior tangents via weighted harmonic mean when adjacent secants share sign
    for k in range(1, n - 1):
        if d[k - 1] * d[k] <= 0.0:
            m[k] = 0.0
        else:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])

    # Non-centered three-point shape-preserving endpoint tangents
    m0 = ((2.0 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1])
    if m0 * d[0] <= 0.0:
        m0 = 0.0
    elif d[0] * d[1] <= 0.0 and abs(m0) > 3.0 * abs(d[0]):
        m0 = 3.0 * d[0]
    m[0] = m0

    mn = ((2.0 * h[-1] + h[-2]) * d[-1] - h[-1] * d[-2]) / (h[-1] + h[-2])
    if mn * d[-1] <= 0.0:
        mn = 0.0
    elif d[-1] * d[-2] <= 0.0 and abs(mn) > 3.0 * abs(d[-1]):
        mn = 3.0 * d[-1]
    m[-1] = mn

    # Fritsch-Carlson monotonicity circle guard
    for k in range(n - 1):
        if d[k] == 0.0:
            m[k] = 0.0
            m[k + 1] = 0.0
        else:
            alpha = m[k] / d[k]
            beta = m[k + 1] / d[k]
            norm_sq = alpha * alpha + beta * beta
            if norm_sq > 9.0:
                tau = 3.0 / math.hypot(alpha, beta)
                m[k] = tau * alpha * d[k]
                m[k + 1] = tau * beta * d[k]

    return m


def _eval_smooth(points: Sequence[Tuple[int, int]], temp: float) -> float:
    if temp <= points[0][0]:
        return float(points[0][1])
    if temp >= points[-1][0]:
        return float(points[-1][1])

    tangents = _compute_pchip_tangents(points)
    for k in range(len(points) - 1):
        x0, y0 = points[k]
        x1, y1 = points[k + 1]
        if x0 <= temp <= x1:
            h = float(x1 - x0)
            if h <= 0.0:
                return float(y1)
            u = (temp - x0) / h
            one_minus_u = 1.0 - u
            h00 = (1.0 + 2.0 * u) * one_minus_u * one_minus_u
            h10 = u * one_minus_u * one_minus_u
            h01 = u * u * (3.0 - 2.0 * u)
            h11 = u * u * (u - 1.0)
            val = h00 * y0 + h10 * h * tangents[k] + h01 * y1 + h11 * h * tangents[k + 1]
            return max(0.0, min(100.0, val))
    return float(points[-1][1])


class FanCurve:
    """Smooth monotone cubic Hermite temperature (°C) -> fan speed (%) curve with 4 points."""

    MIN_TEMP = 0
    MAX_TEMP = 100
    MIN_SPEED = 0
    MAX_SPEED = 100
    POINT_COUNT = 4
    MIN_POINTS = 4
    MAX_POINTS = 4

    def __init__(self, points: Optional[Sequence[Tuple[int, int]]] = None) -> None:
        raw = list(points) if points else list(DEFAULT_CURVES["balanced"])
        cleaned: List[Tuple[int, int]] = []
        for t, s in raw:
            tc = max(self.MIN_TEMP, min(self.MAX_TEMP, int(round(t))))
            sc = max(self.MIN_SPEED, min(self.MAX_SPEED, int(round(s))))
            cleaned.append((tc, sc))
        cleaned.sort(key=lambda p: p[0])

        deduped: List[Tuple[int, int]] = []
        for tc, sc in cleaned:
            if deduped and tc <= deduped[-1][0]:
                deduped[-1] = (deduped[-1][0], sc)
            else:
                deduped.append((tc, sc))

        if len(deduped) < 2:
            deduped = list(DEFAULT_CURVES["balanced"])

        if len(deduped) != self.POINT_COUNT:
            t_start = deduped[0][0]
            t_end = deduped[-1][0]
            if t_end - t_start < self.POINT_COUNT - 1:
                t_start = self.MIN_TEMP + 10
                t_end = self.MAX_TEMP - 5
            resampled: List[Tuple[int, int]] = []
            for i in range(self.POINT_COUNT):
                t_val = round(t_start + (t_end - t_start) * i / (self.POINT_COUNT - 1))
                if resampled and t_val <= resampled[-1][0]:
                    t_val = min(self.MAX_TEMP, resampled[-1][0] + 1)
                s_val = _eval_points(deduped, t_val)
                resampled.append((t_val, s_val))
            deduped = resampled

        # Always pin start to MIN_TEMP and end to MAX_TEMP
        deduped[0] = (self.MIN_TEMP, deduped[0][1])
        deduped[-1] = (self.MAX_TEMP, deduped[-1][1])
        for i in range(1, len(deduped) - 1):
            min_t = deduped[i - 1][0] + 2
            max_t = self.MAX_TEMP - 2 * (len(deduped) - 1 - i)
            t_clamped = max(min_t, min(max_t, deduped[i][0]))
            deduped[i] = (t_clamped, deduped[i][1])

        self.points: List[Tuple[int, int]] = deduped

    def evaluate_float(self, temp: float) -> float:
        val = _eval_smooth(self.points, temp)
        return max(float(self.MIN_SPEED), min(float(self.MAX_SPEED), val))

    def evaluate(self, temp: float) -> int:
        return max(self.MIN_SPEED, min(self.MAX_SPEED, int(round(self.evaluate_float(temp)))))

    def cubic_bezier_segments(
        self,
    ) -> List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]]:
        """Return cubic Bézier (p0, c1, c2, p3) tuples in (temp, speed) data coordinates."""
        pts = self.points
        if len(pts) < 2:
            return []
        tangents = _compute_pchip_tangents(pts)
        segments: List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]] = []
        for k in range(len(pts) - 1):
            x0, y0 = float(pts[k][0]), float(pts[k][1])
            x1, y1 = float(pts[k + 1][0]), float(pts[k + 1][1])
            h = x1 - x0
            p0 = (x0, y0)
            c1 = (x0 + h / 3.0, y0 + h * tangents[k] / 3.0)
            c2 = (x1 - h / 3.0, y1 - h * tangents[k + 1] / 3.0)
            p3 = (x1, y1)
            segments.append((p0, c1, c2, p3))
        return segments

    def to_string(self) -> str:
        return ",".join(f"{t}:{s}" for t, s in self.points)

    @classmethod
    def from_string(
        cls,
        s: str,
        fallback: Sequence[Tuple[int, int]] = DEFAULT_CURVES["balanced"],
    ) -> "FanCurve":
        if not s or not isinstance(s, str):
            return cls(fallback)
        parsed: List[Tuple[int, int]] = []
        try:
            for item in s.split(","):
                item = item.strip()
                if not item or ":" not in item:
                    continue
                t_str, s_str = item.split(":", 1)
                parsed.append((int(t_str.strip()), int(s_str.strip())))
        except ValueError:
            return cls(fallback)
        if len(parsed) < 2:
            return cls(fallback)
        return cls(parsed)


class HysteresisFilter:
    """Asymmetric hysteresis filter: reacts immediately on temp rise, delays drop."""

    def __init__(self) -> None:
        self._last_eval_temp: Optional[float] = None
        self._last_speed: Optional[int] = None

    def reset(self) -> None:
        self._last_eval_temp = None
        self._last_speed = None

    def compute(
        self,
        curve: FanCurve,
        temp: Optional[int],
        hysteresis_c: int,
        force: bool = False,
    ) -> Optional[int]:
        if temp is None:
            return None

        hyst = max(0, int(hysteresis_c))
        if (
            force
            or self._last_eval_temp is None
            or self._last_speed is None
            or temp > self._last_eval_temp
            or (self._last_eval_temp - temp) >= hyst
        ):
            self._last_eval_temp = float(temp)
            self._last_speed = curve.evaluate(float(temp))

        return self._last_speed
