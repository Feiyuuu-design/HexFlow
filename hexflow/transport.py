# 导入PySerial串口通信库
import serial

# 导入串口设备扫描工具
from serial.tools import list_ports


def available_ports() -> list[str]:
    """获取当前电脑可用的串口设备。"""

    # 扫描所有检测到的串口
    ports = list_ports.comports()

    # 提取串口设备名称并返回列表
    return sorted(port.device for port in ports)


def open_port(
    port: str,
    baudrate: int = 115200,
    data_bits: int = 8,
    parity: str = "N",
    stop_bits: float = 1,
    timeout: float = 0.1
):
    """根据用户的通信参数建立串口连接。"""

    # serial_for_url同时支持真实串口和模拟回环串口
    return serial.serial_for_url(
        port,
        baudrate=baudrate,
        bytesize=data_bits,
        parity=parity,
        stopbits=stop_bits,
        timeout=timeout,
        write_timeout=1
    )
