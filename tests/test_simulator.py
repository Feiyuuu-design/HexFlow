import pytest

# 导入模拟传感器、解析器和协议加载器
from hexflow.simulator import make_frame, generate_frames
from hexflow.parser import decode_frame, parse_hex
from hexflow.protocol import load_fields


# 测试一：检查模拟传感器生成的二进制数据是否正确
def test_make_frame():

    # 模拟三个已知的物理量
    frame = make_frame(1000, -10.0, 3.0)

    # 检查编码结果是否符合通信协议
    assert frame == parse_hex("AA 02 E8 03 FF 9C 0B B8")


# 测试二：验证编码和解码互为逆过程
def test_round_trip():

    # 模拟一组不同的物理量
    frame = make_frame(2500, 23.5, 4.2)

    # 读取协议配置
    fields = load_fields("protocols/example_sensor.json")

    # 将二进制数据重新转换成物理量
    result = decode_frame(frame, fields)

    # 确保恢复出最初的测量值
    assert result["Distance"] == 2500
    assert result["Temperature"] == pytest.approx(23.5)
    assert result["Voltage"] == pytest.approx(4.2)


# 测试三：检查虚拟传感器能否连续生成多帧数据
def test_generate_frames():

    # 生成五个数据帧，并将其转换为列表
    frames = list(generate_frames(5))

    # 检查数据帧数量
    assert len(frames) == 5

    # 检查每一帧的长度是否为 8 字节
    assert all(len(frame) == 8 for frame in frames)

    # 确保每次测量的数据确实发生了变化
    assert len(set(frames)) == 5
