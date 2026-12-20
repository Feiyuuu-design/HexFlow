import json
import pytest

# 导入路径处理模块
from pathlib import Path

# 导入协议加载器和解析引擎
from hexflow.protocol import load_fields
from hexflow.parser import decode_frame, parse_hex


# 测试一：检查能否加载真实的 JSON 模板并正确解析数据
def test_load_template():

    # 找到项目根目录下的协议模板
    path = Path(__file__).resolve().parents[1] / "protocols/example_sensor.json"

    # 读取协议配置
    fields = load_fields(path)

    # 解析模拟传感器数据
    result = decode_frame(
        parse_hex("AA 02 E8 03 FF 9C 0B B8"), fields
    )

    # 验证三个物理量
    assert result["Distance"] == 1000
    assert result["Temperature"] == pytest.approx(-10.0)
    assert result["Voltage"] == pytest.approx(3.0)


# 测试二：拒绝没有任何字段的协议
def test_empty_protocol(tmp_path):

    # 创建一个临时 JSON 文件
    path = tmp_path / "empty.json"
    path.write_text('{"fields": []}', encoding="utf-8")

    # 验证加载时是否抛出异常
    with pytest.raises(ValueError, match="at least one field"):
        load_fields(path)


# 测试三：拒绝缺少必要参数的字段
def test_invalid_field(tmp_path):

    # 故意省略 data_type 参数
    path = tmp_path / "invalid.json"
    path.write_text(
        '{"fields": [{"name": "Distance", "byte_offset": 2}]}',
        encoding="utf-8"
    )

    # 检查加载器是否能够识别错误配置
    with pytest.raises(ValueError, match="Invalid field configuration"):
        load_fields(path)


# 测试四：拒绝格式损坏的 JSON 文件
def test_invalid_json(tmp_path):

    # 故意写入不完整的 JSON
    path = tmp_path / "broken.json"
    path.write_text('{"fields":', encoding="utf-8")

    # 验证是否抛出 JSON 格式异常
    with pytest.raises(json.JSONDecodeError):
        load_fields(path)
