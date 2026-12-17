"""Offline checks for the theory packets and the embedded reference library."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lookup


class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = lookup.library()

    def cli(self, *args, status=0):
        run = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/lookup.py"), *args],
            cwd=ROOT.parent, capture_output=True,
        )
        self.assertEqual(run.returncode, status, run.stderr)
        return run.stdout.decode("utf-8")

    def test_every_packet_resolves_to_original_records(self):
        cards = lookup.cards()
        links = lookup.json_block("links")
        self.assertEqual(set(links), {c["id"] for c in cards})
        methods = {m["id"]: m for m in self.index["cards"]}
        sections = {"D": "degrees", "L": "literature", "P": "papers"}
        packets = lookup.packets(cards, links, self.index)
        self.assertEqual(len(packets), 100)
        for row in packets:
            with self.subTest(card=row["id"]):
                for field in ("fit", "path", "need", "use", "author", "work",
                              "paper", "grant", "note"):
                    self.assertTrue(row[field].strip(), field)
                self.assertEqual(len(set(row["method_ids"])), 2)
                self.assertEqual([m["id"] for m in row["methods"]], row["method_ids"])
                for m in row["methods"]:
                    for field in ("title", "data", "steps", "check"):
                        self.assertEqual(m[field], methods[m["id"]][field])
                ref = links[row["id"]]["study"]
                original = self.index[sections[ref[0]]][int(ref[1:])]
                self.assertEqual(row["study"]["ref"], ref)
                self.assertEqual(row["study"]["title"], original["title"])
                self.assertEqual(row["study"]["url"], original["url"])

    def test_packet_cli(self):
        rows = json.loads(self.cli("--packet", "003", "010", "--json"))
        self.assertEqual([r["id"] for r in rows], ["003", "010"])
        self.assertEqual(rows[1]["study"]["title"], self.index["papers"][4]["title"])
        text = self.cli("010", "--packet")
        for field in ("name", "fit", "need", "use", "paper", "grant", "author", "work"):
            self.assertIn(rows[1][field], text)
        for method in rows[1]["methods"]:
            self.assertIn(method["data"], text)
        self.assertEqual(json.loads(self.cli("--packet", "999", "--json", status=1)), [])

    def test_library_indexing_and_bounds(self):
        for prefix, section in (("P", "papers"), ("L", "literature"), ("D", "degrees")):
            with self.subTest(section=section):
                original = self.index[section]
                for i in (0, len(original) - 1):
                    query = f"{prefix}{i}"
                    record = lookup.study(self.index, query)
                    self.assertEqual(record["title"], original[i]["title"])
                    self.assertEqual(lookup.search_library(self.index, section, [query]), [record])
                for invalid in (prefix + "-1", prefix + str(len(original)), "X0"):
                    with self.assertRaises(ValueError):
                        lookup.study(self.index, invalid)

    def test_library_cli(self):
        cards = json.loads(self.cli("--library", "cards", "g5", "G7", "--json"))
        self.assertEqual([c["id"] for c in cards], ["G5", "G7"])
        results = json.loads(self.cli("--library", "degrees", "失能", "照护", "--json"))
        self.assertIn("D331", {r["ref"] for r in results})
        self.assertTrue(all("失能" in r["title"] and "照护" in r["title"] for r in results))
        self.assertIn("家庭医生", self.cli("--library", "papers", "P4", "--full"))
        self.assertIn(self.index["literature"][17]["title"], self.cli("--library", "literature", "L17"))
        self.cli("--manual", "--library", "cards", status=2)

    def test_manual_name_and_body(self):
        name = "did-skill.md"
        with ZipFile(lookup.ARCHIVE, "r") as archive:
            expected = archive.read("socialmedicineskills/" + name).decode("utf-8-sig")
        exact = json.loads(self.cli("--manual", name, "--full", "--json"))
        self.assertEqual([m["path"] for m in exact], [name])
        self.assertEqual(exact[0]["text"], expected)
        found = lookup.manuals(["双重差分"])
        self.assertIn(name, {m["path"] for m in found})
        self.assertTrue(all("text" not in m for m in found))
        self.assertEqual(lookup.manuals(["../SKILL.md"]), [])


if __name__ == "__main__":
    unittest.main()
