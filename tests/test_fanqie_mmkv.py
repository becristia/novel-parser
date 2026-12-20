import struct
import unittest

from novel_parser.fanqie.mmkv import (
    clean_mmkv_key,
    parse_mmkv,
    read_varint,
    select_decrypt_key,
)


def append_entry(dst, key, value):
    dst += bytes([len(key)]) + key + bytes([len(value)]) + value
    return dst


def build_mmkv(*entries):
    data = bytearray(8)
    for key, value in entries:
        append_entry(data, key.encode(), value.encode())
    data += bytes(4096 - len(data))
    struct.pack_into("<I", data, 0, 4096)
    return bytes(data)


class MMKVTest(unittest.TestCase):
    def test_latest_value_wins(self):
        data = build_mmkv(
            ("other", "x"),
            ("key_v2_100_1001", "@OLD"),
            ("key_v2_100_1001", "@NEW"),
        )
        entries = parse_mmkv(data)
        self.assertEqual(entries["key_v2_100_1001"], "@NEW")
        self.assertEqual(entries["other"], "x")

    def test_select_exact_and_fallback(self):
        entries = {
            "key_v2_100_999": "@old999",
            "key_v2_100_1000": "@v1000",
            "key_v2_100_1001": "@v1001",
            "key_v2_200_1001": "@other",
        }
        self.assertEqual(select_decrypt_key(entries, 100, 1001), ("v1001", 1001))
        self.assertEqual(select_decrypt_key(entries, 100, 1002), ("v1001", 1001))
        with self.assertRaises(ValueError):
            select_decrypt_key(entries, 300, 1001)

    def test_clean_key(self):
        self.assertEqual(clean_mmkv_key(" @abc "), "abc")
        with self.assertRaises(ValueError):
            clean_mmkv_key("@")

    def test_varint(self):
        self.assertEqual(read_varint(b"\x01"), (1, 1))
        self.assertEqual(read_varint(b"\x82\x01"), (130, 2))
        self.assertIsNone(read_varint(b"\x80"))


if __name__ == "__main__":
    unittest.main()
