import unittest
from contextlib import redirect_stdout
from io import StringIO

from novel_parser.fanqie.cli import _format_table, main


class FanqieCLITest(unittest.TestCase):
    def test_table_matches_tabwriter_padding(self):
        rows = [
            ("BOOK_ID", "章节数", "书名"),
            ("1000000000000000001", "9999", "示例书名"),
        ]
        self.assertEqual(
            _format_table(rows),
            [
                "BOOK_ID" + " " * 14 + "章节数" + " " * 3 + "书名",
                "1000000000000000001" + " " * 2 + "9999" + " " * 2 + "示例书名",
            ],
        )

    def test_version(self):
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = main(["version"])
        self.assertEqual(code, 0)
        self.assertRegex(stdout.getvalue(), r"^fanqie-extract \d+\.\d+\.\d+\n$")


if __name__ == "__main__":
    unittest.main()
