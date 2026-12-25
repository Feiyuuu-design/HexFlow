"""中文/English UI translations; the parser and user-defined data stay unchanged."""
import re

from PySide6 import QtWidgets as Qt

_language = "en"
TEXT = {
    "Software updates": "软件更新", "Check for updates": "检查更新",
    "Not now": "暂不更新",
    "Update announcement": "更新公告",
    "Installed version announcement": "当前版本公告",
    "Available update announcement": "新版本更新公告",
    "No announcement was provided for this release.": "此版本暂未提供更新公告。",
    "Choose whether to download now or keep using this version. Nothing is installed without your confirmation.": "可选择下载更新，也可继续使用当前版本。未经确认不会安装任何更新。",
    "• Choose whether to update or keep using the current version.\n• Read bilingual update announcements before downloading.\n• Full offline editions include the same program and the existing Qwen model.\n• CRC format-only examples generate unverified drafts; real invalid frames still fail validation.": "• 更新由你决定，可以下载或暂不更新。\n• 下载前可阅读中英文版本更新公告。\n• 完整离线版随附本版本程序及原有 Qwen 模型。\n• CRC 格式示例可生成待验证草稿，真实错误帧仍会被拦截。",
    "Download update": "下载更新", "Install and restart": "安装并重启",
    "Upgrade an existing installation…": "升级已有安装…",
    "Installed version: ": "当前版本：",
    "Program-only updates keep the offline AI model and settings. A backup of the previous program is retained.": "仅更新程序，保留离线 AI 模型和设置，并保留上一版程序的备份。",
    "Update installation is available in packaged builds only.": "仅打包后的桌面软件支持安装更新。",
    "Checking the official GitHub release…": "正在检查官方 GitHub 发布…",
    "Update check failed: ": "检查更新失败：", "Update available: ": "发现新版本：",
    "No newer verified program package is available.": "暂无更高版本的可校验程序包。",
    "Downloading and checking SHA-256…": "正在下载并核验 SHA-256…",
    "Verified update ready to install.": "更新包已核验，可以安装。",
    "Update download failed: ": "下载更新失败：",
    "Install update": "安装更新",
    "Save your work and restart HexFlow to install this verified program update?": "保存当前工作并重启 HexFlow，安装已校验的程序更新？",
    "Update launch failed: ": "启动更新失败：",
    "Select the old HexFlow folder": "选择旧版 HexFlow 软件所在文件夹",
    "Select the old HexFlow.app": "选择旧版 HexFlow.app 所在位置",
    "Close the old HexFlow application first. Upgrade this installation without downloading the model again?": "请先关闭旧版 HexFlow。是否升级该安装并保留原有模型？",
    "Installing program update; keeping previous files…": "正在安装程序更新并保留旧文件…",
    "Update installation failed: ": "安装更新失败：",
    "Update installed. Backup: ": "更新安装完成。备份位置：",
    "Update installed": "更新安装完成",
    "Open the updated installation now?": "现在打开更新后的软件吗？",
    "Waiting for HexFlow to close, then installing the program update…": "等待 HexFlow 关闭后安装程序更新…",
    "No automatic retry. Keep any backup and reinstall the small package if necessary.": "不会自动重试。请保留备份，必要时重新安装小体积升级包。",

    "Manual quotation not exact — review the original: ": "AI 引用未与原文逐字匹配 — 请核对原文：",
    "Sample decoded successfully, but no reference readings were provided or extracted.": "样本已成功解码，但未提供或提取到参考读数，无法进行对照验证。",
    "No reference readings available for comparison.": "没有可供对照的参考读数（并非解析错误）。",
    "The manual uses CRC placeholders; example is incomplete. Draft not sample-verified. Obtain a real complete response before use.": "手册示例使用 CRC 占位符，示例并非完整响应。草稿尚未经过样本验证，使用前请获得真实完整响应并核验。",
    "No documented response sample; decoding has not been verified.": "手册未提供完整响应样本，尚未验证解码结果。",
    "Sample length does not match the declared frame length; draft blocked.": "示例帧字节数与声明的帧长不一致，已阻止加载草稿。",
    "Not all fields have extracted matching reference readings.": "部分字段缺少与解析结果匹配的参考读数。",
    "Length example": "长度字段示例",
    "Prepare length-field demo": "准备变长帧演示",
    "Length-field demo ready. Connect, then Send a simulated frame.": "变长帧演示已准备。点击连接，再发送一条模拟数据帧。",
    "Demo — length-field binary": "演示 — 长度字段二进制协议",
    "Synthetic binary records with a one-byte length field, optional extra payload and CRC. Works with loop://.": "模拟二进制数据，含单字节长度字段、可选附加数据及 CRC，支持回环测试。",
    "Length offset": "长度字段偏移",
    "Length bytes": "长度字段字节数",
    "Adjustment": "长度修正量",
    "Min wire bytes": "最短帧",
    "Max wire bytes": "最长帧",
    "Idle timeout": "空闲超时",
    "Total wire bytes = unsigned length field + adjustment (including CRC).": "总帧字节数 = 无符号长度字段 + 修正量（含 CRC）。",
    "Prepare ASCII demo": "准备 ASCII 演示",
    "ASCII demo ready. Connect, then Send a simulated record.": "ASCII 演示已准备。点击连接，再发送一条模拟记录。",
    "ASCII example": "ASCII 示例",
    "Demo — ASCII laboratory readings": "演示 — ASCII 实验读数",
    "Synthetic comma-separated text records. Uses CRLF, works with loop://.": "模拟逗号分隔文本，使用 CRLF，支持 loop:// 回环。",
    "Example response (ASCII)": "示例响应 (ASCII)",
    "ASCII record (without ending)": "ASCII 记录（不含结束符）",
    "Enter one ASCII record": "输入一行 ASCII 记录",
    "Separator": "分隔符",
    "Columns": "列数",
    "Prefix": "前缀",
    "Optional exact prefix": "可选固定前缀",
    "Column": "列索引",
    "Raw token": "原始字段",
    "ASCII columns start at 0, after the exact prefix.": "ASCII 列索引从 0 开始，不含固定前缀。",
    "Prepare virtual demo": "准备虚拟传感器",
    "Virtual demo ready. Connect, then Send to request simulated data.": "虚拟传感器已准备。点击连接，再点击发送获取模拟数据。",
    "Simulation — not real sensor data": "模拟模式 — 非真实传感器数据",

    "Open a text PDF or paste a protocol excerpt. AI runs locally; no cloud fallback. Review the generated rules before use.": "打开含文本层的 PDF 或粘贴协议片段。AI 在本地运行，不使用云端备用服务。请复核生成的规则后再使用。",
    "Offline AI edition: Qwen 2.5 7B (4.7 GB) is included. No Ollama, account or additional download required. Model loads on demand; CPU fallback may take several minutes.": "离线 AI 完整版：已内置 Qwen 2.5 7B（4.7 GB）。无需安装 Ollama、注册账户或额外下载。模型按需加载；CPU 模式可能需要几分钟。",
    "Lightweight edition: install Ollama and download qwen2.5:7b before using AI. All non-AI features work without it.": "轻量版：使用 AI 前需安装 Ollama 并下载 qwen2.5:7b。其他功能均无需 AI。",
    "Starting bundled AI and generating locally… CPU fallback may take several minutes.": "正在启动内置 AI 并本地生成…CPU 模式可能需要几分钟。",
    "Protocol mode": "协议类型", "Auto detect": "自动识别",
    "Fixed binary": "固定长度二进制", "ASCII numeric lines": "ASCII 数值文本行",
    "Length-field binary": "长度字段二进制", "ASCII manual demo": "ASCII 演示手册",
    "Length-field manual demo": "变长帧演示手册", "Length field": "长度字段",
    "Modbus demo": "Modbus 演示手册",
    "Serial settings": "串口参数",
    "Include serial settings": "包含串口参数",
    "Read request": "读取指令",
    "Not documented completely — set manually": "手册资料不完整 — 请手动设置",
    "No verified request prepared": "未准备经验证的读取指令",
    "Nothing is sent automatically.": "不会自动发送任何指令。",
    "Optional complete 8-byte Modbus read request (03/04)": "可选：完整 8 字节 Modbus 读指令（03/04）",

    "Chinese demo": "中文演示手册",
    "AI import…": "AI 导入…", "AI protocol import": "AI 协议导入",
    "Open a text PDF or paste a protocol excerpt. AI runs through local Ollama; no cloud fallback. Review the generated rules before use.": "打开含文本层的 PDF 或粘贴协议片段。AI 通过本机 Ollama 运行，不使用云端备用服务。请复核生成的规则后再使用。",
    "Open manual…": "打开通信手册…", "Load demo manual": "加载演示手册", "Local model": "本地模型", "Ollama setup…": "安装 Ollama…",
    "First use: install Ollama, then run ollama pull qwen2.5:7b (or choose qwen2.5:3b for less memory).": "首次使用：安装 Ollama，再运行 ollama pull qwen2.5:7b（内存较小时可选 qwen2.5:3b）。",
    "Paste the exact response layout, register map and example data here (up to 10,000 characters).": "粘贴准确的响应帧格式、寄存器表及示例数据（最多 10,000 字符）。",
    "The generated protocol and sample checks will appear here.": "生成的协议及样本验证结果将显示在这里。",
    "Generate JSON draft": "生成 JSON 草稿", "Load draft into editor": "加载草稿到编辑器",
    "I will verify the draft against the manufacturer manual before connecting a device.": "我会对照厂商手册复核草稿，再连接设备。",
    "Review the extracted text and keep the relevant section before generating.": "生成前请检查提取的文本并保留相关章节。",
    "Generating with local examples and Ollama… This may take a few minutes.": "正在参考本地示例并使用 Ollama 生成…可能需要几分钟。",
    "Review the draft before loading.": "加载前请复核草稿。",
    "No usable draft. Check the source and review warnings.": "没有可用草稿。请检查原文和警告。",
    "Insufficient protocol information. No template generated.": "协议资料不足。没有生成模板。",
    "Draft — human review required": "草稿 — 需要人工复核",
    "Manual evidence": "手册依据", "Decoded sample (independent on-device calculation)": "样本解析（本机独立计算）",
    "Matches extracted reference readings": "与提取的参考读数一致",
    "Review warnings": "复核警告", "Sample validation failed. Cannot load this draft.": "样本验证失败，无法加载该草稿。",
    "AI draft loaded. Review the manual and save as JSON before use.": "AI 草稿已加载。使用前请对照手册并另存为 JSON。",

    "Template library": "协议模板库", "Template library…": "模板库…",
    "Choose a built-in template, import JSON, or build one in Protocols from the device manual.": "选择内置模板、导入 JSON，或根据设备手册在协议编辑页创建模板。",
    "Demo — distance, temperature and voltage": "演示 — 距离、温度与电压",
    "Demo — pressure and current": "演示 — 压力与电流",
    "DFRobot SEN0600 — soil moisture and temperature": "DFRobot SEN0600 — 土壤湿度与温度",
    "Synthetic example without framing; use it for manual decoding.": "模拟数据示例，不含帧结构，用于手动解析。",
    "Synthetic fixed-length example. Works with loop://; no physical sensor required.": "模拟定长数据示例，支持 loop:// 回环测试，无需真实传感器。",
    "Manufacturer-documented Modbus RTU response: address 1, function 03, registers 0–1. Live selection sets 9600 8N1. Send the read request manually; no automatic transmission. Physical hardware not yet tested.": "基于厂商手册的 Modbus RTU 响应：地址 1、功能码 03、寄存器 0–1。实时模式选择后设置 9600 8N1。读取指令需手动发送，不会自动发送。尚未测试真实硬件。",
    "Example response (HEX)": "示例响应（HEX）", "Read request (HEX) — send manually": "读取指令（HEX）— 手动发送",
    "Open manufacturer documentation": "打开厂商通信手册", "Cancel": "取消",
    "Use template": "使用模板", "Load template and sample": "加载模板与示例",
    "Read request prepared. Connect and click Send to transmit.": "读取指令已准备。连接后点击发送。",

    "Manual decoder": "手动解析", "Live serial": "实时串口", "Plots": "实时绘图",
    "Analysis": "数据分析", "Protocols": "协议编辑", "Light theme": "浅色主题",
    "Dark theme": "深色主题", "Switch the desktop and plot colours": "切换软件和图表配色",
    "HexFlow — Serial Protocol Analyzer": "HexFlow — 串口协议解析器",
    "HexFlow — Frame Decoder": "HexFlow — 数据帧解析器",
    "Protocol template": "协议模板", "Open JSON…": "打开 JSON…",
    "HEX frame": "十六进制数据帧", "Enter hexadecimal bytes": "输入十六进制字节",
    "Verify CRC-16/MODBUS": "验证 CRC-16/MODBUS", "Decode": "解析",
    "Field": "字段", "Value": "数值", "Unit": "单位", "Ready": "就绪",
    "Open protocol template": "打开协议模板", "JSON files (*.json)": "JSON 文件 (*.json)",
    "Protocol selected. Ready to decode.": "已选择协议，准备解析。",
    "Disconnect the live serial port before applying a template.": "应用模板前请先断开串口。",
    "Applied to Manual decoder and Live serial.": "已应用到手动解析和实时串口。",
    "Serial connection": "串口连接", "Select or enter serial port": "选择或输入串口",
    "Refresh": "刷新", "Port": "串口", "Baud": "波特率", "Bits": "数据位",
    "Parity": "校验位", "Stop": "停止位", "Protocol and framing": "协议与帧结构",
    "Template": "模板", "Header": "帧头", "Total bytes": "总字节数",
    "Connect": "连接", "Disconnect": "断开", "Disconnected": "已断开",
    "Transmit command": "发送指令", "Enter HEX / ASCII command": "输入 HEX / ASCII 指令",
    "Send": "发送", "Send binary file…": "发送二进制文件…", "Send binary file": "发送二进制文件",
    "Line ending": "行结束符", "None": "无", "ASCII (escaped)": "ASCII（转义）",
    "Connect before sending. No automatic CRC is appended.": "请先连接。不会自动追加 CRC。",
    "Recording": "数据记录", "Record CSV…": "记录 CSV…", "Stop recording": "停止记录",
    "Export recent CSV…": "导出最近 CSV…", "No recording": "未记录",
    "Latest readings": "最新读数", "Serial traffic (RX / TX)": "串口通信（接收 / 发送）",
    "New session | No recording": "新会话 | 未记录", "Connected | Ready to send": "已连接 | 可以发送",
    "Connect before sending": "请先连接", "Save measurement CSV": "保存测量数据 CSV",
    "CSV files (*.csv)": "CSV 文件 (*.csv)", "Display": "显示方式",
    "Points + line": "散点 + 连线", "Points": "散点", "Line": "连线",
    "Not set": "未设置", "Apply": "应用", "± uncertainty": "± 不确定度",
    "Enter a positive symmetric error in the field's unit; leave blank to clear.": "输入以该字段单位表示的正对称误差，留空可清除。",
    "Host reception time": "主机接收时间", "Reading": "读数",
    "Connect a serial device to start plotting.": "连接串口设备后开始绘图。",
    "Uncertainty not specified.": "未指定不确定度。",
    "User-supplied symmetric error applied.": "已应用用户输入的对称误差。",
    "Enter a finite positive number, or clear the input. Previous value kept.": "请输入有限正数，或清空输入。已保留原值。",
    "Data source": "数据来源", "Capture live snapshot": "获取实时数据快照",
    "Load demo": "加载演示", "Capture live readings or load synthetic demo data.": "获取实时读数或加载模拟演示数据。",
    "Model settings": "模型设置", "Auto fit": "自动拟合", "Reference model": "理论模型",
    "Field / model / mode": "字段 / 模型 / 模式", "Initial parameters": "初始参数",
    "Parameters": "参数", "Origin": "原点", "Not specified": "未指定", "Threshold ×": "阈值 ×",
    "Fit model": "拟合模型", "No fitted model": "尚未拟合模型", "Linear": "线性",
    "Quadratic": "二次函数", "Exponential decay": "指数衰减", "Exponential growth": "指数增长",
    "Gaussian": "高斯函数", "Sinusoidal": "正弦函数", "Live snapshot": "实时快照",
    "Synthetic time": "模拟时间", "Residual": "残差",
    "No live measurements available. Connect a device or load a demo.": "暂无实时测量值。请连接设备或加载演示。",
    "Ready to fit": "准备拟合", "Load data to fit a model.": "加载数据后即可拟合。",
    "No finite measurements available": "没有有限的测量值", "Fitting model…": "正在拟合模型…",
    "No model features": "无模型特征点", "New": "新建", "Load example": "加载示例",
    "Save as JSON…": "另存为 JSON…", "Use saved template": "使用已保存的模板",
    "Protocol name": "协议名称", "Include fixed-length framing": "包含固定长度帧结构",
    "Framing": "帧结构", "Byte offset": "字节偏移", "Type": "类型", "Bytes": "字节数",
    "Endian": "字节序", "Scale": "比例系数", "Value offset": "数值偏移",
    "+ Add field": "+ 添加字段", "Remove selected": "删除所选",
    "Test frame": "测试数据帧", "Enter HEX bytes including header and CRC, if configured": "输入十六进制字节（若已配置，包含帧头与 CRC）",
    "Validate and decode": "验证并解析", "Field bytes": "字段字节",
    "Field offsets start at byte 0, including the header. Byte width follows the data type.": "字节偏移从 0 开始计算，包含帧头。字节宽度由数据类型决定。",
    "Protocol changed. Validate or save the template.": "协议已更改，请验证或保存模板。",
    "Unsaved template": "未保存的模板", "Template ready": "模板已就绪",
    "Save protocol JSON": "保存协议 JSON", "Discard unsaved template?": "丢弃未保存的模板？",
    "The current template has unsaved changes. Discard them?": "当前模板存在未保存的更改。确定丢弃吗？",
    "Replace template?": "替换模板？", "About / Support": "关于 / 支持作者",
    "Third-party licenses": "第三方许可证",
    "Includes Qt and PySide6 under LGPLv3. Third-party rights and source information are included with the release.": "包含采用 LGPLv3 许可的 Qt 与 PySide6。发行包附有第三方权利与源码信息。",
    "Made by Feiyuuu": "作者 Feiyuuu", "Buy Feiyuuu a milk tea": "请作者喝杯奶茶",
    "If HexFlow helps your experiments, you can support its independent development. Support is optional. The tool remains free to use.": "如果 HexFlow 给你的实验带来便利，欢迎支持独立开发。打赏完全自愿，工具依然免费使用。",
    "Support link coming soon.": "打赏链接即将上线。",
    "Visit Feiyuuu Studio": "访问 Feiyuuu Studio 官网", "Close": "关闭",
}
# 动态状态按完整模式翻译，保留路径、原始异常、数值以及用户字段名。
PATTERNS = [
    (r"Decoded (\d+) bytes \| (\d+) fields", r"已解析 \1 字节 | \2 个字段"),
    (r"Error: (.*)", r"错误：\1"),
    (r"Error scanning ports: (.*)", r"扫描串口失败：\1"),
    (r"Connected: (.*?) \| Waiting for data", r"已连接：\1 | 等待数据"),
    (r"Connected: (.*)", r"已连接：\1"),
    (r"Accepted: (\d+) \| Rejected: (\d+) \| Discarded: (\d+) \| Pending: (\d+)", r"接受：\1 | 拒绝：\2 | 丢弃：\3 | 待处理：\4"),
    (r"Sent (\d+) bytes to serial driver", r"已向串口驱动发送 \1 字节"),
    (r"Partial write: (.*) bytes\. Not automatically retried\.", r"部分写入：\1 字节。不会自动重试。"),
    (r"Send error: (.*) \| Delivery may be partial; not automatically retried\.", r"发送失败：\1 | 可能已发送部分数据，不会自动重试。"),
    (r"Recording: (.*) \| (\d+) rows \(from now\)", r"正在记录：\1 | \2 行（从现在开始）"),
    (r"Recording: (.*) \| (\d+) rows written", r"正在记录：\1 | 已写入 \2 行"),
    (r"Saved recording: (.*) \| (\d+) rows", r"已保存记录：\1 | \2 行"),
    (r"Recording stopped: (.*) \| CSV may be incomplete; live reception continues", r"记录停止：\1 | CSV 可能不完整，仍在实时接收"),
    (r"Error closing CSV: (.*) \| File may be incomplete", r"关闭 CSV 失败：\1 | 文件可能不完整"),
    (r"(?:Recording|Export) error: (.*) \| Choose a new CSV path", r"CSV 写入失败：\1 | 请选择新路径"),
    (r"Exported (\d+) recent rows to (.*?)( \| Recording continues)?", r"已导出最近 \1 行至 \2\3"),
    (r"± uncertainty \((.*)\)", r"± 不确定度（\1）"),
    (r"(\d+) / (\d+) recent samples \| (\d+) non-finite \| Host reception time \(not device timestamps\)", r"最近 \1 / \2 个样本 | \3 个非有限值 | 主机接收时间（非设备时间戳）"),
    (r"Live snapshot \| (\d+) samples captured", r"实时快照 | 已获取 \1 个样本"),
    (r"(\d+) finite samples \| (\d+) excluded from fit", r"\1 个有限样本 | \2 个未参与拟合"),
    (r"Optional: (.*)", r"可选：\1"),
    (r"Error displaying fit: (.*)", r"显示拟合结果失败：\1"),
    (r"Valid protocol \| Decoded (\d+) wire bytes", r"协议有效 | 已解析 \1 个传输字节"),
    (r"Saved: (.*)", r"已保存：\1"),
    (r"Replace (.*)\?", r"替换 \1？"),
    (r"(.*) — modified", r"\1 — 已修改"),
    (r"(.*) — saved", r"\1 — 已保存"),
]

def tr(value):
    """Return fixed UI text in the selected language; never interpret arbitrary input."""
    if _language != "zh" or not isinstance(value, str):
        return value
    if value in TEXT:
        return TEXT[value]
    for pattern, replacement in PATTERNS:
        if re.fullmatch(pattern, value):
            return re.sub(pattern, replacement, value).replace(" | Recording continues", " | 继续记录")
    if value.startswith("Synthetic demo: "):
        model, _, suffix = value.removeprefix("Synthetic demo: ").partition(" | ")
        return "模拟演示：" + tr(model) + " | " + suffix.replace(" samples captured", " 个样本")
    if value.startswith("R²:"):
        for en, zh in [("Undefined", "未定义"), ("Not evaluated", "未评估"), ("Outside uncertainty", "超出不确定度")]:
            value = value.replace(en, zh)
    elif value.startswith("Features (time in s):"):
        for en, zh in [("Features (time in s)", "特征（时间单位 s）"), ("Time constant", "时间常数"), ("Half amplitude", "半幅值"), ("Double amplitude", "双倍幅值"), ("1/e amplitude", "1/e 幅值"), ("outside data range", "超出数据范围"), ("Vertex", "顶点"), ("Slope", "斜率"), ("Peak", "峰值"), ("Trough", "谷值"), ("Maximum", "极大值"), ("Minimum", "极小值"), ("Period", "周期")]:
            value = value.replace(en, zh)
    elif " snapshot samples | " in value:
        for en, zh in [("snapshot samples", "快照样本"), ("Reference evaluation; fixed parameters", "理论模型评估，参数固定"), ("Unweighted fit", "无权重拟合"), ("Marked points retained.", "保留标记点。")]:
            value = value.replace(en, zh)
    elif value.startswith("<span style="):
        for en, zh in [(" Model features", " 模型特征"), (" Outside uncertainty", " 超出不确定度"), (" Measurements", " 实测点"), (" Model", " 模型")]:
            value = value.replace(en, zh)
    return value

def current_language():
    return _language


def set_language(root, language):
    """原地更新标签；阻止组合框信号，不清空实验数据或重设选项。"""
    global _language
    if language not in ("en", "zh"):
        raise ValueError("Unsupported UI language")
    _language = language
    for widget in [root, *root.findChildren(Qt.QWidget)]:
        if hasattr(widget, "retranslate"):
            widget.retranslate()

# 包装 Qt 控件，保存原始英文字符串，随时双向切换。
def text_widget(base, method="setText"):
    class Localized(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if args and isinstance(args[0], str):
                self._source = args[0]
                getattr(super(), method)(tr(self._source))
        def setText(self, text):
            self._source = text
            super().setText(tr(text))
        def setTitle(self, text):
            self._source = text
            super().setTitle(tr(text))
        def setToolTip(self, text):
            self._tip = text
            super().setToolTip(tr(text))
        def retranslate(self):
            if hasattr(self,"_source"):
                getattr(super(), method)(tr(self._source))
            if hasattr(self,"_tip"):
                super().setToolTip(tr(self._tip))
    return Localized

QLabel = text_widget(Qt.QLabel)
QPushButton = text_widget(Qt.QPushButton)
QCheckBox = text_widget(Qt.QCheckBox)
QGroupBox = text_widget(Qt.QGroupBox, "setTitle")

def placeholder_widget(base):
    class Localized(base):
        def setPlaceholderText(self, value):
            self._placeholder = value
            super().setPlaceholderText(tr(value))
        def retranslate(self):
            if hasattr(self, "_placeholder"):
                super().setPlaceholderText(tr(self._placeholder))
    return Localized

QLineEdit = placeholder_widget(Qt.QLineEdit)
QPlainTextEdit = placeholder_widget(Qt.QPlainTextEdit)

class QFormLayout(Qt.QFormLayout):
    def addRow(self, *args):
        if args and isinstance(args[0], str):
            args = (QLabel(args[0]), *args[1:])
        return super().addRow(*args)

class QTableWidget(Qt.QTableWidget):
    def setHorizontalHeaderLabels(self, labels):
        self._headers = tuple(labels)
        super().setHorizontalHeaderLabels([tr(v) for v in self._headers])
    def retranslate(self):
        if hasattr(self, "_headers"):
            super().setHorizontalHeaderLabels([tr(v) for v in self._headers])

class QComboBox(Qt.QComboBox):
    """Only explicitly localized choices have display translations; logic keys remain English."""
    def add_localized(self, text, key=None):
        super().addItem(tr(text), text if key is None else key)
        self.setItemData(self.count()-1, text, QtCoreRole)
    def add_localized_items(self, items):
        for text in items:
            self.add_localized(text)
    def retranslate(self):
        # 保留当前索引和 userData，防止语言切换触发清空参数的回调。
        previous = self.blockSignals(True)
        try:
            for i in range(self.count()):
                source = self.itemData(i, QtCoreRole)
                if source is not None:
                    self.setItemText(i, tr(source))
        finally:
            self.blockSignals(previous)

from PySide6.QtCore import Qt as CoreQt
QtCoreRole = int(CoreQt.ItemDataRole.UserRole) + 17

class QFileDialog(Qt.QFileDialog):
    @staticmethod
    def getOpenFileName(parent=None, caption="", directory="", filter="", *args, **kwargs):
        return Qt.QFileDialog.getOpenFileName(parent, tr(caption), directory, tr(filter), *args, **kwargs)
    @staticmethod
    def getSaveFileName(parent=None, caption="", directory="", filter="", *args, **kwargs):
        return Qt.QFileDialog.getSaveFileName(parent, tr(caption), directory, tr(filter), *args, **kwargs)

class QMessageBox(Qt.QMessageBox):
    @staticmethod
    def question(parent, title, text, *args, **kwargs):
        return Qt.QMessageBox.question(parent,tr(title),tr(text),*args,**kwargs)
