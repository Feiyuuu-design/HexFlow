# 导入 Python 内置的 JSON 处理模块
import json

# 导入之前开发的字段配置类
from hexflow.parser import FieldSpec


def load_fields(path: str) -> list[FieldSpec]:
    # 打开 JSON 文件并读取其中的数据
    with open(path, "r", encoding="utf-8") as file:
        config = json.load(file)

    # 检查配置中是否存在有效的字段列表
    if not isinstance(config, dict) or not isinstance(config.get("fields"), list):
        raise ValueError("Protocol must contain a fields list")

    # 不允许使用空协议
    if not config["fields"]:
        raise ValueError("Protocol must contain at least one field")

    # 将 JSON 中的每个字段转换为 FieldSpec 对象
    try:
        return [FieldSpec(**field) for field in config["fields"]]

    # 捕获缺少必要参数或参数名称错误等问题
    except TypeError as error:
        raise ValueError(f"Invalid field configuration: {error}") from error
