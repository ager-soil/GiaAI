import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import Gia


class GiaMemoryAndStreamingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "Gia"
        self.root.mkdir()
        self.root_patcher = patch.object(Gia, "MEMORY_ROOT", self.root)
        self.db_patcher = patch.object(
            Gia, "MEMORY_DB", self.root / "test_memory.sqlite3"
        )
        self.root_patcher.start()
        self.db_patcher.start()
        self.previous_last_id = Gia.last_id
        self.previous_client = Gia.client
        Gia.last_id = None
        Gia.client = None

    def tearDown(self):
        Gia.last_id = self.previous_last_id
        Gia.client = self.previous_client
        self.root_patcher.stop()
        self.db_patcher.stop()
        self.temp_dir.cleanup()

    def test_local_memory_round_trip(self):
        Gia.save_memory_message("user", "Hello Gia")
        Gia.save_memory_message("assistant", "Hello sir")

        messages = Gia.get_memory_messages()

        self.assertEqual(
            [(item["role"], item["content"]) for item in messages],
            [("user", "Hello Gia"), ("assistant", "Hello sir")],
        )

    def test_memory_import_does_not_require_api_key(self):
        with patch.object(Gia, "API_KEY", None), patch.dict(
            os.environ, {"GEMINI_API_KEY": ""}
        ):
            with self.assertRaisesRegex(RuntimeError, "Gemini API key not found"):
                Gia.get_client()

        # Local persistence remains usable even when online access is not configured.
        Gia.save_memory_message("user", "Local memory still works")
        self.assertEqual(Gia.get_memory_messages()[-1]["content"],
                         "Local memory still works")

    def test_failed_stream_does_not_replace_previous_interaction_id(self):
        def broken_stream():
            yield SimpleNamespace(
                event_type="interaction.created",
                interaction=SimpleNamespace(id="unfinished-id"),
            )
            raise RuntimeError("network interrupted")

        fake_client = SimpleNamespace(
            interactions=SimpleNamespace(create=lambda **kwargs: broken_stream())
        )
        Gia.last_id = "previous-completed-id"

        with patch.object(Gia, "get_client", return_value=fake_client):
            with self.assertRaisesRegex(RuntimeError, "network interrupted"):
                Gia.think_stream("hello", lambda chunk: None)

        self.assertEqual(Gia.last_id, "previous-completed-id")

    def test_completed_stream_updates_interaction_and_saves_reply(self):
        events = [
            SimpleNamespace(
                event_type="interaction.created",
                interaction=SimpleNamespace(id="new-interaction-id"),
            ),
            SimpleNamespace(
                event_type="step.delta",
                delta=SimpleNamespace(type="text", text="Hello "),
            ),
            SimpleNamespace(
                event_type="step.delta",
                delta=SimpleNamespace(type="text", text="sir."),
            ),
            SimpleNamespace(
                event_type="interaction.completed",
                interaction=SimpleNamespace(
                    id="new-interaction-id", status="completed"
                ),
            ),
        ]
        fake_client = SimpleNamespace(
            interactions=SimpleNamespace(create=lambda **kwargs: iter(events))
        )
        chunks = []

        with patch.object(Gia, "get_client", return_value=fake_client):
            answer = Gia.think_stream("hello", chunks.append)

        self.assertEqual(answer, "Hello sir.")
        self.assertEqual("".join(chunks), answer)
        self.assertEqual(Gia.last_id, "new-interaction-id")
        self.assertEqual(Gia.get_memory_messages()[-1]["content"], answer)


if __name__ == "__main__":
    unittest.main()
