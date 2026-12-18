import json
import os
import re
import unittest

from _load import ROOT

SKILLS = [
    "in-trader-scanner",
    "in-trader-news",
    "in-trader-entry",
    "in-trader-exit",
    "in-trader-timemachine",
    "in-trader-budget",
    "in-trader-risk",
    "in-trader-broker",
    "in-trader-alerts",
    "in-trader-analyst",
    "in-trader-insider",
]


def frontmatter(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return (m.group(1) if m else ""), text


class TestRepo(unittest.TestCase):
    def test_eleven_skills_present(self):
        found = sorted(d for d in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, d, "SKILL.md")))
        self.assertEqual(found, sorted(SKILLS))

    def test_frontmatter_and_safety(self):
        for s in SKILLS:
            fm, text = frontmatter(os.path.join(ROOT, s, "SKILL.md"))
            self.assertIn(f"name: {s}\n", fm + "\n", s)
            self.assertRegex(fm, r"description: ", s)
            self.assertGreater(len(fm), 150, s)
            self.assertIn("not financial advice", text.lower(), s)

    def test_plugin_manifest(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            plugin = json.load(fh)
        self.assertEqual(plugin["name"], "indian-day-trader-skill")
        self.assertEqual(plugin["skills"], "./")

    def test_config_is_paper_inr(self):
        with open(os.path.join(ROOT, "in-trader-budget", "config.example.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        self.assertEqual(cfg["currency"], "INR")
        self.assertTrue(cfg["paper"])
        self.assertEqual(cfg["flat_by"], "15:15")
        self.assertEqual(cfg["broker"], "angelone")
        self.assertFalse(cfg["allow_short"])
        self.assertFalse(cfg["allow_margin"])
        self.assertFalse(cfg["allow_fno"])


if __name__ == "__main__":
    unittest.main()
