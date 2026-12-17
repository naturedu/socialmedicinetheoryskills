"""Run from the repository root with python -m unittest discover -s tests."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lookup


class SkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = lookup.cards()
        cls.ids = [c["id"] for c in cls.cards]

    def result(self, *terms, **kwargs):
        return [c["id"] for c in lookup.find(self.cards, terms, **kwargs)]

    def test_coverage(self):
        self.assertEqual(self.ids, [f"{i:03}" for i in range(1, 101)])
        self.assertEqual({c["group"][0] for c in self.cards}, set("ABCDEFGHIJKL"))
        self.assertEqual({c["type"] for c in self.cards},
                         set("理论 视角 框架 模型 研究领域 实践方法 待辨析".split()))
        self.assertEqual({x for c in self.cards for x in c["level"].split("、")},
                         set(lookup.LEVELS))
        self.assertEqual(len({c["name"] for c in self.cards}), 100)
        self.assertEqual(len({c["question"] for c in self.cards}), 100)

    def test_agreement(self):
        catalog = (ROOT / "references/catalog.md").read_text(encoding="utf-8")
        topics = (ROOT / "references/topics.md").read_text(encoding="utf-8")
        for c in self.cards:
            with self.subTest(card=c["id"]):
                path = "cards/" + c["id"] + ".md"
                md = (ROOT / "references" / path).read_text(encoding="utf-8")
                for field, value in c.items():
                    self.assertTrue(value.strip())
                    if field != "related":
                        self.assertIn(value, md)
                self.assertTrue(c["question"].endswith("？"))
                self.assertEqual(urlparse(c["url"]).scheme, "https")
                self.assertTrue(urlparse(c["url"]).hostname)
                link = "[" + c["id"] + " " + c["name"] + "](" + path + ")"
                self.assertEqual(catalog.count(link), 1)
                self.assertEqual(topics.count(link), 1)
                section = topics.split("## " + c["group"] + "\n")[1].split("\n## ")[0]
                self.assertIn(link, section)
                self.assertIn(c["need"], section)
                self.assertIn(c["use"], section)
                related = set(c["related"].split(","))
                self.assertEqual(len(related), 2)
                self.assertNotIn(c["id"], related)
                self.assertTrue(related.issubset(self.ids))
                for target in related:
                    self.assertIn("](" + target + ".md)", md)

    def test_local_links(self):
        for p in ROOT.rglob("*.md"):
            for link in re.findall(r"\]\(([^)]+)\)", p.read_text(encoding="utf-8")):
                if link.startswith("https://"):
                    continue
                dest, _, anchor = link.partition("#")
                out = (p.parent / dest).resolve() if dest else p
                self.assertTrue(out.is_relative_to(ROOT) and out.is_file(), (p.name, link))
                if anchor:
                    self.assertIn('id="' + anchor + '"', out.read_text(encoding="utf-8"))

    def test_disambiguation(self):
        self.assertEqual(self.result("SCCT"), ["004"])
        self.assertEqual(self.result("utaut"), ["011"])
        self.assertEqual(self.result("CLT"), ["096", "100"])
        self.assertEqual(self.result("AI"), ["008", "067", "081"])
        self.assertEqual(self.result("JD-R"), ["017"])
        self.assertEqual(self.result("COM-B"), ["003"])
        self.assertEqual(self.result("００３，10", "098"), ["003", "010", "098"])
        self.assertEqual(self.result("家庭医生", "履约"), ["023", "071", "073"])
        self.assertEqual(self.result("复诊", "提交", group="I"), ["011", "091"])
        self.assertEqual(self.result(group="I", level="组织", kind="框架"), ["081"])
        self.assertNotIn("029", self.result(level="组织"))
        self.assertEqual(self.result("999"), [])

    def test_cli_from_another_directory(self):
        for args, expected, status in [(["005"], ["005"], 0), (["999"], [], 1)]:
            run = subprocess.run([sys.executable, str(ROOT / "scripts/lookup.py"),
                                  *args, "--json"], capture_output=True, cwd=ROOT.parent)
            self.assertEqual(run.returncode, status)
            self.assertEqual([c["id"] for c in json.loads(run.stdout)], expected)


if __name__ == "__main__":
    unittest.main()
