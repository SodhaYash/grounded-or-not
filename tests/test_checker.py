import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import checker


class CheckerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = (ROOT / "examples/northstar_policy.txt").read_text()

    def evaluate(self, filename):
        return checker.check_grounding(self.reference, (ROOT / "examples" / filename).read_text())

    def test_examples(self):
        r = self.evaluate("supported.txt")
        self.assertTrue(all(c["verdict"] == "supported" for c in r["claims"]))
        self.assertEqual(r["required_fact_count"], 3)
        self.assertEqual(r["missing_required_facts"], [])
        for name in ("unsupported.txt", "off_topic.txt"):
            r = self.evaluate(name)
            self.assertTrue(all(c["verdict"] == "unsupported" for c in r["claims"]))
            self.assertTrue(all(c["evidence"] == [] for c in r["claims"]))
        r = self.evaluate("in_between.txt")
        self.assertGreaterEqual(r["summary"]["supported"], 1)
        self.assertGreaterEqual(r["summary"]["partial"], 1)
        self.assertGreaterEqual(r["summary"]["contradicted"], 1)
        self.assertEqual(r["summary"]["unsupported"], 0)
        self.assertTrue(r["missing_required_facts"])
        self.assertTrue(any("tablet" in c["missing_terms"] for c in r["claims"] if c["verdict"] == "partial"))
        r = self.evaluate("contradicts.txt")
        self.assertTrue(all(c["verdict"] == "contradicted" for c in r["claims"]))
        self.assertTrue(any("number mismatch" in c["reason"] for c in r["claims"]))
        self.assertTrue(any("negation" in c["reason"] for c in r["claims"]))

    def test_required_fact_tracking_and_empty_answer(self):
        r = checker.check_grounding(self.reference, "Northstar Cloud stores files in encrypted cloud storage.")
        self.assertTrue(r["missing_required_facts"])
        r = checker.check_grounding(self.reference, "")
        self.assertEqual(r["claims"], [])
        self.assertEqual(len(r["missing_required_facts"]), r["required_fact_count"])

    def test_splitting_and_headings(self):
        self.assertEqual(checker.split_claims("# Heading\n## Plans\n- Alpha, and beta."), ["Alpha", "beta."])
        self.assertEqual(len(checker.split_sentences("One, and two.")), 1)
        self.assertEqual(checker.stem("currencies"), "currency")
        self.assertEqual(checker.stem("business"), "business")

    def test_number_and_negation_contradictions(self):
        r = checker.check_grounding("Customers must cancel within 7 days. Service is available.", "Customers must cancel within 9 days. Service is not available.")
        self.assertEqual([c["verdict"] for c in r["claims"]], ["contradicted", "contradicted"])

    def test_empty_reference(self):
        with self.assertRaises(ValueError):
            checker.check_grounding("  # heading only", "Some answer.")

    def test_cli(self):
        answer = ROOT / "examples/supported.txt"
        cmd = [sys.executable, str(ROOT / "checker.py"), str(ROOT / "examples/northstar_policy.txt"), str(answer)]
        human = subprocess.run(cmd, text=True, capture_output=True)
        self.assertEqual(human.returncode, 0)
        self.assertIn("SUPPORTED", human.stdout)
        machine = subprocess.run(cmd + ["--json"], text=True, capture_output=True)
        data = json.loads(machine.stdout)
        self.assertIn("claims", data)
        self.assertIn("summary", data)
        self.assertIn("required_fact_count", data)
        self.assertIn("missing_required_facts", data)
        missing = subprocess.run(cmd[:-1] + [str(ROOT / "examples/missing.txt")], text=True, capture_output=True)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("error:", missing.stderr)


if __name__ == "__main__":
    unittest.main()
