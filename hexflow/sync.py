# 导入固定长度缓存模块
from hexflow.framing import FixedLengthBuffer


class HeaderFrameBuffer(FixedLengthBuffer):

    def __init__(self, frame_length, header, validator=None):

        # 初始化父类的缓存功能
        super().__init__(frame_length)

        # 检查帧头是否合法
        if not header or len(header) > frame_length:
            raise ValueError("Invalid frame header")

        # 保存配置
        self.header = header
        self.validator = validator

        # 记录丢弃的字节和校验失败的候选帧数量
        self.discarded_bytes = 0
        self.rejected_frames = 0


    def feed(self, chunk: bytes) -> list[bytes]:

        # 将新数据加入缓存
        self._buffer.extend(chunk)
        frames = []

        while self._buffer:

            # 搜索有效帧头
            start = self._buffer.find(self.header)

            if start == -1:

                # 保留可能属于下一次接收的部分帧头
                keep = 0

                for size in range(
                    min(len(self._buffer), len(self.header) - 1),
                    0,
                    -1
                ):
                    if self._buffer[-size:] == self.header[:size]:
                        keep = size
                        break

                # 丢弃无效数据
                discard = len(self._buffer) - keep
                del self._buffer[:discard]
                self.discarded_bytes += discard
                break

            # 移除帧头之前的无效字节
            if start > 0:
                del self._buffer[:start]
                self.discarded_bytes += start

            # 如果数据长度不足，等待下一次接收
            if len(self._buffer) < self.frame_length:
                break

            # 提取候选数据帧
            candidate = bytes(
                self._buffer[:self.frame_length]
            )

            # 如果配置了校验函数，就验证候选数据帧
            if self.validator is not None:
                if not self.validator(candidate):

                    # 校验失败，记录这次错误
                    self.rejected_frames += 1

                    # 只删除一个字节，而不是整帧
                    del self._buffer[0]
                    self.discarded_bytes += 1

                    # 重新寻找下一处有效帧头
                    continue

            # 校验成功，将数据帧加入输出列表
            frames.append(candidate)

            # 移除已成功处理的数据
            del self._buffer[:self.frame_length]

        return frames
