import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).parents[1] / "src" / "codex-usage"))
import codex_usage


class LatestRateLimitTest(unittest.TestCase):
    def write_session(
        self,
        home: Path,
        name: str,
        originator: str,
        timestamp: str,
        used_percent: float,
        resets_at: int,
        limit_id: str = "codex",
        limit_name: str | None = None,
    ) -> None:
        path = home / ".codex" / "sessions" / f"{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        events = [
            {
                "type": "session_meta",
                "payload": {"originator": originator},
            },
            {
                "timestamp": timestamp,
                "payload": {
                    "type": "token_count",
                    "rate_limits": {
                        "limit_id": limit_id,
                        "limit_name": limit_name,
                        "plan_type": "prolite",
                        "primary": {
                            "used_percent": used_percent,
                            "window_minutes": 10080,
                            "resets_at": resets_at,
                        },
                    },
                },
            },
        ]
        path.write_text("\n".join(json.dumps(event) for event in events) + "\n")

    def test_uses_newest_canonical_update_in_first_party_window(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            self.write_session(
                home,
                "codex",
                "codex-tui",
                "2026-07-13T16:54:07.061Z",
                45.0,
                1784487775,
            )
            self.write_session(
                home,
                "integration",
                "t3code_desktop",
                "2026-07-13T17:00:00.000Z",
                0.0,
                1784565759,
            )
            self.write_session(
                home,
                "same-account-integration",
                "t3code_desktop",
                "2026-07-13T17:03:00.000Z",
                47.0,
                1784487775,
            )
            self.write_session(
                home,
                "spark",
                "codex-tui",
                "2026-07-13T17:05:00.000Z",
                0.0,
                1784569359,
                limit_id="codex_bengalfox",
                limit_name="GPT-5.3-Codex-Spark",
            )

            with patch.object(codex_usage, "HOME", home):
                result = codex_usage.latest_rate_limit()

            self.assertIsNotNone(result)
            self.assertEqual(result["primary"]["used_percent"], 47.0)
            self.assertEqual(result["primary"]["resets_at"], 1784487775)


if __name__ == "__main__":
    unittest.main()
