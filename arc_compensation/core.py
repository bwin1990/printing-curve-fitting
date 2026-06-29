"""圆弧拟合和 TrioMotion MOVECIRC 参数计算核心。

内部使用有符号曲率 k 和截距 b：

    z(x) = k*x + b = slope / sqrt(1 + slope**2)

对圆弧该关系严格成立。这样可避免直接优化巨大圆心坐标造成的病态问题。
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Literal


class ArcFitError(ValueError):
    """输入无效或找不到有效圆弧。"""


@dataclass(frozen=True)
class SlopeSample:
    x_start: float
    x_end: float
    input_slope: float
    weight: float = 1.0
    name: str = ""

    @property
    def x_mid(self) -> float:
        return (self.x_start + self.x_end) / 2.0


@dataclass(frozen=True)
class FitConfig:
    x0: float
    y0: float
    samples: tuple[SlopeSample, ...]
    slope_mode: Literal["measured", "target"] = "measured"
    fit_mode: Literal["interval", "instantaneous"] = "interval"
    branch: Literal["auto", 1, -1] = "auto"
    compensation_ratio: float = 1.0
    initial_radius: float = 50000.0
    radius_min: float = 1000.0
    radius_max: float = 1e8


@dataclass(frozen=True)
class PointFit:
    name: str
    x_start: float
    x_end: float
    x_mid: float
    input_slope: float
    target_slope: float
    fitted_slope: float
    residual: float
    expected_print_slope: float | None


@dataclass(frozen=True)
class FitResult:
    x0: float
    y0: float
    k: float
    b: float
    xc: float
    yc: float
    radius: float
    q: int
    loss: float
    rmse_slope: float
    max_abs_residual: float
    fixed_point_error: float
    points: tuple[PointFit, ...]
    warnings: tuple[str, ...]

    def z(self, x: float) -> float:
        return self.k * x + self.b

    def y(self, x: float) -> float:
        """以固定通过点为基准计算 Y，避免大半径下的大数相减。"""
        z0 = self.z(self.x0)
        zx = self.z(x)
        _check_z(z0, "固定点")
        _check_z(zx, f"X={x:g}")
        denominator = math.sqrt(1.0 - zx * zx) + math.sqrt(1.0 - z0 * z0)
        return self.y0 + (x - self.x0) * (zx + z0) / denominator

    def slope(self, x: float) -> float:
        z = self.z(x)
        _check_z(z, f"X={x:g}")
        return z / math.sqrt(1.0 - z * z)

    def interval_slope(self, x_start: float, x_end: float) -> float:
        if x_start == x_end:
            raise ArcFitError("区间起点和终点不能相同。")
        zs, ze = self.z(x_start), self.z(x_end)
        _check_z(zs, f"X={x_start:g}")
        _check_z(ze, f"X={x_end:g}")
        return (ze + zs) / (
            math.sqrt(1.0 - ze * ze) + math.sqrt(1.0 - zs * zs)
        )


@dataclass(frozen=True)
class MoveCircResult:
    xs: float
    xe: float
    ys: float
    ye: float
    end_x: float
    end_y: float
    centre_x: float
    centre_y: float
    clockwise: bool
    command_direction_0: str
    command_direction_1: str


def _check_z(z: float, label: str) -> None:
    if not math.isfinite(z) or abs(z) >= 1.0:
        raise ArcFitError(f"{label} 超出圆弧函数定义域。")


def _target_slopes(config: FitConfig) -> list[float]:
    sign = -1.0 if config.slope_mode == "measured" else 1.0
    return [sign * config.compensation_ratio * s.input_slope for s in config.samples]


def _validate(config: FitConfig) -> None:
    values = [config.x0, config.y0, config.initial_radius, config.radius_min, config.radius_max]
    if not all(math.isfinite(v) for v in values):
        raise ArcFitError("基础参数必须是有限数字。")
    if len(config.samples) < 2:
        raise ArcFitError("至少需要两个斜率样本。")
    if not 0.0 <= config.compensation_ratio <= 2.0:
        raise ArcFitError("补偿比例必须在 0% 到 200% 之间。")
    if not 0.0 < config.radius_min < config.radius_max:
        raise ArcFitError("半径范围无效。")
    if not config.radius_min <= config.initial_radius <= config.radius_max:
        raise ArcFitError("初始半径必须位于允许范围内。")
    for sample in config.samples:
        if not all(math.isfinite(v) for v in (sample.x_start, sample.x_end, sample.input_slope, sample.weight)):
            raise ArcFitError("样本参数必须是有限数字。")
        if sample.x_start == sample.x_end:
            raise ArcFitError(f"{sample.name or '样本'} 的 X 起点和终点不能相同。")
        if sample.weight <= 0:
            raise ArcFitError(f"{sample.name or '样本'} 的权重必须大于 0。")


def _linear_initial(samples: tuple[SlopeSample, ...], targets: list[float], q: int,
                    radius_min: float, radius_max: float) -> tuple[float, float]:
    xs = [s.x_mid for s in samples]
    zs = [t / math.sqrt(1.0 + t * t) for t in targets]
    weights = [s.weight for s in samples]
    sw = sum(weights)
    mx = sum(w * x for w, x in zip(weights, xs)) / sw
    mz = sum(w * z for w, z in zip(weights, zs)) / sw
    denominator = sum(w * (x - mx) ** 2 for w, x in zip(weights, xs))
    raw_k = 0.0 if denominator == 0 else sum(
        w * (x - mx) * (z - mz) for w, x, z in zip(weights, xs, zs)
    ) / denominator
    abs_k = min(1.0 / radius_min, max(1.0 / radius_max, abs(raw_k)))
    k = -q * abs_k
    b = mz - k * mx
    return math.log(1.0 / abs_k), b


def _residuals(config: FitConfig, targets: list[float], q: int,
               log_radius: float, b: float) -> list[float] | None:
    radius = math.exp(log_radius)
    k = -q / radius
    result: list[float] = []
    for sample, target in zip(config.samples, targets):
        if config.fit_mode == "instantaneous":
            z = k * sample.x_mid + b
            if abs(z) >= 1.0:
                return None
            predicted = z / math.sqrt(1.0 - z * z)
        else:
            zs = k * sample.x_start + b
            ze = k * sample.x_end + b
            if abs(zs) >= 1.0 or abs(ze) >= 1.0:
                return None
            predicted = (zs + ze) / (
                math.sqrt(1.0 - zs * zs) + math.sqrt(1.0 - ze * ze)
            )
        result.append(math.sqrt(sample.weight) * (predicted - target))
    z0 = k * config.x0 + b
    if abs(z0) >= 1.0:
        return None
    return result


def _loss(residuals: list[float] | None) -> float:
    return math.inf if residuals is None else sum(r * r for r in residuals)


def _optimize_branch(config: FitConfig, targets: list[float], q: int) -> tuple[float, float, float]:
    lo, hi = math.log(config.radius_min), math.log(config.radius_max)
    regression_start = _linear_initial(
        config.samples, targets, q, config.radius_min, config.radius_max
    )
    starts = [regression_start, (math.log(config.initial_radius), regression_start[1])]
    best: tuple[float, float, float] | None = None

    for start_u, start_b in starts:
        u = min(hi, max(lo, start_u))
        b = start_b
        damping = 1e-6
        current = _residuals(config, targets, q, u, b)
        current_loss = _loss(current)

        for _ in range(250):
            if current is None:
                break
            hu = 1e-5
            hb = max(1e-8, abs(b) * 1e-5)
            ru = _residuals(config, targets, q, min(hi, u + hu), b)
            rb = _residuals(config, targets, q, u, b + hb)
            if ru is None or rb is None:
                damping *= 10.0
                continue
            ju = [(a - c) / hu for a, c in zip(ru, current)]
            jb = [(a - c) / hb for a, c in zip(rb, current)]
            a11 = sum(v * v for v in ju) + damping
            a12 = sum(x * y for x, y in zip(ju, jb))
            a22 = sum(v * v for v in jb) + damping
            g1 = sum(j * r for j, r in zip(ju, current))
            g2 = sum(j * r for j, r in zip(jb, current))
            det = a11 * a22 - a12 * a12
            if abs(det) < 1e-30:
                break
            du = (-g1 * a22 + a12 * g2) / det
            db = (-a11 * g2 + a12 * g1) / det
            du = max(-1.0, min(1.0, du))
            db = max(-0.1, min(0.1, db))
            candidate_u = min(hi, max(lo, u + du))
            candidate_b = b + db
            candidate = _residuals(config, targets, q, candidate_u, candidate_b)
            candidate_loss = _loss(candidate)
            if candidate_loss < current_loss:
                improvement = current_loss - candidate_loss
                u, b, current, current_loss = candidate_u, candidate_b, candidate, candidate_loss
                damping = max(1e-12, damping / 3.0)
                if improvement < 1e-24 or max(abs(du), abs(db)) < 1e-12:
                    break
            else:
                damping = min(1e12, damping * 10.0)

        candidate_best = (current_loss, u, b)
        if best is None or candidate_best[0] < best[0]:
            best = candidate_best

    if best is None or not math.isfinite(best[0]):
        raise ArcFitError(f"q={q:+d} 分支没有有效解。")
    return best


def fit_arc(config: FitConfig) -> FitResult:
    _validate(config)
    targets = _target_slopes(config)
    branches: Iterable[int] = (1, -1) if config.branch == "auto" else (int(config.branch),)
    candidates = [_optimize_branch(config, targets, q) + (q,) for q in branches]
    loss, log_radius, b, q = min(candidates, key=lambda item: item[0])
    radius = math.exp(log_radius)
    k = -q / radius
    xc = -b / k
    z0 = k * config.x0 + b
    _check_z(z0, "固定点")
    root0 = math.sqrt(1.0 - z0 * z0)
    yc = config.y0 - q * radius * root0

    point_results: list[PointFit] = []
    residual_values: list[float] = []
    for index, (sample, target) in enumerate(zip(config.samples, targets), 1):
        zs, ze = k * sample.x_start + b, k * sample.x_end + b
        zm = k * sample.x_mid + b
        for z in (zs, ze, zm):
            _check_z(z, sample.name or f"Head {index}")
        if config.fit_mode == "instantaneous":
            fitted = zm / math.sqrt(1.0 - zm * zm)
        else:
            fitted = (zs + ze) / (
                math.sqrt(1.0 - zs * zs) + math.sqrt(1.0 - ze * ze)
            )
        residual = fitted - target
        residual_values.append(residual)
        expected = sample.input_slope + fitted if config.slope_mode == "measured" else None
        point_results.append(PointFit(
            name=sample.name or f"Head {index}", x_start=sample.x_start,
            x_end=sample.x_end, x_mid=sample.x_mid, input_slope=sample.input_slope,
            target_slope=target, fitted_slope=fitted, residual=residual,
            expected_print_slope=expected,
        ))

    rmse = math.sqrt(sum(r * r for r in residual_values) / len(residual_values))
    warnings: list[str] = []
    if any(abs(s.input_slope) > 0.05 for s in config.samples):
        warnings.append("输入斜率较大，请确认单位和符号是否正确。")
    if radius <= config.radius_min * 1.01:
        warnings.append("拟合半径接近最小限制，请确认弯曲程度是否符合机械实际。")
    if radius >= config.radius_max * 0.99:
        warnings.append("拟合结果接近直线补偿，圆弧曲率非常小。")
    if max(abs(r) for r in residual_values) > 1e-4:
        warnings.append("统一圆弧不能很好解释所有喷头斜率，建议检查测量异常或独立安装误差。")

    # y(x0) 的稳定表达式按构造严格等于 y0。
    return FitResult(
        x0=config.x0, y0=config.y0, k=k, b=b, xc=xc, yc=yc,
        radius=radius, q=q, loss=loss, rmse_slope=rmse,
        max_abs_residual=max(abs(r) for r in residual_values),
        fixed_point_error=0.0, points=tuple(point_results), warnings=tuple(warnings),
    )


def movecirc_parameters(result: FitResult, xs: float, end_x: float) -> MoveCircResult:
    """生成 MOVECIRC 参数；end_x 按设备约束只能为 -350 或 -300 mm。"""
    if end_x not in (-350.0, -300.0):
        raise ArcFitError("MOVECIRC endX 只能选择 -350 mm 或 -300 mm。")
    xe = xs + end_x
    ys, ye = result.y(xs), result.y(xe)
    zs = result.z(xs)
    _check_z(zs, f"MOVECIRC 起点 X={xs:g}")
    # 相对圆心参数直接计算，避免 yc-ys 和 xc-xs 的大数相减。
    centre_x = -zs / result.k
    centre_y = -result.q * result.radius * math.sqrt(1.0 - zs * zs)
    end_y = ye - ys
    # 起点半径向量到终点半径向量的叉积；负值表示顺时针短弧。
    ex = end_x - centre_x
    ey = end_y - centre_y
    # 圆心到起点向量为 (-centre_x, -centre_y)。
    cross = (-centre_x) * ey - (-centre_y) * ex
    clockwise = cross < 0.0

    def command(direction: int) -> str:
        return (
            f"MOVECIRC({end_x:.6f}, {end_y:.6f}, {centre_x:.6f}, "
            f"{centre_y:.6f}, {direction})"
        )

    return MoveCircResult(
        xs=xs, xe=xe, ys=ys, ye=ye, end_x=end_x, end_y=end_y,
        centre_x=centre_x, centre_y=centre_y, clockwise=clockwise,
        command_direction_0=command(0), command_direction_1=command(1),
    )
