# 导入昨天开发的固定长度缓存类
from hexflow.framing import FixedLengthBuffer


class HeaderFrameBuffer(FixedLengthBuffer):

    def __init__(self, frame_length: int, header: bytes):

        # 调用父类的初始化函数，创建缓存
        super().__init__(frame_length)

        # 检查帧头是否有效
        if not header or len(header) > frame_length:
            raise ValueError("Invalid frame header")

        # 保存协议规定的帧头
        self.header = header

        # 统计被丢弃的无效字节数量
        self.discarded_bytes = 0


    def feed(self, chunk: bytes) -> list[bytes]:

        # 将新接收到的数据添加到缓存
        self._buffer.extend(chunk)

        # 存放识别成功的数据帧
        frames = []

        while self._buffer:

            # 在缓存中搜索帧头出现的位置
            start = self._buffer.find(self.header)

            # 如果没有找到完整帧头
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

                # 丢弃确定不属于帧头的数据
                discard = len(self._buffer) - keep
                del self._buffer[:discard]
                self.discarded_bytes += discard

                # 等待下一次接收
                break

            # 丢弃有效帧头之前的无效字节
            if start > 0:
                del self._buffer[:start]
                self.discarded_bytes += start

            # 找到了帧头，但数据长度不足，继续等待
            if len(self._buffer) < self.frame_length:
                break

            # 提取完整的数据帧
            frames.append(
                bytes(self._buffer[:self.frame_length])
            )

            # 从缓存中移除已经提取的数据
            del self._buffer[:self.frame_length]

        return frames
