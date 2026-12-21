"""Model-derived characteristic points within the observed x range."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FeaturePoint:
    name: str
    x: float
    y: float


def model_features(result, x_min, x_max):
    """返回模型特征说明及位于已观测范围内的标记点。

    x 的单位与输入相同。区间外的理论特征不会作为采样点绘制。
    """
    p = result.parameter_values
    origin = result.origin
    points, descriptions = [], []

    def point(name, relative_x):
        # 将拟合模型中的相对横坐标 t 还原到原始 x。
        x = origin + relative_x
        if math.isfinite(x) and x_min <= x <= x_max:
            y = float(result.predict(x))
            points.append(FeaturePoint(name, x, y))
            descriptions.append(f"{name}: x={x:.5g}")
        elif math.isfinite(x):
            descriptions.append(f"{name}: x={x:.5g} (outside data range)")

    if result.model == "linear":
        descriptions.append(f"Slope: {p['m']:.6g}")
    elif result.model == "quadratic" and p["a"] != 0:
        point("Vertex", (-0.5*p["b"])/p["a"])
    elif result.model == "exponential_decay":
        if p["A"] != 0:
            descriptions.append(f"Time constant: {p['tau']:.5g}")
            point("1/e amplitude", p["tau"])
            point("Half amplitude", p["tau"]*math.log(2))
    elif result.model == "exponential_growth":
        if p["A"] != 0:
            point("Double amplitude", p["tau"]*math.log(2))
    elif result.model == "gaussian":
        if p["A"] != 0:
            point("Peak" if p["A"] > 0 else "Trough", p["mu"])
            descriptions.append(f"FWHM: {2*math.sqrt(2*math.log(2))*p['sigma']:.5g}")
    elif result.model == "sine":
        if p["A"] != 0:
            period = 2*math.pi/p["omega"]
            if not math.isfinite(period) or period <= 0:
                return ["Period outside numerical range"], []
            descriptions.append(f"Period: {period:.5g}")
            # 在当前范围内最多标记第一个最大值和最小值，避免图表拥挤。
            for name, phase in [
                ("Maximum", math.pi/2 if p["A"] > 0 else -math.pi/2),
                ("Minimum", -math.pi/2 if p["A"] > 0 else math.pi/2),
            ]:
                first = (phase-p["phi"])/p["omega"]
                cycles = (x_min-origin-first)/period
                if math.isfinite(cycles):
                    point(name, first+math.ceil(cycles)*period)
    return descriptions, points
