"""Model fitting and diagnostic metrics, independent of the desktop GUI."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FitDiagnostics:
    """保存预测值、残差及评价指标；不修改或删除原始测量点。"""

    predicted: np.ndarray
    residuals: np.ndarray
    r_squared: float | None
    rmse: float
    outside_error: np.ndarray | None
    threshold: float


@dataclass(frozen=True)
class LinearFit:
    """直线模型 y = slope * x + intercept 及其诊断信息。"""

    slope: float
    intercept: float
    diagnostics: FitDiagnostics

    def predict(self, x):
        # 使用同一条直线计算任意横坐标上的预测值。
        return self.slope * np.asarray(x, dtype=float) + self.intercept


def _vector(values, name):
    # 拒绝多维、空数组或非法数字，避免计算出误导性的结果。
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or array.size == 0:
        raise ValueError(f"{name} must be a nonempty one-dimensional array")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values")
    return array


def _paired_values(x, y):
    # 每个横坐标必须对应一项实际测量值。
    x = _vector(x, "x")
    y = _vector(y, "y")
    if x.shape != y.shape:
        raise ValueError("x and y must have the same length")
    return x, y


def evaluate_predictions(y, predicted, uncertainty=None, *, threshold=1.0):
    """评价任意模型的预测值，支持统一误差或逐点误差。

    R² 可能为负；当测量值全部相同时不定义 R²。
    uncertainty 是用户提供的正数半宽，不自动视为统计标准差。
    """
    y, predicted = _paired_values(y, predicted)
    threshold = float(threshold)
    if not np.isfinite(threshold) or threshold <= 0:
        raise ValueError("threshold must be finite and positive")

    # residual = 测量值 - 预测值；保留正负方向。
    # 对极端浮点数导致的溢出明确报错，而不是给出无穷的指标。
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            residuals = y - predicted
            rmse = float(np.sqrt(np.mean(residuals ** 2)))

            # SST 表示原始数据围绕平均值的总平方偏差。
            # SSE 表示模型预测误差的总平方偏差。
            r_squared = None
            if not np.all(y == y[0]):
                sse = np.sum(residuals ** 2)
                sst = np.sum((y - y.mean()) ** 2)
                if sst == 0:
                    raise ValueError("Variation is too small for numerical evaluation")
                r_squared = float(1 - sse / sst)
    except FloatingPointError as error:
        raise ValueError("Values are outside the supported numerical range") from error

    outside_error = None
    if uncertainty is not None:
        # 标量误差可广播给所有数据点；数组误差则逐项对应。
        errors = np.asarray(uncertainty, dtype=float)
        if errors.ndim != 0 and errors.shape != y.shape:
            raise ValueError("uncertainty must be a scalar or match y")
        if not np.all(np.isfinite(errors)) or np.any(errors <= 0):
            raise ValueError("uncertainty must contain finite positive values")

        # 不确定度范围外的点只作标记，不参与自动剔除。
        # 对接近边界的浮点舍入误差留出很小的相对容差。
        with np.errstate(over="ignore", divide="ignore"):
            relative = np.abs(residuals) / errors
        outside_error = (relative > threshold) & ~np.isclose(
            relative, threshold, rtol=1e-12, atol=0
        )

    return FitDiagnostics(
        predicted=predicted.copy(),
        residuals=residuals,
        r_squared=r_squared,
        rmse=rmse,
        outside_error=outside_error,
        threshold=threshold,
    )


def evaluate_linear(x, y, slope, intercept, uncertainty=None, *, threshold=1.0):
    """评价用户指定的理论直线，不重新优化斜率或截距。"""
    x, y = _paired_values(x, y)
    slope, intercept = float(slope), float(intercept)
    if not np.isfinite(slope) or not np.isfinite(intercept):
        raise ValueError("slope and intercept must be finite")

    try:
        with np.errstate(over="raise", invalid="raise"):
            predicted = slope * x + intercept
    except FloatingPointError as error:
        raise ValueError("Model prediction exceeds the supported numerical range") from error

    diagnostics = evaluate_predictions(y, predicted, uncertainty, threshold=threshold)
    return LinearFit(slope, intercept, diagnostics)


def fit_linear(x, y, uncertainty=None, *, threshold=1.0):
    """无权重最小二乘拟合直线；不确定度只用于偏离标记。"""
    x, y = _paired_values(x, y)
    if len(x) < 2 or np.all(x == x[0]):
        raise ValueError("Linear fitting requires at least two distinct x values")

    # 线性最小二乘的解析解：先将 x 和 y 相对于均值中心化。
    # slope = sum((x-x_mean)*(y-y_mean)) / sum((x-x_mean)^2)
    # intercept = y_mean - slope*x_mean
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            x_mean, y_mean = x.mean(), y.mean()
            dx, dy = x - x_mean, y - y_mean
            denominator = np.sum(dx ** 2)
            if denominator == 0:
                raise ValueError("x variation is too small for numerical fitting")
            slope = float(np.sum(dx * dy) / denominator)
            intercept = float(y_mean - slope * x_mean)
    except FloatingPointError as error:
        raise ValueError("Values are outside the supported numerical range") from error

    # 自动拟合和参考模型共用同一套评价函数。
    return evaluate_linear(x, y, slope, intercept, uncertainty, threshold=threshold)
