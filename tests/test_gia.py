import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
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
        self.personality_patcher = patch.object(
            Gia, "PERSONALITY_FILE", self.root / "personality.json"
        )
        self.root_patcher.start()
        self.db_patcher.start()
        self.personality_patcher.start()
        self.previous_last_id = Gia.last_id
        self.previous_client = Gia.client
        Gia.last_id = None
        Gia.client = None

    def tearDown(self):
        Gia.last_id = self.previous_last_id
        Gia.client = self.previous_client
        self.root_patcher.stop()
        self.db_patcher.stop()
        self.personality_patcher.stop()
        self.temp_dir.cleanup()


    def test_personality_supports_secretary_and_romantic_conversation(self):
        instruction = Gia.get_system_instruction().lower()
        self.assertIn("secretary role", instruction)
        self.assertIn("organized", instruction)
        self.assertIn("romance, relationships, and mature conversation", instruction)
        self.assertIn("girlfriend/boyfriend-style", instruction)
        self.assertIn("consenting adults", instruction)

    def test_custom_personality_keeps_core_romantic_conversation_range(self):
        Gia.set_personality_text("Be concise and professional.")
        instruction = Gia.get_system_instruction().lower()
        self.assertIn("be concise and professional", instruction)
        self.assertIn("core conversation range", instruction)
        self.assertIn("girlfriend/boyfriend-style dialogue", instruction)

    def test_gemini_tts_request_explicitly_selects_sulafat(self):
        audio_part = SimpleNamespace(
            inline_data=SimpleNamespace(data=b"\\x00\\x00")
        )
        response_chunk = SimpleNamespace(
            candidates=[SimpleNamespace(
                content=SimpleNamespace(parts=[audio_part])
            )]
        )
        captured = {}

        def fake_stream(**kwargs):
            captured.update(kwargs)
            return iter([response_chunk])

        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content_stream=fake_stream)
        )
        output = io.BytesIO()

        fake_modules = {
            "sounddevice": ModuleType("sounddevice"),
            "numpy": ModuleType("numpy"),
        }
        with patch.dict(sys.modules, fake_modules):
            with patch.object(Gia, "get_client", return_value=fake_client):
                Gia.stream_speak("Hello, I am Gia.", audio_output=output)

        self.assertEqual(
            captured["config"]["speech_config"]["voice_config"]["voice"],
            "Sulafat",
        )
        self.assertEqual(Gia.VOICE_NAME, "Sulafat")

    def test_speech_style_adapts_to_romantic_work_and_supportive_context(self):
        affectionate = Gia.select_speech_style(
            "I missed you and want a romantic conversation.",
            "It is lovely to talk with you again.",
        )
        professional = Gia.select_speech_style(
            "Help me debug this code and prepare the deployment.",
            "Let's inspect the error carefully.",
        )
        reassuring = Gia.select_speech_style(
            "I've been overwhelmed and stressed today.",
            "We can take this one step at a time.",
        )

        self.assertIn("affectionate", affectionate)
        self.assertIn("professional", professional)
        self.assertIn("reassuring", reassuring)
        self.assertIn("indian-english", affectionate)
        self.assertIn("smooth", professional)
        self.assertEqual(Gia.VOICE_NAME, "Sulafat")

    def test_tts_uses_only_sulafat_without_google_cloud_configuration(self):
        audio_part = SimpleNamespace(
            inline_data=SimpleNamespace(data=b"\\x00\\x00")
        )
        response_chunk = SimpleNamespace(
            candidates=[SimpleNamespace(
                content=SimpleNamespace(parts=[audio_part])
            )]
        )
        captured = {}

        def fake_stream(**kwargs):
            captured.update(kwargs)
            return iter([response_chunk])

        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content_stream=fake_stream)
        )
        fake_modules = {
            "sounddevice": ModuleType("sounddevice"),
            "numpy": ModuleType("numpy"),
        }

        with patch.dict(sys.modules, fake_modules):
            with patch.dict(os.environ, {
                "GOOGLE_CLOUD_PROJECT": "",
                "GIA_CUSTOM_VOICE_ID": "",
            }):
                with patch.object(Gia, "get_client", return_value=fake_client):
                    Gia.stream_speak(
                        "Hello, I am Gia.",
                        audio_output=io.BytesIO(),
                        style="warm and natural",
                    )

        voice = captured["config"]["speech_config"]["voice_config"]["voice"]
        self.assertEqual(voice, "Sulafat")
        self.assertIn("warm, smooth, naturally feminine", captured["contents"][0]["parts"][0]["speech_metadata"]["style"])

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
