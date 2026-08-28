import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from eyob_call.parser import parse_intent


TZ = "Africa/Addis_Ababa"


class ParserTests(unittest.TestCase):
    def test_relative_minutes(self) -> None:
        now = datetime(2026, 8, 28, 12, 0, tzinfo=ZoneInfo(TZ))
        parsed = parse_intent("remind me in 10 minutes to drink water", TZ, now=now)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.kind, "reminder")
        self.assertEqual(parsed.when, datetime(2026, 8, 28, 12, 10, tzinfo=ZoneInfo(TZ)))
        self.assertIn("drink water", parsed.title.lower())

    def test_alarm_keyword(self) -> None:
        now = datetime(2026, 8, 28, 12, 0, tzinfo=ZoneInfo(TZ))
        parsed = parse_intent("alarm in 2 hours gym", TZ, now=now)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.kind, "alarm")
        self.assertEqual(parsed.repeat_seconds, 300)
        self.assertEqual(parsed.when.hour, 14)

    def test_ignores_small_talk(self) -> None:
        self.assertIsNone(parse_intent("hello how are you", TZ))


if __name__ == "__main__":
    unittest.main()
