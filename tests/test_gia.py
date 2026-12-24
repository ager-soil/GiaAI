import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import Gia
from startup import greeting_for_local_time


class GiaMemoryAndLocalAItests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "Gia"
        self.root.mkdir()
        self.root_patcher = patch.object(Gia, "MEMORY_ROOT", self.root)
        self.db_patcher = patch.object(Gia, "MEMORY_DB", self.root / "test_memory.sqlite3")
        self.personality_patcher = patch.object(
            Gia, "PERSONALITY_FILE", self.root / "personality.json"
        )
        self.root_patcher.start()
        self.db_patcher.start()
        self.personality_patcher.start()
        Gia.last_id = None

    def tearDown(self):
        self.root_patcher.stop()
        self.db_patcher.stop()
        self.personality_patcher.stop()
        self.temp_dir.cleanup()

    def test_local_memory_round_trip(self):
        Gia.save_memory_message("user", "Hello Gia")
        Gia.save_memory_message("assistant", "Hello sir")
        messages = Gia.get_memory_messages()
        self.assertEqual(
            [(item["role"], item["content"]) for item in messages],
            [("user", "Hello Gia"), ("assistant", "Hello sir")],
        )

    def test_local_personality_round_trip(self):
        Gia.set_personality_text("Be concise and kind.")
        self.assertEqual(Gia.get_personality_text(), "Be concise and kind.")

    def test_streamed_response_uses_local_adapter_and_saves_history(self):
        emitted = []
        def fake_response(messages, on_text):
            self.assertEqual(messages[0]["role"], "system")
            self.assertEqual(messages[-1], {"role": "user", "content": "hello"})
            on_text("Hello ")
            on_text("sir.")
            return "Hello sir."

        with patch.object(Gia, "stream_local_response", side_effect=fake_response):
            answer = Gia.think_stream("hello", emitted.append)

        self.assertEqual(answer, "Hello sir.")
        self.assertEqual("".join(emitted), answer)
        self.assertEqual(
            [(m["role"], m["content"]) for m in Gia.get_memory_messages()],
            [("user", "hello"), ("assistant", "Hello sir.")],
        )

    def test_image_analysis_is_explicitly_not_sent_to_a_service(self):
        with self.assertRaisesRegex(RuntimeError, "Local image understanding"):
            Gia.think_stream("Describe this", lambda _chunk: None, image_path="photo.png")
        self.assertEqual(Gia.get_memory_messages(), [])

    def test_local_time_greeting(self):
        self.assertEqual(greeting_for_local_time(datetime(2026, 1, 1, 8)), "Good morning, sir.")
        self.assertEqual(greeting_for_local_time(datetime(2026, 1, 1, 14)), "Good afternoon, sir.")
        self.assertEqual(greeting_for_local_time(datetime(2026, 1, 1, 19)), "Good evening, sir.")
        self.assertEqual(greeting_for_local_time(datetime(2026, 1, 1, 23)), "Good night, sir.")


if __name__ == "__main__":
    unittest.main()
