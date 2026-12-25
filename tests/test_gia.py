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


    def test_personality_is_a_gentle_indian_ai_secretary(self):
        instruction = Gia.get_system_instruction().lower()
        self.assertIn("assistant role", instruction)
        self.assertIn("personal desktop ai character", instruction)
        self.assertIn("elegant maturity", instruction)
        self.assertIn("character presence", instruction)
        self.assertIn("indian-english", instruction)
        self.assertIn("soft-spoken", instruction)
        self.assertIn("affectionate gentleness", instruction)
        self.assertIn("romantic companion", instruction)
        self.assertIn("mature, consensual adult conversation", instruction)
        self.assertIn("non-graphic", instruction)
        self.assertIn("do not produce explicit", instruction)
        self.assertIn("do not impose romance", instruction)
        self.assertNotIn("do not engage in sexual content, explicit adult", instruction)

    def test_custom_personality_keeps_secretary_and_content_boundaries(self):
        Gia.set_personality_text("Be concise and professional.")
        instruction = Gia.get_system_instruction().lower()
        self.assertIn("be concise and professional", instruction)
        self.assertIn("capable, practical indian ai assistant", instruction)
        self.assertIn("romantic companion", instruction)
        self.assertIn("non-graphic", instruction)
        self.assertIn("do not generate explicit", instruction)

    def test_mood_is_internal_and_not_user_configurable(self):
        instruction = Gia.get_system_instruction().lower()
        self.assertIn("gia's internal mood", instruction)
        self.assertIn("user cannot set or tune it", instruction)
        self.assertIn("not human subjective feelings", instruction)
        self.assertFalse(hasattr(Gia, "set_feelings"))

    def test_voice_style_is_context_responsive_without_feelings_controls(self):
        style = Gia.get_voice_style()
        self.assertIn("Sulafat", style)
        self.assertIn("respond naturally to the current conversation", style)
        self.assertFalse(hasattr(Gia, "FEELING_MODES"))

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
                    )

        voice = captured["config"]["speech_config"]["voice_config"]["voice"]
        self.assertEqual(voice, "Sulafat")
        self.assertIn("distinctly feminine, soft, gentle and warm", captured["contents"][0]["parts"][0]["speech_metadata"]["style"])
        self.assertIn("elegant, mature composure", captured["contents"][0]["parts"][0]["speech_metadata"]["style"])


    def test_stream_speak_falls_back_when_audio_dependency_import_fails(self):
        with patch.dict(sys.modules, {"sounddevice": None}):
            with patch.object(Gia, "_speak_locally") as local_speech:
                Gia._GEMINI_TTS_QUOTA_EXHAUSTED = False
                Gia.stream_speak("শুভ সকাল!")

        local_speech.assert_called_once_with("শুভ সকাল!", None)

    def test_onecore_voice_selection_prefers_bengali_voice_for_bengali_text(self):
        heera = SimpleNamespace(
            display_name="Microsoft Heera - English (India)",
            language="en-IN",
            gender="FEMALE",
        )
        bengali = SimpleNamespace(
            display_name="Microsoft Bengali Female",
            language="bn-IN",
            gender="FEMALE",
        )
        selected = Gia._select_onecore_female_voice(
            [heera, bengali], "শুভ সকাল!"
        )
        self.assertIs(selected, bengali)

    def test_onecore_voice_selection_prefers_heera(self):
        heera = SimpleNamespace(
            display_name="Microsoft Heera - English (India)",
            language="en-IN",
            gender="FEMALE",
        )
        ravi = SimpleNamespace(
            display_name="Microsoft Ravi - English (India)",
            language="en-IN",
            gender="MALE",
        )
        selected = Gia._select_onecore_female_voice([ravi, heera])
        self.assertIs(selected, heera)

    def test_onecore_voice_selection_never_chooses_male_indian_voice(self):
        ravi = SimpleNamespace(
            display_name="Microsoft Ravi - English (India)",
            language="en-IN",
            gender="MALE",
        )
        self.assertIsNone(Gia._select_onecore_female_voice([ravi]))

    def test_autonomous_conversation_can_start_a_contextual_question(self):
        Gia.save_memory_message(
            "user", "I have been learning Python and building a desktop assistant."
        )
        captured = {}

        class FakeInteractions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(
                    output_text="What part of building your assistant has been most interesting lately?"
                )

        fake_client = SimpleNamespace(interactions=FakeInteractions())
        with patch.object(Gia, "get_client", return_value=fake_client):
            result = Gia.generate_autonomous_conversation()

        self.assertIn("What part", result)
        self.assertIn("building a desktop assistant", captured["input"])
        self.assertIn("initiate a natural conversation", captured["input"])
        self.assertIn("affectionate or", captured["input"])
        self.assertIn("never force romance", captured["input"])
        self.assertIn("one or two spoken sentences", captured["input"])

    def test_bengali_is_default_and_language_switching_is_supported(self):
        instruction = Gia.get_system_instruction().lower()
        self.assertIn("bengali is the default response and speaking language", instruction)
        self.assertIn("switch to hindi or english", instruction)
        self.assertIn("code-switching", instruction)
        self.assertIn("speak bengali by default", Gia.get_voice_style().lower())

    def test_startup_greeting_offers_contextual_work_in_bengali(self):
        Gia.save_memory_message("user", "I am building a Python desktop assistant.")
        captured = {}

        class FakeInteractions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(
                    output_text="শুভ সকাল! আজ কি আমরা Gia-র নতুন conversation feature-টি এগিয়ে নেব?"
                )

        with patch.object(
            Gia, "get_client",
            return_value=SimpleNamespace(interactions=FakeInteractions())
        ):
            greeting = Gia.generate_autonomous_conversation(occasion="greeting")

        self.assertIn("শুভ সকাল", greeting)
        self.assertIn("concrete useful thing", captured["input"])
        self.assertIn("Bengali is the default", captured["input"])
        self.assertIn("without the user's approval", captured["input"])

    def test_autonomous_conversation_rejects_unknown_occasion(self):
        with self.assertRaisesRegex(ValueError, "occasion"):
            Gia.generate_autonomous_conversation(occasion="surprise")

    def test_autonomous_conversation_can_choose_silence(self):
        fake_client = SimpleNamespace(
            interactions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(output_text="NO_COMMENT")
            )
        )
        with patch.object(Gia, "get_client", return_value=fake_client):
            self.assertEqual(Gia.generate_autonomous_conversation(), "")

    def test_music_analysis_uses_gemini_and_deletes_uploaded_sample(self):
        uploaded = SimpleNamespace(
            uri="https://files.example/music.wav",
            name="files/music-sample",
            mime_type="audio/wav",
        )
        captured = {}
        deleted = []

        class FakeFiles:
            def upload(self, file):
                self_path = Path(file)
                self.assert_exists = self_path.exists()
                captured["uploaded_bytes"] = self_path.read_bytes()
                return uploaded

            def delete(self, name):
                deleted.append(name)

        class FakeInteractions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(
                    output_text="A steady electronic beat plays under a soft synth melody."
                )

        fake_client = SimpleNamespace(
            files=FakeFiles(),
            interactions=FakeInteractions(),
        )

        with patch.object(Gia, "get_client", return_value=fake_client):
            result = Gia.analyze_music_audio(b"test-wav-audio")

        self.assertEqual(
            result,
            "A steady electronic beat plays under a soft synth melody.",
        )
        self.assertEqual(captured["model"], Gia.MUSIC_MODEL)
        self.assertEqual(captured["input"][1]["type"], "audio")
        self.assertEqual(captured["input"][1]["uri"], uploaded.uri)
        self.assertEqual(deleted, [uploaded.name])
        self.assertEqual(captured["uploaded_bytes"], b"test-wav-audio")

    def test_music_analysis_suppresses_no_comment_response(self):
        uploaded = SimpleNamespace(
            uri="https://files.example/music.wav",
            name="files/music-sample",
            mime_type="audio/wav",
        )
        fake_client = SimpleNamespace(
            files=SimpleNamespace(
                upload=lambda file: uploaded,
                delete=lambda name: None,
            ),
            interactions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(output_text="NO_COMMENT")
            ),
        )

        with patch.object(Gia, "get_client", return_value=fake_client):
            self.assertEqual(Gia.analyze_music_audio(b"test-wav-audio"), "")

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
