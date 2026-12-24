"""Unit tests for the invisible-characters check. No network, throwaway git repositories."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "actions" / "invisible-chars"))
import check  # noqa: E402

RLO, ZWSP, ZWJ, BOM, TAG_A = "\u202e", "\u200b", "\u200d", "\ufeff", "\U000e0041"


class ScanTextTests(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(check.scan_text("plain ASCII\nUmlaute äöü and 日本語\n"), [])

    def test_bidi_zero_width_and_tag_characters_are_found_with_position(self):
        text = f"ok\nif admin{RLO} then\nx{ZWSP}y{TAG_A}\n"
        self.assertEqual(check.scan_text(text), [(2, 9, 0x202E), (3, 2, 0x200B), (3, 4, 0xE0041)])

    def test_bom_only_allowed_at_the_very_start(self):
        self.assertEqual(check.scan_text(BOM + "first line\n"), [])
        self.assertEqual(check.scan_text("a\n" + BOM + "b\n"), [(2, 1, 0xFEFF)])

    def test_joiner_inside_emoji_is_allowed_elsewhere_not(self):
        self.assertEqual(check.scan_text(f"\U0001F468{ZWJ}\U0001F4BB\n"), [])
        self.assertEqual(check.scan_text(f"ad{ZWJ}min\n"), [(1, 3, 0x200D)])

    def test_describe_never_contains_the_character(self):
        self.assertEqual(check.describe(0x202E), "U+202E RIGHT-TO-LEFT OVERRIDE")


class ScanRepoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        subprocess.run(["git", "-C", str(self.root), "add", "--", name], check=True)

    def test_finds_tracked_text_skips_binary_untracked_and_ignored(self):
        self.add("CLAUDE.md", f"Be helpful.{ZWSP}\n".encode())
        self.add("img.png", b"\x89PNG\0\0" + ZWSP.encode())
        self.add("legacy.txt", b"\xff\xfe latin-1 \xe4")
        self.add("docs/demo.md", f"x{RLO}\n".encode())
        self.add(".invisibleignore", b"# demo files\ndocs/*\n")
        (self.root / "untracked.md").write_text(f"x{RLO}", encoding="utf-8")
        self.assertEqual(check.scan_repo(self.root), [("CLAUDE.md", 1, 12, 0x200B)])

    def test_exit_code_follows_enforce(self):
        self.add("a.md", f"x{RLO}\n".encode())
        # Output is swallowed: in CI the runner would turn it into annotations of the test job.
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(check.main(["--root", str(self.root), "--enforce", "false"]), 0)
            self.assertEqual(check.main(["--root", str(self.root), "--enforce", "true"]), 1)
        self.assertIn("::warning file=a.md,line=1,col=2::", out.getvalue())
        self.assertIn("::error file=a.md,line=1,col=2::", out.getvalue())


if __name__ == "__main__":
    unittest.main()
