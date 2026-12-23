"""Hardware-free, request-driven SEN0600-style simulator on macOS/Linux.

Run from the project root: python -m examples.virtual_modbus_sensor
This simulation does not reproduce electrical RS485 or actual sensor behaviour.
"""
from hexflow.virtual_modbus import REQUEST, VirtualModbusSensor


def main():
    # PTY 是 Unix 端口；Windows 仅可运行上面的纯 Python 响应逻辑。
    import os
    import sys
    if sys.platform == "win32":
        raise SystemExit("Use the pure simulator tests on Windows; this virtual port requires macOS/Linux.")
    import pty
    import tty
    import select

    master, slave = pty.openpty()
    sensor = VirtualModbusSensor()
    try:
        tty.setraw(slave)
        print("Virtual serial port:", os.ttyname(slave), flush=True)
        print("Waiting for read request:", REQUEST.hex(" ").upper(), flush=True)
        print("The simulator sends nothing until HexFlow sends a valid request. Ctrl+C to stop.", flush=True)
        while True:
            if select.select([master], [], [], 0.5)[0]:
                chunk = os.read(master, 4096)
                if not chunk:
                    continue
                print("RX:", chunk.hex(" ").upper(), flush=True)
                for reply in sensor.feed(chunk):
                    os.write(master, reply)
                    print("TX:", reply.hex(" ").upper(), flush=True)
    except KeyboardInterrupt:
        print("\nVirtual sensor stopped.")
    finally:
        os.close(master)
        os.close(slave)


if __name__ == "__main__":
    main()
