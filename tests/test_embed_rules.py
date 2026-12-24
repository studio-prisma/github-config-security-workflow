"""The rules inside security.yml are the rules in rules/."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("embed_rules", ROOT / "tools" / "embed_rules.py")
embed_rules = importlib.util.module_from_spec(spec)
sys.modules["embed_rules"] = embed_rules
spec.loader.exec_module(embed_rules)


class EmbedTests(unittest.TestCase):
    def test_workflow_is_up_to_date(self):
        text = embed_rules.WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(embed_rules.render(text), text)

    def test_merged_file_has_one_rules_key_and_unique_ids(self):
        lines = embed_rules.merged()
        self.assertEqual(lines[0], "rules:")
        self.assertEqual(sum(1 for line in lines if line == "rules:"), 1)
        ids = [line.split()[-1] for line in lines if line.startswith("  - id: ")]
        self.assertGreaterEqual(len(ids), 7)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(i.startswith("own.") for i in ids))

    def test_every_rule_has_a_matching_and_a_clean_case(self):
        cases = "".join(p.read_text(encoding="utf-8") for p in embed_rules.RULES.iterdir() if p.suffix != ".yaml")
        for line in embed_rules.merged():
            if line.startswith("  - id: "):
                rule = line.split()[-1]
                self.assertIn(f"ruleid: {rule}", cases)
                self.assertIn(f"ok: {rule}", cases)


if __name__ == "__main__":
    unittest.main()
