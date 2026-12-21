"""Verify configurable models on synthetic measurements."""
import numpy as np
import pytest

from hexflow.models import MODELS, evaluate_model, fit_model


@pytest.mark.parametrize("model,params,span", [
    ("linear", (2, -1), 6),
    ("quadratic", (0.5, -2, 3), 5),
    ("exponential_decay", (5, 2, 0.3), 10),
    ("exponential_growth", (0.5, 3, 1), 6),
    ("gaussian", (4, 3, 0.7, 0.2), 6),
    ("gaussian", (-4, 3, 0.7, 5), 6),
    ("sine", (2, 2*np.pi/3, 0.4, 1), 12),
])
def test_recovers_known_parameters(model, params, span):
    # 测试参数真实已知的模拟数据，而非只检查程序能运行。
    x = np.linspace(0, span, 81)
    y = MODELS[model].function(x, *params)
    result = fit_model(model, x, y, uncertainty=0.05)
    assert result.parameters == pytest.approx(params, abs=1e-5)
    assert result.diagnostics.r_squared == pytest.approx(1)
    assert result.diagnostics.rmse < 1e-6
    assert not result.diagnostics.outside_error.any()
    assert result.predict(x) == pytest.approx(y, abs=1e-6)


def test_irregular_sine_with_duplicate_and_unsorted_times():
    # 实际串口接收时间不一定均匀，甚至可能重复。
    rng = np.random.default_rng(21)
    t = np.sort(rng.uniform(0, 14, 100))
    t -= t[0]
    t[12] = t[11]
    rng.shuffle(t)
    x = t + 100
    y = 1.5*np.sin(2.4*t - 0.6) + 3
    fit = fit_model("sine", x, y)
    assert fit.origin == pytest.approx(100)
    assert fit.parameters == pytest.approx((1.5, 2.4, -0.6, 3), abs=1e-5)
    assert fit.diagnostics.residuals == pytest.approx(np.zeros_like(y), abs=1e-6)


def test_reference_model_flags_original_sample_index():
    # 给定理论指数函数不应自动改变参数。
    x = np.linspace(10, 18, 30)
    params = (5, 2, 0.3)
    y = MODELS["exponential_decay"].function(x-10, *params)
    y[7] += 0.4
    result = evaluate_model("exponential_decay", x, y, params, 0.1, origin=10)
    assert result.parameters == params
    assert np.flatnonzero(result.diagnostics.outside_error).tolist() == [7]
    assert result.diagnostics.residuals[7] == pytest.approx(0.4)
    assert result.predict([10, 12]) == pytest.approx([5.3, 5/np.e + 0.3])


@pytest.mark.parametrize("model,params,span", [
    ("exponential_decay", (5, 2, 0.3), 10),
    ("exponential_growth", (0.5, 3, 1), 6),
    ("gaussian", (4, 3, 0.7, 0.2), 6),
    ("sine", (2, 2*np.pi/3, 0.4, 1), 12),
])
def test_noisy_data_marks_deviation(model, params, span):
    t = np.linspace(0, span, 121)
    y = MODELS[model].function(t, *params)
    y += np.random.default_rng(42).normal(0, 0.005, t.size)
    y[60] += 0.2
    fit = fit_model(model, t, y, 0.05)
    assert fit.diagnostics.r_squared > 0.98
    assert fit.diagnostics.outside_error[60]
    assert np.count_nonzero(fit.diagnostics.outside_error) <= 3
    # 调整误差棒不应该改变拟合参数。
    fit2 = fit_model(model, t, y, 0.5)
    assert fit2.parameters == pytest.approx(fit.parameters)


def test_explicit_initial_parameters():
    t = np.linspace(0, 10, 51)
    y = 5*np.exp(-t/2) + 0.3
    fit = fit_model("exponential_decay", t, y, initial=[4, 1.5, 0.1])
    assert fit.parameter_values == pytest.approx({"A": 5, "tau": 2, "C": 0.3})


def test_quadratic_shifted_origin():
    x = np.linspace(1000, 1006, 21)
    t = x - 1000
    y = 0.5*t**2 - 2*t + 3
    fit = fit_model("quadratic", x, y)
    assert fit.origin == 1000
    assert fit.parameters == pytest.approx((0.5, -2, 3))
    assert fit.predict([1007]) == pytest.approx([13.5])


@pytest.mark.parametrize("model,params", [
    ("exponential_decay", (1, 0, 2)),
    ("exponential_growth", (1, -1, 2)),
    ("gaussian", (2, 0, -1, 3)),
    ("sine", (1, 0, 0, 1)),
    ("quadratic", (1, 2)),
    ("linear", (float("nan"), 0)),
    ("unknown", (1, 2)),
])
def test_invalid_reference_parameters(model, params):
    with pytest.raises(ValueError):
        evaluate_model(model, [1, 2, 3], [1, 2, 3], params)


@pytest.mark.parametrize("model", [
    "quadratic", "gaussian", "sine", "exponential_decay", "exponential_growth",
])
def test_insufficient_distinct_x(model):
    with pytest.raises(ValueError, match="distinct"):
        fit_model(model, [0, 0, 1, 1, 1, 1], [1, 2, 3, 4, 5, 6])


def test_constant_data_not_identifiable():
    with pytest.raises(ValueError, match="Constant"):
        fit_model("gaussian", range(6), [1]*6)


def test_invalid_initial_parameters():
    with pytest.raises(ValueError, match="positive"):
        fit_model("exponential_decay", range(6), [6, 5, 4, 3, 2, 1],
                  initial=[5, -1, 0])


def test_optimizer_failure_is_clear(monkeypatch):
    import hexflow.models

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic convergence failure")

    monkeypatch.setattr(hexflow.models, "curve_fit", fail)
    with pytest.raises(ValueError, match="did not converge"):
        fit_model("exponential_decay", range(6), [6, 5, 4, 3, 2, 1])


def test_reference_prediction_overflow():
    with pytest.raises(ValueError, match="numerical range"):
        evaluate_model("exponential_growth", [0, 1000], [1, 2], (1, 1, 0))
