class FixedLengthBuffer:

    def __init__(self, frame_length: int):

        # 防止用户设置无效的帧长度
        if frame_length <= 0:
            raise ValueError("Frame length must be positive")

        # 保存协议规定的固定帧长度
        self.frame_length = frame_length

        # 创建可以不断添加和删除字节的缓存
        self._buffer = bytearray()


    def feed(self, chunk: bytes) -> list[bytes]:

        # 将新接收的数据追加到缓存末尾
        self._buffer.extend(chunk)

        # 保存本次成功提取的完整数据帧
        frames = []

        # 只要缓存中还有足够的数据，就继续提取
        while len(self._buffer) >= self.frame_length:

            # 取出缓存最前面的一帧数据
            frame = bytes(self._buffer[:self.frame_length])

            # 将完整数据帧添加到结果列表
            frames.append(frame)

            # 从缓存中移除已经处理的数据
            del self._buffer[:self.frame_length]

        # 返回本次提取的所有完整数据帧
        return frames


    @property
    def pending_bytes(self) -> int:

        # 返回缓存中尚未处理的字节数量
        return len(self._buffer)
