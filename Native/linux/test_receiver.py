import socket
import subprocess
import unittest

import camstudio as app


class ReceiverTests(unittest.TestCase):
    def test_fragmented(self):
        from unittest.mock import Mock
        sock = Mock()
        sock.recv.side_effect = [b"\0", app.HEADER.pack(5, 1000000, 1)[1:],
                                 b"\0\0", b"\0\1\x65"]
        self.assertEqual(app.packet(sock), (b"\0\0\0\1\x65", 1000000, 1))

    def test_limits_and_truncation(self):
        for size in (0, app.MAX_PACKET + 1, 0xffffffff, 4):
            sender, receiver = socket.socketpair()
            with sender, receiver:
                sender.sendall(app.HEADER.pack(size, 0, 0))
                sender.shutdown(socket.SHUT_WR)
                with self.assertRaises(ConnectionError if size == 4 else ValueError):
                    app.packet(receiver)

    def test_decode(self):
        class Output:
            count = 0

            def CamStudioWriteFrame(self, frame, size):
                self.count += 1
                self.size = size
                self.bgr = frame[:3]
                return True

        h264 = subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
            "color=red:size=1280x720:rate=30", "-frames:v", "3",
            "-c:v", "libx264", "-preset", "ultrafast", "-f", "h264", "pipe:1"])
        output = Output()
        sender, receiver = socket.socketpair()
        with sender, receiver:
            split = len(h264) // 2
            for payload in (h264[:split], h264[split:]):
                sender.sendall(app.HEADER.pack(len(payload), 0, 0) + payload)
            sender.shutdown(socket.SHUT_WR)
            with self.assertRaisesRegex(OSError, "cerró la conexión"):
                app.stream(receiver, output)
        self.assertEqual(output.count, 3)
        self.assertEqual(output.size, 1280 * 720 * 3)
        self.assertGreater(output.bgr[2], 240)
        self.assertLess(max(output.bgr[:2]), 10)


if __name__ == "__main__":
    unittest.main()
