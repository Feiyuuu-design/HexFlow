"""Selectable mathematical models and unweighted least-squares fitting."""
from dataclasses import dataclass
from collections.abc import Callable
import warnings

import numpy as np
from scipy.optimize import OptimizeWarning, curve_fit

from hexflow.fitting import FitDiagnostics, _paired_values, evaluate_predictions, fit_linear


@dataclass(frozen=True)
class ModelSpec:
    """描述模型的公式、参数顺序与计算方式。"""

    formula: str
    names: tuple[str, ...]
    function: Callable[..., np.ndarray]
    positive: tuple[int, ...] = ()


# 所有模型使用相对横坐标 t = x - origin。
# tau 是指数时间常数，omega 是角频率，sigma 是 Gaussian 宽度。
MODELS = {
    "linear": ModelSpec("m*t + c", ("m", "c"), lambda t, m, c: m*t + c),
    "quadratic": ModelSpec(
        "a*t^2 + b*t + c", ("a", "b", "c"),
        lambda t, a, b, c: a*t**2 + b*t + c,
    ),
    "exponential_decay": ModelSpec(
        "A*exp(-t/tau) + C", ("A", "tau", "C"),
        lambda t, A, tau, C: A*np.exp(-t/tau) + C, (1,),
    ),
    "exponential_growth": ModelSpec(
        "A*exp(t/tau) + C", ("A", "tau", "C"),
        lambda t, A, tau, C: A*np.exp(t/tau) + C, (1,),
    ),
    "gaussian": ModelSpec(
        "A*exp(-(t-mu)^2/(2*sigma^2)) + C", ("A", "mu", "sigma", "C"),
        lambda t, A, mu, sigma, C: A*np.exp(-0.5*((t-mu)/sigma)**2) + C, (2,),
    ),
    "sine": ModelSpec(
        "A*sin(omega*t + phi) + C", ("A", "omega", "phi", "C"),
        lambda t, A, omega, phi, C: A*np.sin(omega*t + phi) + C, (1,),
    ),
}


def _spec(model):
    # 将非法模型名称转化为清晰的错误信息。
    try:
        return MODELS[model]
    except KeyError as error:
        raise ValueError(f"Unknown model: {model}") from error


def _parameters(spec, parameters):
    # 校验参数个数，以及时间常数、宽度和角频率等物理约束。
    array = np.asarray(parameters, dtype=float)
    if array.shape != (len(spec.names),) or not np.all(np.isfinite(array)):
        raise ValueError(f"Expected finite parameters: {', '.join(spec.names)}")
    if any(array[i] <= 0 for i in spec.positive):
        raise ValueError("Time constant, width and angular frequency must be positive")
    return tuple(float(value) for value in array)


def _predict(spec, x, parameters, origin):
    # 不允许溢出或非法模型值悄悄变成有效读数。
    x = np.asarray(x, dtype=float)
    if not np.all(np.isfinite(x)) or not np.isfinite(origin):
        raise ValueError("x and origin must be finite")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            predicted = spec.function(x - origin, *parameters)
    except FloatingPointError as error:
        raise ValueError("Model prediction exceeds the supported numerical range") from error
    if not np.all(np.isfinite(predicted)):
        raise ValueError("Model prediction must be finite")
    return predicted


@dataclass(frozen=True)
class ModelFit:
    """一个可重复计算的模型，以及原始测量点的诊断结果。"""

    model: str
    parameters: tuple[float, ...]
    origin: float
    diagnostics: FitDiagnostics

    @property
    def parameter_values(self):
        # 用参数名称而不是数组下标展示物理意义。
        return dict(zip(_spec(self.model).names, self.parameters))

    @property
    def formula(self):
        return _spec(self.model).formula

    def predict(self, x):
        return _predict(_spec(self.model), x, self.parameters, self.origin)


def evaluate_model(model, x, y, parameters, uncertainty=None, *,
                   origin=0.0, threshold=1.0):
    """评价指定理论模型，不对用户输入的参数进行任何优化。"""
    spec = _spec(model)
    x, y = _paired_values(x, y)
    parameters = _parameters(spec, parameters)
    origin = float(origin)
    predicted = _predict(spec, x, parameters, origin)
    diagnostics = evaluate_predictions(y, predicted, uncertainty, threshold=threshold)
    return ModelFit(model, parameters, origin, diagnostics)


def _sine_guesses(t, y):
    """用多个候选频率寻找正弦拟合的合理初始值。"""
    # 用排序后的不同采样时间计算跨度，允许数据不等间隔。
    unique = np.unique(t)
    span = float(unique[-1] - unique[0])
    # 搜索范围只是经验性的初始化策略，不代表真实频率上限。
    max_cycles = min(100.0, (len(unique) - 1) / 2)
    frequencies = np.linspace(0.25, max_cycles, max(160, int(max_cycles*16)))
    candidates = []
    for cycles in frequencies:
        omega = 2*np.pi*cycles/span
        # 固定 omega 后，正弦可以写成 B*sin(omega*t) + D*cos(omega*t) + C。
        # 这三个系数可以先用线性最小二乘求出。
        design = np.column_stack((
            np.sin(omega*t), np.cos(omega*t), np.ones_like(t),
        ))
        coefficients, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
        if rank != 3:
            continue
        B, D, C = coefficients
        error = float(np.linalg.norm(y - design @ coefficients))
        A = np.hypot(B, D)
        phi = np.arctan2(D, B)
        candidates.append((error, (A, omega, phi, C)))

    # 取几个相互分离的频率候选，减少初值落入局部极小值的风险。
    guesses = []
    for _, guess in sorted(candidates, key=lambda item: item[0]):
        if all(abs(guess[1] - other[1]) > np.pi/span for other in guesses):
            guesses.append(guess)
        if len(guesses) == 3:
            break
    if not guesses:
        raise ValueError("Could not estimate an initial sine frequency")
    return guesses


def _initial_guesses(model, t, y):
    # 排序仅用于估计初值，拟合和残差仍使用原始数据顺序。
    order = np.argsort(t)
    t, y = t[order], y[order]
    span = float(t[-1] - t[0])
    if model in {"exponential_decay", "exponential_growth"}:
        # 尝试不同的时间常数，再由首尾读数估计 A 和 C。
        sign = -1 if model == "exponential_decay" else 1
        guesses = []
        for tau in (span/4, span, span*3):
            A = (y[-1] - y[0]) / np.expm1(sign*span/tau)
            C = y[0] - A
            guesses.append((A, tau, C))
        return guesses
    if model == "gaussian":
        # 从最大偏离基线的位置估计峰值（也支持负振幅的谷）。
        baseline = float((y[0] + y[-1])/2)
        index = int(np.argmax(np.abs(y - baseline)))
        A, mu = float(y[index] - baseline), float(t[index])
        return [(A, mu, span/divisor, baseline) for divisor in (3, 6, 12)]
    if model == "sine":
        return _sine_guesses(t, y)
    raise ValueError(f"No nonlinear initializer for {model}")


def fit_model(model, x, y, uncertainty=None, *, initial=None, threshold=1.0):
    """自动拟合选择的模型；误差棒仅用于诊断，不作为拟合权重。

    默认以最早的 x 为非线性/二次模型的原点，改善数值计算。
    initial（可选）依照 MODELS 的参数顺序给出，且使用相同原点。
    """
    spec = _spec(model)
    x, y = _paired_values(x, y)
    if model == "linear":
        if initial is not None:
            raise ValueError("Linear fitting does not use initial parameters")
        result = fit_linear(x, y, uncertainty, threshold=threshold)
        return ModelFit(model, (result.slope, result.intercept), 0.0, result.diagnostics)

    # 至少需要多于参数个数的不同横坐标：避免用极少采样声称确定模型。
    unique = np.unique(x)
    if len(unique) <= len(spec.names):
        raise ValueError(f"{model} requires more than {len(spec.names)} distinct x values")

    origin = float(unique[0])
    with np.errstate(over="ignore", invalid="ignore"):
        t = x - origin
    span = float(t.max())
    if not np.all(np.isfinite(t)) or not np.isfinite(span) or span <= 0:
        raise ValueError("x range is outside the supported numerical range")

    if model == "quadratic":
        if initial is not None:
            raise ValueError("Quadratic fitting does not use initial parameters")
        # 令 u=t/span，把数值范围缩放到 [0,1]，减少条件数问题。
        # 二次多项式虽然不是直线，却对系数 a,b,c 仍然是线性的。
        u = t/span
        design = np.column_stack((u**2, u, np.ones_like(u)))
        coefficients, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
        if rank != 3:
            raise ValueError("Quadratic fit is numerically underdetermined")
        a, b, c = coefficients
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            try:
                parameters = (a/span/span, b/span, c)
            except FloatingPointError as error:
                raise ValueError("Quadratic coefficients exceed numerical range") from error
        return evaluate_model(model, x, y, parameters, uncertainty,
                              origin=origin, threshold=threshold)

    if np.all(y == y[0]):
        raise ValueError("Constant data do not identify nonlinear model parameters")

    # 物理上必须为正的参数通过优化器边界约束。
    lower = np.full(len(spec.names), -np.inf)
    upper = np.full(len(spec.names), np.inf)
    for index in spec.positive:
        lower[index] = np.finfo(float).tiny
    if model.startswith("exponential_"):
        # 自动拟合限制过短的时间常数，避免极端指数溢出。
        # 直接评价给定理论模型时没有此自动拟合限制。
        lower[1] = max(span/100, np.finfo(float).tiny)
    elif model == "sine":
        # 正振幅约定避免等价的负振幅/相位表示。
        lower[0] = 0.0

    if initial is not None:
        guess = list(_parameters(spec, initial))
        if model == "sine" and guess[0] < 0:
            guess[0] = -guess[0]
            guess[2] += np.pi
        if np.any(np.asarray(guess) <= lower):
            raise ValueError("Initial parameters must lie inside fitting bounds")
        guesses = [guess]
    else:
        guesses = _initial_guesses(model, t, y)

    best = None
    for guess in guesses:
        # 优化器从初值出发迭代最小化平方残差，并限制迭代次数。
        # 若一组初值不收敛，尝试其他候选；不返回无效参数。
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", OptimizeWarning)
                with np.errstate(over="raise", invalid="raise", divide="raise"):
                    parameters, _ = curve_fit(
                        spec.function, t, y, p0=guess, bounds=(lower, upper),
                        max_nfev=3000,
                    )
            parameters = _parameters(spec, parameters)
            # 相位规范化到 [-pi, pi)，便于比较不同拟合结果。
            if model == "sine":
                A, omega, phi, C = parameters
                parameters = (A, omega, (phi + np.pi) % (2*np.pi) - np.pi, C)
            predicted = _predict(spec, x, parameters, origin)
            error = evaluate_predictions(y, predicted).rmse
        except (RuntimeError, ValueError, FloatingPointError,
                OptimizeWarning, np.linalg.LinAlgError):
            continue
        if best is None or error < best[0]:
            best = (error, parameters)

    if best is None:
        raise ValueError(f"{model} fit did not converge; try different initial parameters or data")

    # 最后才按用户的误差棒计算范围外的测量点，不改变最佳解。
    return evaluate_model(model, x, y, best[1], uncertainty,
                          origin=origin, threshold=threshold)
