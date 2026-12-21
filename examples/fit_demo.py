"""Compare a reference model with an automatically fitted straight line."""
from hexflow.fitting import evaluate_linear, fit_linear


def show(label, result, x, y):
    # 输出拟合函数、无量纲 R²、RMSE 以及超出误差区间的点。
    metrics = result.diagnostics
    print(f"\n{label}")
    print(f"Equation: y = {result.slope:.6g}x {result.intercept:+.6g}")
    score = metrics.r_squared
    print("R² Fit Score:", "Undefined" if score is None else f"{score:.2%}")
    print(f"RMSE: {metrics.rmse:.6g}")
    print("Outside uncertainty:")
    if metrics.outside_error is None:
        print("  Uncertainty not specified")
    elif not metrics.outside_error.any():
        print("  None")
    else:
        for a, b, residual, outside in zip(
            x, y, metrics.residuals, metrics.outside_error
        ):
            if outside:
                print(f"  ({a}, {b}), residual = {residual:+.6g}")


def main():
    # 复现课程中的三个理想点，以及第四个偏离理论模型的点。
    x, y = [1, 2, 3], [1, 2, 3]
    show("Perfect reference model", evaluate_linear(x, y, 1, 0, 0.5), x, y)

    x, y = [1, 2, 3, 4], [1, 2, 3, 5]
    # 同一组数据，先使用指定理论函数，再求最佳拟合直线。
    show("Fixed reference model (±0.5)", evaluate_linear(x, y, 1, 0, 0.5), x, y)
    show("Automatic linear fit (±0.5)", fit_linear(x, y, 0.5), x, y)


if __name__ == "__main__":
    main()
