import struct
import unittest

from novel_parser.fanqie.harness import (
    HarnessProtocolError,
    harness_command,
    parse_harness_results,
)
from novel_parser.adb import shell_quote


class HarnessProtocolTest(unittest.TestCase):
    def test_success_and_error_frames(self):
        data = b"".join(
            [
                struct.pack(">i", 3) + b"ok1",
                struct.pack(">i", -1)
                + struct.pack(">i", len("失败原因".encode("utf-8")))
                + "失败原因".encode("utf-8"),
                struct.pack(">i", 3) + b"ok2",
            ]
        )
        results, errors = parse_harness_results(data, 3)
        self.assertEqual(results[0], b"ok1")
        self.assertEqual(results[2], b"ok2")
        self.assertIsNone(errors[0])
        self.assertIsNone(errors[2])
        self.assertIsNotNone(errors[1])
        self.assertEqual(str(errors[1]), "失败原因")

    def test_trailing_and_truncated_data(self):
        data = struct.pack(">i", 1) + b"x"
        with self.assertRaisesRegex(HarnessProtocolError, "多余数据"):
            parse_harness_results(data + b"\x00", 1)
        with self.assertRaises(HarnessProtocolError):
            parse_harness_results(data[:-1], 1)

    def test_command_quoting(self):
        self.assertEqual(shell_quote("a'b"), "'a'\\''b'")
        self.assertEqual(
            harness_command("/tmp/x.dex", "/data/base.apk", "maxver '/lib.so'"),
            "CLASSPATH='/tmp/x.dex:/data/base.apk' "
            "app_process /system/bin FanqieDecrypt maxver '/lib.so'",
        )


if __name__ == "__main__":
    unittest.main()
