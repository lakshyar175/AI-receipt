import tempfile
import unittest
from pathlib import Path
from indexer.engine import RepoIndexEngine


class TestRepoIndexer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)

        # Create realistic sample files
        (self.repo / "auth.py").write_text(
            'def verify_jwt_token(token: str) -> dict:\n'
            '    """Validates bearer token for user session."""\n'
            '    return {"user": "riya", "valid": True}\n',
            encoding="utf-8",
        )
        (self.repo / "billing.py").write_text(
            'def calculate_carbon_emissions(tokens: int, grid_factor: float = 0.475) -> float:\n'
            '    kwh = tokens * 0.0000004\n'
            '    return kwh * grid_factor\n',
            encoding="utf-8",
        )
        # Noise folder that MUST be ignored
        ignored = self.repo / "node_modules" / "pkg"
        ignored.mkdir(parents=True)
        (ignored / "junk.js").write_text("function calculate_carbon_emissions() {}", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_index_and_ignore_rules(self):
        engine = RepoIndexEngine(str(self.repo))
        res = engine.build_or_update()

        self.assertEqual(res["index"]["total_files"], 2)
        self.assertEqual(res["stats"]["indexed"], 2)
        self.assertNotIn("node_modules/pkg/junk.js", res["index"]["files"])

    def test_incremental_caching(self):
        engine = RepoIndexEngine(str(self.repo))
        engine.build_or_update()

        # Second run with no file changes should hit cache
        res2 = engine.build_or_update()
        self.assertEqual(res2["stats"]["indexed"], 0)
        self.assertEqual(res2["stats"]["cached"], 2)

        # Modify one file -> only 1 file re-indexed
        (self.repo / "auth.py").write_text(
            "def verify_jwt_token(token: str):\n    return False\n",
            encoding="utf-8",
        )
        res3 = engine.build_or_update()
        self.assertEqual(res3["stats"]["indexed"], 1)
        self.assertEqual(res3["stats"]["cached"], 1)

    def test_semantic_and_symbol_search(self):
        engine = RepoIndexEngine(str(self.repo))
        engine.build_or_update()

        results = engine.search("how are carbon emissions calculated from tokens")
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["file_path"], "billing.py")
        self.assertEqual(results[0]["symbol"], "calculate_carbon_emissions")


if __name__ == "__main__":
    unittest.main()