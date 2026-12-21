"""Hardware-free tests for the model-fitting engine."""
import numpy as np
import pytest

from hexflow.fitting import evaluate_linear, evaluate_predictions, fit_linear


def test_perfect_reference():
    result = evaluate_linear([1, 2, 3], [1, 2, 3], 1, 0, 0.25)
    assert result.diagnostics.r_squared == 1
    assert result.diagnostics.rmse == 0
    assert not result.diagnostics.outside_error.any()


def test_fixed_model_flags_fourth_point():
    # 理论直线不能为迁就新数据而自动修改参数。
    result = evaluate_linear([1, 2, 3, 4], [1, 2, 3, 5], 1, 0, 0.5)
    metrics = result.diagnostics
    assert result.slope == 1
    assert result.intercept == 0
    assert metrics.r_squared == pytest.approx(31 / 35)
    assert metrics.rmse == pytest.approx(0.5)
    assert metrics.residuals.tolist() == [0, 0, 0, 1]
    assert metrics.outside_error.tolist() == [False, False, False, True]


def test_automatic_fit_keeps_all_points():
    # 自动拟合使用全部测量点，包括偏离理论模型的第四点。
    result = fit_linear([1, 2, 3, 4], [1, 2, 3, 5], 0.5)
    assert result.slope == pytest.approx(1.3)
    assert result.intercept == pytest.approx(-0.5)
    assert result.diagnostics.r_squared == pytest.approx(169 / 175)
    assert result.diagnostics.rmse == pytest.approx(np.sqrt(0.075))
    assert not result.diagnostics.outside_error.any()
    assert result.predict([5, 6]).tolist() == pytest.approx([6, 7.3])


def test_threshold_and_individual_uncertainties():
    # 每个数据点的误差可以不同；等于边界的点不是范围外。
    result = evaluate_predictions([2, 2, 3], [1, 1, 1], [0.5, 1, 1])
    assert result.outside_error.tolist() == [True, False, True]
    wider = evaluate_predictions([2, 2, 3], [1, 1, 1], [0.5, 1, 1], threshold=2)
    assert wider.outside_error.tolist() == [False, False, False]
    rounded = evaluate_predictions([1.1], [1], 0.1)
    assert not rounded.outside_error.any()


def test_missing_uncertainty_and_constant_y():
    # 未填写误差不能自动标记；常量数据没有可定义的 R²。
    result = fit_linear([0, 1, 2], [4, 4, 4])
    assert result.slope == 0
    assert result.intercept == 4
    assert result.diagnostics.r_squared is None
    assert result.diagnostics.rmse == 0
    assert result.diagnostics.outside_error is None


def test_negative_r_squared_is_retained():
    # 很差的理论模型可能有负 R²，不应强行截断为 0%。
    metrics = evaluate_predictions([1, 2, 3], [10, 10, 10])
    assert metrics.r_squared < 0


def test_repeated_x_is_allowed_if_there_is_variation():
    # 同一个主机接收时间可能对应不止一帧。
    result = fit_linear([0, 0, 1, 2], [2, 2, 3, 4])
    assert result.slope == pytest.approx(1)
    assert result.intercept == pytest.approx(2)


@pytest.mark.parametrize("x,y", [
    ([], []), ([1], [1]), ([1, 1], [1, 2]),
    ([1, 2], [1]), ([1, float("nan")], [1, 2]),
    ([1, 2], [1, float("inf")]), ([[1, 2]], [[1, 2]]),
])
def test_invalid_fit_data(x, y):
    with pytest.raises(ValueError):
        fit_linear(x, y)


@pytest.mark.parametrize("uncertainty", [0, -1, float("nan"), float("inf"), [1], [1, 0, 1]])
def test_invalid_uncertainty(uncertainty):
    with pytest.raises(ValueError):
        evaluate_predictions([1, 2, 3], [1, 2, 3], uncertainty)


@pytest.mark.parametrize("threshold", [0, -1, float("inf"), float("nan")])
def test_invalid_threshold(threshold):
    with pytest.raises(ValueError):
        evaluate_predictions([1, 2], [1, 2], 1, threshold=threshold)


def test_nonfinite_model_coefficients():
    with pytest.raises(ValueError):
        evaluate_linear([1, 2], [1, 2], float("inf"), 0)


def test_general_diagnostics_for_non_linear_predictions():
    # 评价函数也可以接收指数、正弦等模型生成的预测值。
    x = np.array([0, 1, 2])
    predicted = 2 * np.exp(-x)
    result = evaluate_predictions(predicted, predicted)
    assert result.r_squared == 1
    assert result.rmse == 0


def test_unweighted_fit_independent_of_error_settings():
    baseline = fit_linear([1, 2, 3], [1, 2, 4])
    result = fit_linear([1, 2, 3], [1, 2, 4], [100, 0.01, 5])
    assert result.slope == baseline.slope
    assert result.intercept == baseline.intercept


def test_overflow_is_reported():
    with pytest.raises(ValueError, match="numerical range"):
        evaluate_predictions([1e308, -1e308], [0, 0])
