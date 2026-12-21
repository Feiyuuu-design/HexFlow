"""Fit synthetic physical signals without real sensors."""
import numpy as np

from hexflow.models import MODELS, fit_model, evaluate_model


def main():
    # 用已知函数生成实验数据，检查拟合能否恢复真值。
    cases = [
        ("exponential_decay", (5, 2, 0.3), np.linspace(0, 10, 61)),
        ("exponential_growth", (0.5, 3, 1), np.linspace(0, 6, 61)),
        ("gaussian", (4, 3, 0.7, 0.2), np.linspace(0, 6, 61)),
        ("sine", (2, 2*np.pi/3, 0.4, 1), np.linspace(0, 12, 121)),
        ("quadratic", (0.5, -2, 3), np.linspace(0, 5, 51)),
    ]
    for model, truth, x in cases:
        # 生成理论值，再添加很小的可复现随机测量噪声。
        y = MODELS[model].function(x, *truth)
        noise = np.random.default_rng(42).normal(0, 0.01, x.size)
        measured = y + noise
        # 故意让中间一项读数偏离，用于测试误差棒标记。
        measured[len(x)//2] += 0.2
        fit = fit_model(model, x, measured, uncertainty=0.05)
        print(f"\n{model}: y = {fit.formula}, t = x - {fit.origin:g}")
        print("True:  ", dict(zip(fit.parameter_values, (round(float(value), 5) for value in truth))))
        print("Fitted:", {key: round(value, 5) for key, value in fit.parameter_values.items()})
        print(f"R²: {fit.diagnostics.r_squared:.2%}")
        print(f"RMSE: {fit.diagnostics.rmse:.5g}")
        print("Outside ±0.05:", np.flatnonzero(fit.diagnostics.outside_error).tolist())

        # 同一组测量值也可以独立检验原始的理论模型。
        reference = evaluate_model(model, x, measured, truth, 0.05)
        print(f"Reference RMSE: {reference.diagnostics.rmse:.5g}")


if __name__ == "__main__":
    main()
