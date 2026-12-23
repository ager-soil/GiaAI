import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import reminders


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "Gia"
        self.root.mkdir()
        self.root_patch = patch.object(reminders, "MEMORY_ROOT", self.root)
        self.db_patch = patch.object(
            reminders, "REMINDER_DB", self.root / "reminders.sqlite3"
        )
        self.root_patch.start()
        self.db_patch.start()

    def tearDown(self):
        self.root_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_parse_natural_language_reminder(self):
        now = datetime.now().astimezone().replace(
            hour=8, minute=0, second=0, microsecond=0
        )
        title, due = reminders.parse_reminder_text(
            "Remind me to call Rahul tomorrow at 9 AM", now=now
        )
        self.assertIn("call Rahul", title)
        self.assertEqual(due.hour, 9)
        self.assertGreater(due, now)

    def test_reject_reminder_without_time(self):
        with self.assertRaisesRegex(ValueError, "include a time"):
            reminders.parse_reminder_text(
                "Remind me to call Rahul tomorrow",
                now=datetime.now().astimezone(),
            )

    def test_create_list_complete_and_cancel(self):
        due = datetime.now().astimezone() + timedelta(hours=2)
        with patch.object(reminders, "_schedule_windows_task"):
            first = reminders.create_reminder("Water the plants", due)
            second = reminders.create_reminder("Check the oven", due)

        active = reminders.list_reminders()
        self.assertEqual({item["id"] for item in active}, {first, second})

        with patch.object(reminders, "_delete_task"):
            reminders.complete_reminder(first)
            reminders.cancel_reminder(second)

        self.assertEqual(reminders.list_reminders(), [])
        history = reminders.list_reminders(include_finished=True)
        self.assertEqual(
            {item["status"] for item in history}, {"completed", "cancelled"}
        )


if __name__ == "__main__":
    unittest.main()
