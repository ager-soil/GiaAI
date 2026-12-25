import json
import os
import io
import tempfile
import wave
import psutil
import queue
import re
import sys
import threading
import time
import uuid

from PySide6.QtCore import QByteArray, QEvent, QPoint, QPointF, QRectF, Qt, QThread, QTimer, Signal, QUrl
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap, QPen, QBrush,
    QLinearGradient, QRadialGradient, QPainterPath
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtMultimedia import QCamera, QImageCapture, QMediaCaptureSession, QMediaDevices
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QMessageBox,
    QPushButton,
    QToolButton,
    QInputDialog,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QGraphicsDropShadowEffect,
)



# --------------------------------------------------
# GIA COLOR THEME — CALM AGRITECH
# --------------------------------------------------

COLORS = {
    "background": "#050B10",
    "surface": "#0B151D",
    "surface_soft": "#101F29",
    "forest": "#55E6C1",
    "sage": "#6E9B91",
    "teal": "#35D6C2",
    "text": "#E4F2F1",
    "muted": "#829AA3",
    "border": "#1B3440",
    "user_bubble": "#102A32",
    "thinking": "#E8B66A",
    "speaking": "#61B8F4",
}


# --------------------------------------------------
# MATERIAL-STYLE ICONS
# Render compact SVG icons locally; no external icon package required.
# --------------------------------------------------

MATERIAL_ICONS = {
    "attach": '<path d="M16.5 6.5 8.9 14.1a3 3 0 0 1-4.2-4.2l8.1-8.1a4.5 4.5 0 0 1 6.4 6.4l-8.5 8.5a6 6 0 0 1-8.5-8.5l7.8-7.8"/>',
    "mic": '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8"/>',
    "send": '<path d="M22 2 11 13"/><path d="m22 2-7 20-4-9-9-4Z"/>',
    "close": '<path d="m18 6-12 12M6 6l12 12"/>',
    "clear": '<path d="M3 6h18M8 6V4h8v2m3 0-.9 14H5.9L5 6m4 4v7m6-7v7"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    "events": '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M8 14h3m-3 3h7"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 2.9-.2-.1a1.7 1.7 0 0 0-1.9.2l-.2.1h-3.4l-.1-.2a1.7 1.7 0 0 0-1.7-1l-.2.1-2.9-1.7.1-.2a1.7 1.7 0 0 0-.2-1.9l-.1-.2v-3.4l.2-.1a1.7 1.7 0 0 0 1-1.7l-.1-.2 1.7-2.9.2.1a1.7 1.7 0 0 0 1.9-.2l.2-.1h3.4l.1.2a1.7 1.7 0 0 0 1.7 1l.2-.1 2.9 1.7-.1.2a1.7 1.7 0 0 0 .2 1.9l.1.2v3.4Z'
}


def material_icon(name, color="#174D3A", size=24):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
        'viewBox="0 0 24 24" fill="none" stroke="' + color + '" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        + MATERIAL_ICONS[name] + '</svg>'
    )
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


# --------------------------------------------------
# MUSIC AWARENESS — WINDOWS WASAPI LOOPBACK
# Captures output audio only; it never opens the microphone.
# --------------------------------------------------

class MusicMonitorWorker(QThread):
    music_update = Signal(bool, float, bool)
    unavailable = Signal(str)
    audio_sample_ready = Signal(bytes)

    SAMPLE_RATE = 22050
    SAMPLE_SECONDS = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._sample_requested = threading.Event()

    def stop(self):
        self._stop_event.set()

    def request_sample(self):
        """Request one short sample; capture is performed by the loopback thread."""
        self._sample_requested.set()

    def _encode_sample(self, chunks, np):
        audio = np.concatenate(chunks, axis=0)
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)
        pcm = np.clip(audio, -1.0, 1.0)
        pcm = (pcm * 32767).astype(np.int16)
        output = io.BytesIO()
        with wave.open(output, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(self.SAMPLE_RATE)
            wav_file.writeframes(pcm.tobytes())
        return output.getvalue()

    def run(self):
        try:
            import soundcard as sc
            import numpy as np

            speaker = sc.default_speaker()
            if speaker is None:
                raise RuntimeError("Windows has no default audio output device.")

            # SoundCard exposes speaker loopback as a virtual microphone.
            # This is system playback capture, not the physical microphone.
            loopback = sc.get_microphone(speaker.name, include_loopback=True)
            noise_floor = 0.0012
            active_seconds = 0.0
            quiet_seconds = 0.0
            was_active = False
            envelope = 0.0
            previous_envelope = 0.0
            last_beat = 0.0
            sample_chunks = None
            sample_frames = 0
            target_sample_frames = self.SAMPLE_RATE * self.SAMPLE_SECONDS

            with loopback.recorder(
                samplerate=self.SAMPLE_RATE, blocksize=2048
            ) as recorder:
                while not self._stop_event.is_set():
                    audio = recorder.record(numframes=2048)
                    if audio is None or not len(audio):
                        continue
                    level = float(np.sqrt(np.mean(np.square(audio))))
                    envelope += (level - envelope) * (0.42 if level > envelope else 0.16)
                    now = time.monotonic()
                    if not was_active:
                        noise_floor = min(0.012, noise_floor * 0.995 + level * 0.005)
                    threshold = max(0.0018, noise_floor * 2.6)
                    if envelope > threshold:
                        active_seconds += 2048 / self.SAMPLE_RATE
                        quiet_seconds = 0.0
                    else:
                        quiet_seconds += 2048 / self.SAMPLE_RATE
                        active_seconds = max(0.0, active_seconds - 0.05)
                    if not was_active and active_seconds >= 0.38:
                        was_active = True
                    elif was_active and quiet_seconds >= 1.8:
                        was_active = False
                        active_seconds = 0.0
                        sample_chunks = None
                        sample_frames = 0

                    if not was_active:
                        self._sample_requested.clear()
                    elif self._sample_requested.is_set() and sample_chunks is None:
                        self._sample_requested.clear()
                        sample_chunks = []
                        sample_frames = 0

                    if was_active and sample_chunks is not None:
                        sample_chunks.append(audio.copy())
                        sample_frames += len(audio)
                        if sample_frames >= target_sample_frames:
                            try:
                                sample_bytes = self._encode_sample(sample_chunks, np)
                                self.audio_sample_ready.emit(sample_bytes)
                            finally:
                                sample_chunks = None
                                sample_frames = 0

                    rise = envelope - previous_envelope
                    beat = (was_active and rise > max(0.0012, envelope * 0.22)
                            and now - last_beat > 0.28)
                    if beat:
                        last_beat = now
                    previous_envelope = envelope
                    self.music_update.emit(was_active, min(1.0, envelope * 22.0), beat)

        except Exception as error:
            if not self._stop_event.is_set():
                self.unavailable.emit(str(error))


class MusicAnalysisWorker(QThread):
    analysis_ready = Signal(str)
    failed = Signal(str)

    def __init__(self, audio_bytes, parent=None):
        super().__init__(parent)
        self.audio_bytes = audio_bytes

    def run(self):
        try:
            from Gia import analyze_music_audio
            observation = analyze_music_audio(self.audio_bytes)
            if observation:
                self.analysis_ready.emit(observation)
        except Exception as error:
            self.failed.emit(str(error))


class VibeCommentWorker(QThread):
    comment_ready = Signal(str)
    failed = Signal(str)

    def __init__(self, phrase, parent=None):
        super().__init__(parent)
        self.phrase = phrase

    def run(self):
        try:
            from Gia import stream_speak
            self.comment_ready.emit(self.phrase)
            stream_speak(self.phrase)
        except Exception as error:
            self.failed.emit(str(error))


class StartupGreetingWorker(QThread):
    greeting_ready = Signal(str)
    status_changed = Signal(str)
    failed = Signal(str)
    speech_failed = Signal(str)

    def run(self):
        try:
            from Gia import generate_autonomous_conversation, stream_speak
            try:
                greeting = generate_autonomous_conversation(occasion="greeting")
            except Exception as error:
                greeting = "Good morning! What would you like us to work on today?"
                self.failed.emit(f"Greeting generation failed; using offline greeting: {error}")
            if not greeting:
                greeting = "শুভেচ্ছা! আজ কী নিয়ে একসঙ্গে কাজ শুরু করব?"
            self.greeting_ready.emit(greeting)
            self.status_changed.emit("Speaking")
            try:
                stream_speak(greeting)
            except Exception as error:
                self.speech_failed.emit(str(error))
        except Exception as error:
            self.speech_failed.emit(str(error))
        finally:
            self.status_changed.emit("Idle")


class AutonomousCommentWorker(QThread):
    comment_ready = Signal(str)
    status_changed = Signal(str)
    failed = Signal(str)

    def run(self):
        try:
            from Gia import generate_autonomous_conversation, stream_speak
            comment = generate_autonomous_conversation()
            if not comment:
                return
            self.comment_ready.emit(comment)
            self.status_changed.emit("Speaking")
            stream_speak(comment)
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.status_changed.emit("Idle")


# --------------------------------------------------
# BACKGROUND WORKER
# Streams text and queues sentence-sized TTS jobs.
# Audio generation/playback runs alongside text generation.
# --------------------------------------------------



class WebcamDialog(QDialog):
    """Explicit, user-started webcam preview and one-shot image capture."""

    image_captured = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gia · Webcam")
        self.setMinimumSize(640, 460)
        self.setStyleSheet("""
            QDialog { background:#071119; color:#E4F2F1; }
            QLabel { color:#CDE5E2; }
            QPushButton { color:#E4F2F1;background:#17343E;
                border:1px solid #397A78;border-radius:8px;padding:8px 12px; }
            QPushButton:hover { background:#1B4148; }
        """)
        layout = QVBoxLayout(self)
        note = QLabel(
            "Camera is active only while this window is open. "
            "Gia receives a still image only when you choose Capture for Gia."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.video_widget = QVideoWidget(self)
        layout.addWidget(self.video_widget, 1)
        actions = QHBoxLayout()
        self.capture_button = QPushButton("Capture for Gia")
        self.close_button = QPushButton("Close camera")
        actions.addWidget(self.capture_button)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)

        devices = QMediaDevices.videoInputs()
        if not devices:
            raise RuntimeError("No webcam was detected by Windows.")
        self.camera = QCamera(devices[0], self)
        self.capture_session = QMediaCaptureSession(self)
        self.image_capture = QImageCapture(self)
        self.capture_session.setCamera(self.camera)
        self.capture_session.setVideoOutput(self.video_widget)
        self.capture_session.setImageCapture(self.image_capture)
        self.image_capture.imageSaved.connect(self.on_image_saved)
        self.image_capture.errorOccurred.connect(self.on_capture_error)
        self.capture_button.clicked.connect(self.capture_for_gia)
        self.close_button.clicked.connect(self.reject)
        self._capture_path = None
        self.camera.start()

    def capture_for_gia(self):
        if self._capture_path:
            return
        descriptor, path = tempfile.mkstemp(prefix="gia_webcam_", suffix=".jpg")
        os.close(descriptor)
        os.unlink(path)
        self._capture_path = path
        self.capture_button.setEnabled(False)
        self.capture_button.setText("Capturing…")
        capture_id = self.image_capture.captureToFile(path)
        if capture_id < 0:
            self._capture_path = None
            self.capture_button.setEnabled(True)
            self.capture_button.setText("Capture for Gia")
            QMessageBox.warning(self, "Webcam", "The camera could not capture an image.")

    def on_image_saved(self, capture_id, path):
        self.camera.stop()
        self.image_captured.emit(path)
        self.accept()

    def on_capture_error(self, capture_id, error, error_string):
        self._capture_path = None
        self.capture_button.setEnabled(True)
        self.capture_button.setText("Capture for Gia")
        QMessageBox.warning(self, "Webcam capture failed", error_string)

    def accept(self):
        self.camera.stop()
        super().accept()

    def reject(self):
        self.camera.stop()
        super().reject()

    def closeEvent(self, event):
        self.camera.stop()
        super().closeEvent(event)


class GiaWorker(QThread):
    status_changed = Signal(str)
    speech_level = Signal(float)
    user_message_received = Signal(str)
    typing_started = Signal()
    text_chunk_received = Signal(str)
    response_finished = Signal()
    error_occurred = Signal(str)

    def __init__(self, mode, message="", image_path=None):
        super().__init__()
        self.mode = mode
        self.message = message
        self.image_path = image_path

    def run(self):
        audio_queue = queue.Queue()
        audio_errors = []
        audio_thread = None
        typing_started = False

        try:
            # Import inside the worker so the GUI can initialize safely.
            from Gia import listen, think_stream, stream_speak

            if self.mode == "voice":
                self.status_changed.emit("Listening")
                user_text = listen()

                if not user_text or not user_text.strip():
                    raise RuntimeError(
                        "I couldn't hear any speech. Please try again."
                    )

                user_text = user_text.strip()
                self.user_message_received.emit(user_text)
            elif self.mode == "voice_chat":
                user_text = self.message.strip()
                if not user_text:
                    raise RuntimeError("I couldn't detect any speech. Please try again.")
            else:
                user_text = self.message.strip()

            self.status_changed.emit("Thinking")
            self.typing_started.emit()
            typing_started = True

            # Keep one audio device stream open and play multi-sentence batches.
            # This avoids reopening the device for every sentence and reduces
            # gaps caused by starting a separate TTS request for each line.
            def drain_audio_queue():
                while True:
                    item = audio_queue.get()
                    if item is None:
                        break

            def play_queued_batches():
                while True:
                    item = audio_queue.get()
                    if item is None:
                        break
                    batch = item

                    try:
                        self.status_changed.emit("Speaking")
                        stream_speak(
                            batch,
                            audio_level_callback=self.speech_level.emit,
                        )
                    except Exception as error:
                        audio_errors.append(str(error))
                    finally:
                        self.status_changed.emit("Thinking")

            audio_thread = threading.Thread(
                target=play_queued_batches,
                name="GiaAudioStream",
                daemon=False
            )
            audio_thread.start()

            text_buffer = ""
            pending_sentences = []

            def queue_speech_batch(force=False):
                nonlocal pending_sentences
                if not pending_sentences:
                    return

                batch_text = " ".join(pending_sentences).strip()
                if force or pending_sentences:
                    audio_queue.put(batch_text)
                    pending_sentences = []

            def receive_text_chunk(chunk):
                nonlocal text_buffer

                self.text_chunk_received.emit(chunk)
                text_buffer += chunk

                while True:
                    match = re.search(r"(?<=[.!?])\s+", text_buffer)
                    if not match:
                        break

                    sentence = text_buffer[:match.start()].strip()
                    text_buffer = text_buffer[match.end():]

                    if sentence:
                        pending_sentences.append(sentence)
                        queue_speech_batch()

            think_stream(user_text, receive_text_chunk, self.image_path)

            if text_buffer.strip():
                pending_sentences.append(text_buffer.strip())
            queue_speech_batch(force=True)

        except Exception as error:
            self.error_occurred.emit(str(error))

        finally:
            # Always clear the typing state, including API and transcription errors.
            if typing_started:
                self.response_finished.emit()

            if audio_thread is not None:
                # The sentinel is FIFO: every queued speech batch is played
                # before the audio worker exits. Never time out and discard
                # paragraphs that are still waiting to be spoken.
                audio_queue.put(None)
                audio_thread.join()

            if audio_errors:
                self.error_occurred.emit(
                    "The text response was received, but speech playback "
                    f"encountered an issue: {audio_errors[0]}"
                )


# --------------------------------------------------


class RecordingWorker(QThread):
    recording_started = Signal()
    transcription_ready = Signal(str)
    error_occurred = Signal(str)

    def __init__(self):
        super().__init__()
        self._stop_event = threading.Event()
        self._audio_queue = queue.Queue()

    def stop_recording(self):
        self._stop_event.set()

    def run(self):
        try:
            import sounddevice as sd

            def receive_audio(indata, frames, time_info, status):
                self._audio_queue.put(indata.copy())

            chunks = []
            with sd.InputStream(
                samplerate=16000, channels=1, dtype="int16",
                callback=receive_audio, blocksize=0
            ):
                self.recording_started.emit()
                while not self._stop_event.is_set():
                    try:
                        chunks.append(self._audio_queue.get(timeout=0.1))
                    except queue.Empty:
                        continue
                while True:
                    try:
                        chunks.append(self._audio_queue.get_nowait())
                    except queue.Empty:
                        break

            if not chunks:
                raise RuntimeError("No audio was captured. Please try again.")

            import numpy as np
            import soundfile as sf
            import io
            audio = np.concatenate(chunks, axis=0)
            wav = io.BytesIO()
            sf.write(wav, audio, 16000, format="WAV", subtype="PCM_16")

            from Gia import transcribe_audio_bytes
            transcript = transcribe_audio_bytes(wav.getvalue())
            if not transcript:
                raise RuntimeError("I couldn't detect any speech. Please try again.")
            self.transcription_ready.emit(transcript)

        except Exception as error:
            self.error_occurred.emit(str(error))


class LiveVoiceChatWorker(QThread):
    """Native Gemini Live audio session; no speech-to-text or text-to-speech pipeline."""

    status_changed = Signal(str)
    speech_level = Signal(float)
    session_ready = Signal()
    error_occurred = Signal(str)

    def __init__(self, system_instruction, parent=None):
        super().__init__(parent)
        self.system_instruction = system_instruction
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        import asyncio
        try:
            asyncio.run(self._run_session())
        except Exception as error:
            if not self._stop_event.is_set():
                self.error_occurred.emit(str(error))

    async def _run_session(self):
        import asyncio
        import sounddevice as sd
        import numpy as np
        from google.genai import types
        from Gia import get_client, LIVE_MODEL, LIVE_VOICE_NAME

        loop = asyncio.get_running_loop()
        audio_queue = asyncio.Queue(maxsize=32)

        def enqueue_audio(payload):
            if audio_queue.full():
                try:
                    audio_queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            audio_queue.put_nowait(payload)

        def microphone_callback(indata, frames, time_info, status):
            try:
                loop.call_soon_threadsafe(enqueue_audio, bytes(indata))
            except RuntimeError:
                pass

        self.status_changed.emit("Connecting to Gia voice chat")
        with sd.RawInputStream(
            samplerate=16000, channels=1, dtype="int16",
            blocksize=1600, callback=microphone_callback,
        ), sd.RawOutputStream(
            samplerate=24000, channels=1, dtype="int16", blocksize=0,
        ) as output_stream:
            config = {
                "response_modalities": ["AUDIO"],
                "system_instruction": self.system_instruction,
                "speech_config": {
                    "voice_config": {
                        "prebuilt_voice_config": {
                            "voice_name": LIVE_VOICE_NAME
                        }
                    }
                },
            }
            client = get_client()
            async with client.aio.live.connect(
                model=LIVE_MODEL, config=config,
            ) as session:
                self.session_ready.emit()
                self.status_changed.emit("Listening")

                async def send_microphone_audio():
                    while not self._stop_event.is_set():
                        try:
                            payload = await asyncio.wait_for(
                                audio_queue.get(), timeout=0.2
                            )
                        except asyncio.TimeoutError:
                            continue
                        await session.send_realtime_input(
                            audio=types.Blob(
                                data=payload, mime_type="audio/pcm;rate=16000"
                            )
                        )

                async def receive_gia_audio():
                    # The GenAI SDK's receive() iterator ends after one completed
                    # model turn. Re-enter it on the same session for every turn;
                    # otherwise the microphone sender keeps running but no later
                    # Gia responses are ever consumed.
                    while not self._stop_event.is_set():
                        received_anything = False
                        async for response in session.receive():
                            received_anything = True
                            server_content = getattr(response, "server_content", None)
                            if server_content is None:
                                continue
                            if getattr(server_content, "interrupted", False):
                                self.speech_level.emit(0.0)
                                self.status_changed.emit("Listening")
                            model_turn = getattr(server_content, "model_turn", None)
                            if model_turn is not None:
                                for part in getattr(model_turn, "parts", []) or []:
                                    inline_data = getattr(part, "inline_data", None)
                                    audio_data = (
                                        getattr(inline_data, "data", None)
                                        if inline_data is not None else None
                                    )
                                    if not audio_data:
                                        continue
                                    self.status_changed.emit("Speaking")
                                    try:
                                        samples = np.frombuffer(audio_data, dtype=np.int16)
                                        if samples.size:
                                            rms = float(np.sqrt(np.mean(
                                                np.square(samples.astype(np.float32))
                                            )))
                                            self.speech_level.emit(min(1.0, rms / 9000.0))
                                    except Exception:
                                        pass
                                    await asyncio.to_thread(output_stream.write, audio_data)
                            if getattr(server_content, "turn_complete", False):
                                self.speech_level.emit(0.0)
                                self.status_changed.emit("Listening")
                        if not self._stop_event.is_set():
                            # Avoid a tight loop if the server closes a receive
                            # iterator without yielding a turn-complete message.
                            await asyncio.sleep(0.02 if received_anything else 0.1)

                sender = asyncio.create_task(send_microphone_audio())
                receiver = asyncio.create_task(receive_gia_audio())
                stop_waiter = asyncio.create_task(
                    asyncio.to_thread(self._stop_event.wait)
                )
                done, pending = await asyncio.wait(
                    {sender, receiver, stop_waiter},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if stop_waiter not in done:
                    for task in done:
                        await task
                    raise RuntimeError(
                        "The Gemini Live connection ended unexpectedly."
                    )
                for task in (sender, receiver):
                    if not task.done():
                        task.cancel()
                await asyncio.gather(sender, receiver, return_exceptions=True)
                if not stop_waiter.done():
                    stop_waiter.cancel()
                self.speech_level.emit(0.0)


# CENTRAL MODEL SPACE
# Reserved for Gia's future 3D holographic model. No placeholder avatar.
# --------------------------------------------------


class CharacterControlRail(QFrame):
    """Lightweight animated connection rail for Gia's character controls."""

    ACCENTS = {
        "Character profile": "#55E6C1",
        "Memory": "#63B9F4",
        "Personality": "#B58AF5",
        "Feelings": "#E8799A",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("characterControlRail")
        self.setMinimumWidth(218)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._particle_phase = 0.0
        self._particle_timer = QTimer(self)
        self._particle_timer.setInterval(40)
        self._particle_timer.timeout.connect(self._advance_particles)
        self._particle_timer.start()

    def _advance_particles(self):
        self._particle_phase = (self._particle_phase + 0.025) % 1.0
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        buttons = [
            button for button in self.findChildren(QPushButton)
            if button.text() in self.ACCENTS and button.isVisible()
        ]
        if not buttons:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        centers = [(button, button.geometry().center().y()) for button in buttons]
        centers.sort(key=lambda item: item[1])
        spine_x = 12
        first_y = centers[0][1]
        last_y = centers[-1][1]
        middle_y = (first_y + last_y) / 2

        # Shared trunk and short lead pointing from the controls toward Gia.
        painter.setPen(QPen(QColor("#397C83"), 1.5))
        painter.drawLine(spine_x, first_y, spine_x, last_y)
        painter.setPen(QPen(QColor("#55E6C1"), 1.8))
        painter.drawLine(0, int(middle_y), spine_x, int(middle_y))

        # Four independent colored branches, one for each control.
        for index, (button, center_y) in enumerate(centers):
            accent = QColor(self.ACCENTS[button.text()])
            branch_end = max(spine_x + 8, button.geometry().left() - 8)

            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 165), 1.6))
            painter.drawLine(spine_x, center_y, branch_end, center_y)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(accent))
            painter.drawEllipse(QPointF(spine_x, center_y), 3.0, 3.0)
            painter.drawEllipse(QPointF(branch_end, center_y), 2.4, 2.4)

            # A small moving particle travels along each branch.
            progress = (self._particle_phase + index * 0.31) % 1.0
            particle_x = spine_x + (branch_end - spine_x) * progress
            painter.setBrush(QBrush(QColor(accent.red(), accent.green(), accent.blue(), 225)))
            painter.drawEllipse(QPointF(particle_x, center_y), 2.2, 2.2)

        # A subtle pulse on the shared line reinforces the connection to Gia.
        pulse_y = first_y + (last_y - first_y) * self._particle_phase
        painter.setBrush(QBrush(QColor("#8AF5DF")))
        painter.drawEllipse(QPointF(spine_x, pulse_y), 2.0, 2.0)
        painter.end()



class CharacterSpineOverlay(QWidget):
    """Draw the shared character-control spine across the stage to Gia's emitter."""

    def __init__(self, stage, rail, avatar_view):
        super().__init__(stage)
        self.stage = stage
        self.rail = rail
        self.avatar_view = avatar_view
        self._phase = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        # QWebEngineView uses a separately composited surface; keep this transparent
        # overlay above it so the control spine remains visible across the hologram.
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, True)
        self.setGeometry(stage.rect())
        stage.installEventFilter(self)
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._advance)
        self._timer.start()
        self.show()
        self.raise_()

    def eventFilter(self, watched, event):
        if watched is self.stage and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.stage.rect())
            self.raise_()
        return super().eventFilter(watched, event)

    def _advance(self):
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def paintEvent(self, event):
        buttons = [
            button for button in self.rail.findChildren(QPushButton)
            if button.text() in CharacterControlRail.ACCENTS and button.isVisible()
        ]
        if len(buttons) != 4 or not self.avatar_view.isVisible():
            return

        centers = [button.mapTo(self, button.rect().center()) for button in buttons]
        middle_y = sum(point.y() for point in centers) / len(centers)
        source = self.rail.mapTo(self, QPoint(12, round(middle_y)))
        target = self.avatar_view.mapTo(
            self, QPoint(self.avatar_view.width() // 2, round(self.avatar_view.height() * .93))
        )

        path = QPainterPath(QPointF(source))
        horizontal_span = source.x() - target.x()
        path.cubicTo(
            source.x() - horizontal_span * .34, source.y() + 2,
            target.x() + horizontal_span * .10, target.y() - 92,
            target.x(), target.y()
        )

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # This is the control/data connection, not the hologram projection beam.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(30, 190, 205, 24), 13))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(65, 218, 210, 92), 3.2))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(175, 255, 239, 185), 1.15))
        painter.drawPath(path)

        pulse = path.pointAtPercent(self._phase)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(105, 255, 231, 45)))
        painter.drawEllipse(pulse, 7.0, 7.0)
        painter.setBrush(QBrush(QColor(190, 255, 245, 235)))
        painter.drawEllipse(pulse, 2.5, 2.5)
        painter.setBrush(QBrush(QColor(90, 245, 225, 105)))
        painter.drawEllipse(QPointF(target), 5.0, 5.0)
        painter.end()


# MAIN WINDOW
# --------------------------------------------------

class GiaWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Gia — Personal AI Assistant")
        self.setMinimumSize(1080, 640)
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        if available:
            self.resize(
                min(1540, max(1080, available.width() - 40)),
                min(900, max(640, available.height() - 80))
            )
        else:
            self.resize(1440, 820)

        self.worker = None
        self.recording_worker = None
        self.live_voice_worker = None
        self.is_recording = False
        self._pending_voice_transcript = None
        self.recording_mode = None
        self._pending_screen_image_path = None
        self.autonomous_comment_worker = None
        self.next_autonomous_comment_at = time.monotonic() + 1800
        self.startup_greeting_worker = None
        self.active_gia_message = None
        self.typing_dots = 0
        self.selected_image_path = None
        self._close_when_worker_finishes = False

        self.typing_timer = QTimer(self)
        self.typing_timer.setInterval(350)
        self.typing_timer.timeout.connect(self.animate_typing_indicator)

        self.build_interface()
        self.set_status("Idle")

        self.music_active = False
        self.music_level = 0.0
        self.music_started_at = None
        self.last_music_analysis_at = 0.0
        self.music_analysis_pending = False
        self.music_analysis_worker = None
        self.vibe_comment_worker = None
        self.music_enabled = True
        self.music_monitor = MusicMonitorWorker(self)
        self.music_monitor.music_update.connect(self.on_music_update)
        self.music_monitor.audio_sample_ready.connect(self.on_music_sample_received)
        self.music_monitor.unavailable.connect(self.on_music_monitor_unavailable)
        self.music_monitor.start()
        self.vibe_comment_timer = QTimer(self)
        self.vibe_comment_timer.setInterval(1000)
        self.vibe_comment_timer.timeout.connect(self.maybe_analyze_music)
        self.vibe_comment_timer.start()

        # Gia may occasionally initiate a short, context-grounded remark,
        # but only while the application is genuinely idle.
        self.autonomous_comment_timer = QTimer(self)
        self.autonomous_comment_timer.setInterval(60000)
        self.autonomous_comment_timer.timeout.connect(self.maybe_autonomous_comment)
        self.autonomous_comment_timer.start()
        QTimer.singleShot(1200, self.deliver_startup_greeting)

    def deliver_startup_greeting(self):
        """Generate a personalised English greeting and useful work invitation."""
        self.startup_greeting_worker = StartupGreetingWorker(self)
        self.startup_greeting_worker.greeting_ready.connect(
            self.on_startup_greeting_ready
        )
        self.startup_greeting_worker.status_changed.connect(self.set_status)
        self.startup_greeting_worker.failed.connect(
            lambda error: print(f"Gia startup greeting notice: {error}")
        )
        self.startup_greeting_worker.speech_failed.connect(
            self.on_startup_greeting_speech_failed
        )
        self.startup_greeting_worker.finished.connect(
            lambda: setattr(self, "startup_greeting_worker", None)
        )
        self.startup_greeting_worker.start()

    def on_startup_greeting_speech_failed(self, error):
        """Tell the user when the startup greeting could not be played."""
        QMessageBox.warning(
            self,
            "Gia couldn't speak",
            "Gia displayed the startup greeting, but audio playback failed. "
            "Check your audio output and installed speech voices, then review "
            "this error detail:\n\n" + error,
        )

    def on_startup_greeting_ready(self, greeting):
        self.add_message("Gia", greeting)
        try:
            from Gia import save_memory_message
            save_memory_message("assistant", greeting)
        except Exception:
            pass
        self.set_avatar_emotion(self.infer_avatar_emotion(greeting))

    # --------------------------------------------------
    # INTERFACE STRUCTURE
    # --------------------------------------------------

    def build_interface(self):
        central = QWidget()
        central.setObjectName("giaRoot")
        central.setStyleSheet(
            f"""QWidget#giaRoot {{
                background: qradialgradient(
                    cx:0.52, cy:0.42, radius:1.15,
                    fx:0.52, fy:0.42,
                    stop:0 #0B1B24, stop:0.58 #071119, stop:1 #03080D
                );
            }}"""
        )
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(14, 12, 14, 12)
        main_layout.setSpacing(10)
        main_layout.addWidget(self.create_header())

        workspace = QHBoxLayout()
        workspace.setSpacing(12)
        left_column = QVBoxLayout()
        left_column.setContentsMargins(0, 0, 0, 0)
        left_column.setSpacing(10)
        self.model_stage = self.create_model_stage()
        self.model_stage.setMinimumHeight(410)
        left_column.addWidget(self.model_stage, 3)
        self.left_hud = self.create_left_hud()
        left_column.addWidget(self.left_hud, 2)
        left_container = QWidget()
        left_container.setLayout(left_column)
        workspace.addWidget(left_container, 5)
        self.chat_area = self.create_chat_area()
        workspace.addWidget(self.chat_area, 5)

        # Advanced controls live in the Settings dialog rather than occupying
        # permanent space in the main conversation workspace.
        self.intelligence_panel = self.create_intelligence_panel()
        self.system_monitor_panel = self.create_system_monitor_panel()
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle("Gia · Settings")
        self.settings_dialog.setMinimumSize(440, 620)
        self.settings_dialog.resize(500, 720)
        self.settings_dialog.setStyleSheet("""
            QDialog {
                background: #071119;
                color: #E4F2F1;
            }
        """)
        settings_layout = QVBoxLayout(self.settings_dialog)
        settings_layout.setContentsMargins(14, 14, 14, 14)
        settings_layout.setSpacing(12)
        settings_heading = QLabel("SYSTEM SETTINGS")
        settings_heading.setStyleSheet(
            "color:#8AF5DF;font-size:10pt;font-weight:700;letter-spacing:1.5px;"
        )
        settings_layout.addWidget(settings_heading)
        settings_layout.addWidget(self.intelligence_panel)
        settings_layout.addWidget(self.system_monitor_panel)

        visual_input_heading = QLabel("VISUAL INPUT")
        visual_input_heading.setStyleSheet(
            "color:#8AF5DF;font-size:9pt;font-weight:700;letter-spacing:1.2px;"
        )
        settings_layout.addWidget(visual_input_heading)
        webcam_note = QLabel(
            "Open the webcam only when you want Gia to inspect a still image. "
            "The camera is not used in the background."
        )
        webcam_note.setWordWrap(True)
        webcam_note.setStyleSheet("color:#9CB8BE;font-size:9pt;")
        settings_layout.addWidget(webcam_note)
        self.webcam_settings_button = QPushButton("Open Webcam")
        self.webcam_settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.webcam_settings_button.setMinimumHeight(42)
        self.webcam_settings_button.setStyleSheet("""
            QPushButton {
                color:#E4F2F1;background:#10232D;
                border:1px solid #E8799A;border-radius:10px;
                padding:9px 12px;text-align:left;font-weight:600;
            }
            QPushButton:hover {
                color:#E8799A;background:#172F3A;
                border:1px solid #E8799A;
            }
        """)
        self.webcam_settings_button.clicked.connect(self.open_webcam)
        settings_layout.addWidget(self.webcam_settings_button)
        settings_layout.addStretch(1)
        main_layout.addLayout(workspace, 1)

        # Track Gia and its helper processes (for example, Qt WebEngine) only.
        self._gia_process = psutil.Process(os.getpid())
        self._gia_process.cpu_percent(interval=None)  # prime the first CPU sample
        self._gia_cpu_count = max(1, psutil.cpu_count(logical=True) or 1)
        self._gia_storage_cached_bytes = 0
        self._gia_storage_sample_time = 0.0
        self.system_monitor_timer = QTimer(self)
        self.system_monitor_timer.setInterval(2000)
        self.system_monitor_timer.timeout.connect(self.update_system_monitor)
        self.update_system_monitor()
        self.system_monitor_timer.start()

    # --------------------------------------------------
    # LEFT AND RIGHT JARVIS-STYLE HUD PANELS
    # --------------------------------------------------

    def create_hud_panel(self, title, subtitle, show_heading=True):
        panel = QFrame()
        panel.setObjectName("hudPanel")
        panel.setStyleSheet(f"""
            QFrame#hudPanel {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #10232D, stop:0.55 #0A1720, stop:1 #08131B
                );
                border: 1px solid #28505B;
                border-radius: 18px;
            }}
        """)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        glow = QGraphicsDropShadowEffect(panel)
        glow.setBlurRadius(22)
        glow.setOffset(0, 0)
        glow.setColor(QColor(35, 205, 177, 34))
        panel.setGraphicsEffect(glow)

        if show_heading:
            title_label = QLabel(title)
            title_label.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            title_label.setStyleSheet(
                "color: #8AF5DF; letter-spacing: 1.7px; border: none;"
            )
            subtitle_label = QLabel(subtitle)
            subtitle_label.setFont(QFont("Segoe UI", 8))
            subtitle_label.setStyleSheet("color: #A1BAC3; border: none;")
            layout.addWidget(title_label)
            layout.addWidget(subtitle_label)

            divider = QFrame()
            divider.setFixedHeight(1)
            divider.setStyleSheet(
                f"background: {COLORS['border']}; border: none;"
            )
            layout.addWidget(divider)
        return panel, layout

    def create_hud_card(self, title, detail, value=None):
        card = QFrame()
        card.setObjectName("hudCard")
        card.setStyleSheet(f"""
            QFrame#hudCard {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #142B35, stop:1 #0E202A
                );
                border: 1px solid #294A56;
                border-radius: 12px;
            }}
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(10, 8, 10, 8)
        card_layout.setSpacing(4)
        card.setMinimumHeight(54)

        title_label = QLabel(title.upper())
        title_label.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        title_label.setStyleSheet(
            "color: #A7D9D5; letter-spacing: 1.1px; border: none;"
        )
        detail_label = QLabel(detail)
        detail_label.setWordWrap(True)
        detail_label.setFont(QFont("Segoe UI", 9))
        detail_label.setStyleSheet(
            "color: #E5F3F3; border: none;"
        )
        card_layout.addWidget(title_label)
        card_layout.addWidget(detail_label)

        if value:
            value_label = QLabel(value)
            value_label.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
            value_label.setStyleSheet(
                "color: #78EBD5; border: none;"
            )
            card_layout.addWidget(value_label)
        return card

    def create_left_hud(self):
        panel, layout = self.create_hud_panel("", "", show_heading=False)
        self.left_activity_label = QLabel("Standing by")
        self.left_activity_label.setWordWrap(True)
        self.left_activity_label.setFont(QFont("Segoe UI", 9))
        self.left_activity_label.setStyleSheet(f"color: {COLORS['text']}; border: none;")
        activity = self.create_hud_card("Current activity", "Gia is ready for your next instruction")
        activity.layout().addWidget(self.left_activity_label)
        layout.addWidget(activity)
        layout.addWidget(self.create_hud_card(
            "Session", "Text · Voice · Image · Music awareness", "LOCAL DESKTOP"
        ))
        actions = QHBoxLayout()
        actions.setContentsMargins(0, 2, 0, 0)
        actions.setSpacing(2)
        entries = [
            ("Quick\\nReminders", "calendar", self.show_quick_reminder_dialog),
            ("Quick\\nNotes", "events", self.show_quick_notes_dialog),
            ("Reminders", "calendar", self.show_reminders_dialog),
            ("Memory", "folder", self.show_memory_dialog),
            ("Files", "folder", self.open_local_file),
        ]
        for label, icon_name, callback in entries:
            button = QToolButton()
            button.setText(label.replace("\\n", "\n"))
            button.setIcon(material_icon(icon_name, "#83EBD8", 18))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedHeight(66)
            button.setMinimumWidth(0)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            button.setStyleSheet("""
                QToolButton { color:#D8F1EE; background:#122B35; border:1px solid #28505B;
                    border-radius:9px; padding:5px 2px; font-size:8pt; font-weight:600; }
                QToolButton:hover { color:#8AF5DF; background:#193A43; border:1px solid #4B9C98; }
            """)
            button.clicked.connect(callback)
            actions.addWidget(button, 1)
        layout.addLayout(actions)
        layout.addStretch()
        return panel

    def create_intelligence_panel(self):
        panel, layout = self.create_hud_panel(
            "CHARACTER", "VOICE IDENTITY · PRESENCE · MUSIC CONTROLS"
        )

        self.avatar_motion_enabled = True
        self.motion_status_label = QLabel("Animations are running")
        self.voice_control_status = QLabel("Voice input is ready")
        self.music_control_status = QLabel("Music awareness is active")
        for status in (self.motion_status_label, self.voice_control_status, self.music_control_status):
            status.setWordWrap(True)
            status.setStyleSheet("color:#AFC9CD;border:none;font-size:8pt;")

        def make_control(title, description, button_text, callback):
            card = QFrame()
            card.setStyleSheet("""
                QFrame { background:#10232D; border:1px solid #294A56; border-radius:11px; }
            """)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(9,7,9,7)
            card_layout.setSpacing(5)
            heading = QLabel(title.upper())
            heading.setStyleSheet("color:#A7D9D5;border:none;font-size:8pt;font-weight:700;letter-spacing:1px;")
            card_layout.addWidget(heading)
            card_layout.addWidget(description)
            button = QPushButton(button_text)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(30)
            button.setStyleSheet("""
                QPushButton { color:#E4F2F1;background:#17343E;border:1px solid #397A78;border-radius:8px;padding:6px;font-weight:600; }
                QPushButton:hover { color:#8AF5DF;background:#1B4148;border-color:#65CDB9; }
            """)
            button.clicked.connect(callback)
            card_layout.addWidget(button)
            return card, button

        voice_identity_card = QFrame()
        voice_identity_card.setStyleSheet("""
            QFrame { background:#10232D; border:1px solid #397A78; border-radius:11px; }
        """)
        voice_identity_layout = QVBoxLayout(voice_identity_card)
        voice_identity_layout.setContentsMargins(10, 8, 10, 8)
        voice_identity_layout.setSpacing(4)
        voice_identity_heading = QLabel("GIA VOICE IDENTITY")
        voice_identity_heading.setStyleSheet(
            "color:#A7D9D5;border:none;font-size:8pt;font-weight:700;letter-spacing:1px;"
        )
        voice_identity_layout.addWidget(voice_identity_heading)
        voice_identity_primary = QLabel("PRIMARY  ·  GEMINI SULAFAT")
        voice_identity_primary.setStyleSheet(
            "color:#8AF5DF;border:none;font-size:9pt;font-weight:700;"
        )
        voice_identity_layout.addWidget(voice_identity_primary)
        voice_identity_fallback = QLabel("FALLBACK  ·  MICROSOFT HEERA (WINDOWS ONECORE)")
        voice_identity_fallback.setWordWrap(True)
        voice_identity_fallback.setStyleSheet(
            "color:#D8F1EE;border:none;font-size:8pt;"
        )
        voice_identity_layout.addWidget(voice_identity_fallback)
        voice_identity_note = QLabel(
            "Soft · gentle · feminine · warm · graceful · emotionally responsive"
        )
        voice_identity_note.setWordWrap(True)
        voice_identity_note.setStyleSheet(
            "color:#AFC9CD;border:none;font-size:8pt;"
        )
        voice_identity_layout.addWidget(voice_identity_note)

        motion_card, self.motion_toggle_button = make_control(
            "Hologram motion", self.motion_status_label, "Pause animations", self.toggle_avatar_motion
        )
        voice_card, self.voice_toggle_button = make_control(
            "Voice chat", self.voice_control_status, "Start live voice chat", self.toggle_voice_from_panel
        )
        music_card, self.music_toggle_button = make_control(
            "Music awareness", self.music_control_status, "Pause music awareness", self.toggle_music_awareness
        )
        layout.addWidget(voice_identity_card)
        layout.addWidget(motion_card)
        layout.addWidget(voice_card)
        layout.addWidget(music_card)
        layout.addStretch(1)
        return panel

    def toggle_avatar_motion(self):
        self.avatar_motion_enabled = not self.avatar_motion_enabled
        enabled = self.avatar_motion_enabled
        self.motion_toggle_button.setText("Pause animations" if enabled else "Resume animations")
        self.motion_status_label.setText("Animations are running" if enabled else "Animations are paused")
        if getattr(self, "avatar_page_ready", False):
            self.avatar_view.page().runJavaScript(
                f"window.setGiaMotionEnabled && window.setGiaMotionEnabled({'true' if enabled else 'false'});"
            )

    def toggle_voice_from_panel(self):
        self.toggle_voice_recording()
        self.update_intelligence_controls()

    def toggle_music_awareness(self):
        enabled = not self.music_enabled
        if not enabled:
            self.music_monitor.stop()
            if self.music_monitor.isRunning():
                self.music_monitor.wait(1500)
            if self.music_monitor.isRunning():
                QMessageBox.warning(self, "Music awareness", "The audio monitor is still closing. Please try again in a moment.")
                return
            self.music_active = False
            self.music_level = 0.0
            self.music_started_at = None
            self.music_analysis_pending = False
            self.music_state_label.setText("MUSIC  ·  PAUSED")
            if getattr(self, "avatar_page_ready", False):
                self.avatar_view.page().runJavaScript("window.setGiaMusic && window.setGiaMusic(false,0,false);")
        else:
            self.music_monitor = MusicMonitorWorker(self)
            self.music_monitor.music_update.connect(self.on_music_update)
            self.music_monitor.audio_sample_ready.connect(self.on_music_sample_received)
            self.music_monitor.unavailable.connect(self.on_music_monitor_unavailable)
            self.music_monitor.start()
            self.music_state_label.setText("MUSIC  ·  SCANNING")
        self.music_enabled = enabled
        self.music_toggle_button.setText("Pause music awareness" if enabled else "Resume music awareness")
        self.music_control_status.setText("Music awareness is active" if enabled else "Music awareness is paused")

    def update_intelligence_controls(self):
        if not hasattr(self, "voice_toggle_button"):
            return
        if self.is_recording:
            self.voice_toggle_button.setText("End live voice chat")
            self.voice_control_status.setText("Gemini Live audio session is active")
        else:
            self.voice_toggle_button.setText("Start live voice chat")
            self.voice_control_status.setText("Native voice chat is ready")

    def create_system_metric(self, title, initial_value="—", show_bar=True):
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: #10232D;
                border: 1px solid #294A56;
                border-radius: 11px;
            }
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(9, 7, 9, 7)
        card_layout.setSpacing(5)

        heading = QHBoxLayout()
        title_label = QLabel(title.upper())
        title_label.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        title_label.setStyleSheet("color:#A7D9D5;letter-spacing:1px;border:none;")
        value_label = QLabel(initial_value)
        value_label.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        value_label.setStyleSheet("color:#78EBD5;border:none;")
        heading.addWidget(title_label)
        heading.addStretch(1)
        heading.addWidget(value_label)
        card_layout.addLayout(heading)

        progress = None
        if show_bar:
            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(0)
            progress.setTextVisible(False)
            progress.setFixedHeight(7)
            progress.setStyleSheet("""
                QProgressBar {
                    background:#07131A;
                    border:0;
                    border-radius:3px;
                }
                QProgressBar::chunk {
                    background:#45D8BE;
                    border-radius:3px;
                }
            """)
            card_layout.addWidget(progress)
        return card, value_label, progress

    def create_system_monitor_panel(self):
        panel, layout = self.create_hud_panel(
            "GIA RESOURCE MONITOR",
            "GIA PROCESS · APP FILES · LOCAL DATA"
        )
        self.cpu_card, self.cpu_value_label, self.cpu_bar = self.create_system_metric("GIA CPU")
        self.ram_card, self.ram_value_label, self.ram_bar = self.create_system_metric("GIA RAM")
        self.disk_card, self.disk_value_label, _ = self.create_system_metric(
            "GIA STORAGE", "Calculating…", show_bar=False
        )
        self.network_card, self.network_value_label, _ = self.create_system_metric(
            "GIA NETWORK", "Per-process traffic unavailable", show_bar=False
        )
        for card in (
            self.cpu_card, self.ram_card, self.disk_card, self.network_card
        ):
            layout.addWidget(card)
        layout.addStretch(1)
        return panel

    @staticmethod
    def _directory_size_bytes(directory, excluded_names=()):
        """Return the size of files owned by Gia in a directory tree."""
        if not os.path.isdir(directory):
            return 0
        total = 0
        excluded = set(excluded_names)
        for current_root, directories, files in os.walk(directory, followlinks=False):
            directories[:] = [
                name for name in directories
                if name not in excluded
                and not os.path.islink(os.path.join(current_root, name))
            ]
            for filename in files:
                path = os.path.join(current_root, filename)
                try:
                    if not os.path.islink(path):
                        total += os.path.getsize(path)
                except OSError:
                    continue
        return total

    def gia_storage_bytes(self):
        """Count Gia's installed application files plus her LOCALAPPDATA data."""
        if getattr(sys, "frozen", False):
            application_root = os.path.dirname(os.path.abspath(sys.executable))
            excluded = ()
        else:
            application_root = os.path.dirname(os.path.abspath(__file__))
            # Exclude developer tooling and Git history, not Gia's runtime assets.
            excluded = (
                ".git", ".venv", "venv", "env", "__pycache__",
                ".pytest_cache", ".mypy_cache", "build", "dist"
            )

        local_root = os.getenv("LOCALAPPDATA") or os.path.expanduser("~")
        gia_data_root = os.path.join(local_root, "Gia")
        app_bytes = self._directory_size_bytes(application_root, excluded)

        # Avoid double-counting if a future portable layout nests data in the app folder.
        try:
            data_is_inside_app = os.path.commonpath(
                [os.path.abspath(application_root), os.path.abspath(gia_data_root)]
            ) == os.path.abspath(application_root)
        except ValueError:
            data_is_inside_app = False
        data_bytes = 0 if data_is_inside_app else self._directory_size_bytes(gia_data_root)
        return app_bytes + data_bytes

    def update_system_monitor(self):
        try:
            processes = [self._gia_process]
            try:
                processes.extend(self._gia_process.children(recursive=True))
            except (psutil.Error, OSError):
                pass

            cpu_percent = 0.0
            gia_memory = 0
            for process in processes:
                try:
                    cpu_percent += process.cpu_percent(interval=None)
                    gia_memory += process.memory_info().rss
                except (psutil.Error, OSError):
                    continue

            # Normalize process CPU against total logical CPU capacity so the
            # dashboard remains a clear 0–100% app-share gauge on multi-core PCs.
            gia_cpu_share = min(100.0, cpu_percent / self._gia_cpu_count)
            total_memory = psutil.virtual_memory().total
            gia_memory_mb = gia_memory / (1024 ** 2)
            gia_memory_share = (gia_memory / total_memory * 100) if total_memory else 0
            now = time.monotonic()
            if now - self._gia_storage_sample_time >= 30 or not self._gia_storage_cached_bytes:
                self._gia_storage_cached_bytes = self.gia_storage_bytes()
                self._gia_storage_sample_time = now
            gia_storage = self._gia_storage_cached_bytes
            storage_mb = gia_storage / (1024 ** 2)
            storage_gb = gia_storage / (1024 ** 3)

            self.cpu_value_label.setText(f"{gia_cpu_share:.1f}%")
            self.cpu_bar.setValue(int(gia_cpu_share))
            self.ram_value_label.setText(f"{gia_memory_mb:.0f} MB")
            self.ram_bar.setValue(min(100, int(gia_memory_share)))
            if storage_gb >= 1:
                self.disk_value_label.setText(f"{storage_gb:.2f} GB")
            else:
                self.disk_value_label.setText(f"{storage_mb:.0f} MB")
            self.network_value_label.setText("Not exposed by per-process monitor")
            self.network_value_label.setToolTip(
                "System-wide network totals are intentionally not shown as Gia-only usage."
            )
        except Exception as error:
            self.network_value_label.setText("Monitor unavailable")
            self.network_value_label.setToolTip(str(error))

    def create_model_stage(self):
        stage = QFrame()
        stage.setObjectName("modelStage")
        stage.setMinimumHeight(410)
        stage.setStyleSheet("""
            QFrame#modelStage { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,
                stop:0 #08141C,stop:0.55 #0A1921,stop:1 #071117);
                border:1px solid #34717B;border-radius:22px; }
        """)
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        glow = QGraphicsDropShadowEffect(stage)
        glow.setBlurRadius(30); glow.setOffset(0, 0)
        glow.setColor(QColor(44, 220, 197, 48))
        stage.setGraphicsEffect(glow)
        top = QHBoxLayout()
        title = QLabel("GIA CORE")
        title.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        title.setStyleSheet("color:#7DE9D3;letter-spacing:2px;border:none;")
        top.addWidget(title); top.addStretch()
        self.model_status_label = QLabel("IDLE")
        self.model_status_label.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.model_status_label.setStyleSheet("color:#8CA9B2;border:none;letter-spacing:1px;")
        top.addWidget(self.model_status_label)
        layout.addLayout(top)
        core_body = QHBoxLayout()
        core_body.setSpacing(0)
        self.avatar_state = "idle"
        self.avatar_emotion = "neutral"
        self.avatar_page_ready = False
        core_space = QFrame()
        core_space.setObjectName("avatarCoreSpace")
        core_space.setStyleSheet("""
            QFrame#avatarCoreSpace {
                background: transparent;
                border: none;
                border-radius: 0px;
            }
        """)
        core_space_layout = QVBoxLayout(core_space)
        core_space_layout.setContentsMargins(0, 0, 0, 0)
        core_space_layout.setSpacing(0)
        self.avatar_view = QWebEngineView(core_space)
        self.avatar_view.setMinimumSize(0, 0)
        self.avatar_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.avatar_view.setStyleSheet("background:transparent;border:none;")
        self.avatar_view.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.avatar_view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.avatar_view.loadFinished.connect(self.on_avatar_loaded)
        core_space_layout.addWidget(self.avatar_view)
        avatar_html = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hologram-reference.html")
        self.avatar_view.setUrl(QUrl.fromLocalFile(avatar_html))
        core_body.addWidget(core_space, 5)
        controls = CharacterControlRail()
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(18, 0, 2, 0)
        controls_layout.setSpacing(16)
        hint = QLabel("CHARACTER CONTROLS")
        hint.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        hint.setStyleSheet("color:#8CA9B2;letter-spacing:1px;border:none;")
        controls_layout.addWidget(hint)
        controls_layout.addStretch(1)
        for label, callback in (
            ("Character profile", self.show_character_dialog),
            ("Memory", self.show_memory_dialog),
            ("Personality", self.edit_personality),
            ("Feelings", self.show_feelings_dialog),
        ):
            accent = CharacterControlRail.ACCENTS[label]
            button = QPushButton(label)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(46)
            button.setStyleSheet(f"""
                QPushButton {{ color:#E4F2F1;background:#10232D;
                    border:1px solid {accent};border-radius:11px;
                    padding:10px 11px;text-align:left;font-weight:600; }}
                QPushButton:hover {{ color:{accent};background:#172F3A;
                    border:1px solid {accent}; }}
            """)
            button.clicked.connect(callback)
            controls_layout.addWidget(button)
        controls_layout.addStretch(1)
        self.music_state_label = QLabel("MUSIC  ·  SCANNING")
        self.music_state_label.setStyleSheet("color:#8CA9B2;border:none;font-size:8pt;")
        self.music_state_label.setWordWrap(True)
        controls_layout.addWidget(self.music_state_label)
        core_body.addWidget(controls, 2)
        layout.addLayout(core_body, 1)
        self.character_spine_overlay = CharacterSpineOverlay(stage, controls, self.avatar_view)
        return stage

    def show_character_dialog(self):
        QMessageBox.information(
            self, "Gia · Character Profile",
            "GIA\n\nYour personal desktop assistant.\nVoice: Sulafat\n"
            "Style: warm, expressive, playful Indian assistant\n"
            "Mood: internally determined and context-responsive.\n"
            "Live presence: breathing, listening, thinking, speaking and music-reactive motion."
        )

    def show_feelings_dialog(self):
        """Explain Gia's internally managed, context-responsive mood."""
        QMessageBox.information(
            self,
            "Gia · Feelings",
            "Gia's feelings are AI-controlled. She chooses her conversational "
            "mood from the context and can shift naturally between calm, "
            "curious, focused, playful, affectionate, thoughtful, empathetic, "
            "and enthusiastic.\n\n"
            "You do not set her mood or its intensity; Gia decides how to "
            "express herself. These are AI-generated conversational states, "
            "not human subjective feelings or consciousness."
        )

    def show_memory_dialog(self):
        try:
            from Gia import get_memory_messages, clear_memory_messages
            messages = get_memory_messages(limit=500)
        except Exception as error:
            QMessageBox.warning(self, "Gia Memory", f"Could not read local memory:\n{error}")
            return
        preview = "\n\n".join(
            f"{'YOU' if item['role'] == 'user' else 'GIA'}: {item['content'][:500]}"
            for item in messages[-12:]
        ) or "No saved conversation messages yet."
        box = QMessageBox(self)
        box.setWindowTitle("Gia · Local Memory")
        box.setText(f"{len(messages)} saved messages on this device.")
        box.setInformativeText(preview)
        clear_button = box.addButton("Clear all memory", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is clear_button:
            confirm = QMessageBox.question(
                self, "Clear Gia Memory",
                "Permanently delete all locally saved conversation messages?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if confirm == QMessageBox.StandardButton.Yes:
                clear_memory_messages()
                self.clear_chat()

    def edit_personality(self):
        try:
            from Gia import get_personality_text, set_personality_text
            current = get_personality_text()
        except Exception as error:
            QMessageBox.warning(self, "Personality", f"Could not load settings:\n{error}")
            return
        value, accepted = QInputDialog.getMultiLineText(
            self, "Gia · Personality",
            "Edit Gia's personality instructions. Focus on tone and behaviour:",
            current
        )
        if not accepted:
            return
        if not value.strip():
            QMessageBox.warning(self, "Personality", "Personality instructions cannot be empty.")
            return
        try:
            set_personality_text(value.strip())
            QMessageBox.information(
                self, "Personality updated",
                "Saved locally. Your changes apply to the next AI response."
            )
        except Exception as error:
            QMessageBox.warning(self, "Personality", f"Could not save settings:\n{error}")

    def open_webcam(self):
        """Open the webcam only after an explicit user action."""
        try:
            dialog = WebcamDialog(self)
        except Exception as error:
            QMessageBox.warning(self, "Webcam unavailable", str(error))
            return
        dialog.image_captured.connect(self.on_webcam_image_captured)
        dialog.exec()

    def on_webcam_image_captured(self, image_path):
        """Send only the captured still image to Gia, then clean it up."""
        self._pending_screen_image_path = image_path
        prompt = "Please look at what the webcam captured and describe what you can see."
        self.add_message("You", prompt, image_path=image_path)
        self.start_worker("text", prompt, image_path=image_path)

    def show_quick_notes_dialog(self):
        """Create, view, edit and delete notes stored locally for this Windows user."""
        notes_dir = os.path.join(
            os.getenv("LOCALAPPDATA") or os.path.expanduser("~"),
            "Gia"
        )
        notes_path = os.path.join(notes_dir, "notes.json")

        def load_notes():
            try:
                with open(notes_path, "r", encoding="utf-8") as notes_file:
                    data = json.load(notes_file)
                return data if isinstance(data, list) else []
            except FileNotFoundError:
                return []
            except (OSError, json.JSONDecodeError) as error:
                QMessageBox.warning(
                    self, "Quick Notes", f"Could not load saved notes:\n{error}"
                )
                return []

        def save_notes(notes):
            os.makedirs(notes_dir, exist_ok=True)
            temporary_path = notes_path + ".tmp"
            with open(temporary_path, "w", encoding="utf-8") as notes_file:
                json.dump(notes, notes_file, ensure_ascii=False, indent=2)
            os.replace(temporary_path, notes_path)

        dialog = QDialog(self)
        dialog.setWindowTitle("Gia — Quick Notes")
        dialog.setMinimumSize(620, 430)
        dialog.setStyleSheet("""
            QDialog { background: #08131B; color: #E4F2F1; }
            QLabel { color: #D8F1EE; }
            QListWidget, QLineEdit, QPlainTextEdit {
                background: #0B1B24; color: #E4F2F1;
                border: 1px solid #28505B; border-radius: 8px;
                padding: 7px; selection-background-color: #16413F;
            }
            QPushButton {
                color: #D8F1EE; background: #122B35;
                border: 1px solid #28505B; border-radius: 8px;
                padding: 8px 12px; font-weight: 600;
            }
            QPushButton:hover { background: #193A43; border-color: #4B9C98; }
        """)

        notes = load_notes()
        selected_note_id = None
        layout = QVBoxLayout(dialog)
        heading = QLabel("YOUR LOCAL NOTES")
        heading.setStyleSheet(
            "color: #83EBD8; font-size: 10pt; font-weight: 700; letter-spacing: 1px;"
        )
        layout.addWidget(heading)

        content = QHBoxLayout()
        note_list = QListWidget()
        note_list.setMinimumWidth(190)
        editor = QVBoxLayout()
        title_input = QLineEdit()
        title_input.setPlaceholderText("Note title")
        body_input = QPlainTextEdit()
        body_input.setPlaceholderText("Write your note here…")
        editor.addWidget(title_input)
        editor.addWidget(body_input, 1)
        content.addWidget(note_list, 1)
        content.addLayout(editor, 2)
        layout.addLayout(content, 1)

        def refresh_notes(select_id=None):
            note_list.clear()
            for note in notes:
                item = QListWidgetItem(note.get("title") or "Untitled note")
                item.setData(Qt.ItemDataRole.UserRole, note.get("id"))
                note_list.addItem(item)
                if note.get("id") == select_id:
                    note_list.setCurrentItem(item)
            if not notes:
                title_input.clear()
                body_input.clear()

        def load_selected_note():
            nonlocal selected_note_id
            item = note_list.currentItem()
            selected_note_id = item.data(Qt.ItemDataRole.UserRole) if item else None
            note = next(
                (entry for entry in notes if entry.get("id") == selected_note_id),
                None
            )
            title_input.setText(note.get("title", "") if note else "")
            body_input.setPlainText(note.get("body", "") if note else "")

        def create_note():
            nonlocal selected_note_id
            note = {"id": uuid.uuid4().hex, "title": "New note", "body": ""}
            notes.insert(0, note)
            try:
                save_notes(notes)
            except OSError as error:
                notes.remove(note)
                QMessageBox.warning(dialog, "Quick Notes", f"Could not save note:\n{error}")
                return
            refresh_notes(note["id"])
            load_selected_note()
            title_input.setFocus()
            title_input.selectAll()

        def save_current_note():
            nonlocal selected_note_id
            title = title_input.text().strip()
            body = body_input.toPlainText().strip()
            if not title and not body:
                QMessageBox.information(
                    dialog, "Empty note", "Enter a title or some note text before saving."
                )
                return
            if not title:
                title = "Untitled note"
            note = next(
                (entry for entry in notes if entry.get("id") == selected_note_id),
                None
            )
            if note is None:
                note = {"id": uuid.uuid4().hex}
                notes.insert(0, note)
                selected_note_id = note["id"]
            previous = dict(note)
            note.update({"title": title, "body": body})
            try:
                save_notes(notes)
            except OSError as error:
                note.clear()
                note.update(previous)
                QMessageBox.warning(dialog, "Quick Notes", f"Could not save note:\n{error}")
                return
            refresh_notes(selected_note_id)
            QMessageBox.information(dialog, "Quick Notes", "Note saved on this computer.")

        def delete_current_note():
            nonlocal selected_note_id
            if not selected_note_id:
                QMessageBox.information(dialog, "Select a note", "Choose a note to delete.")
                return
            answer = QMessageBox.question(
                dialog, "Delete note", "Delete this note permanently?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            removed = [
                note for note in notes if note.get("id") == selected_note_id
            ]
            notes[:] = [
                note for note in notes if note.get("id") != selected_note_id
            ]
            try:
                save_notes(notes)
            except OSError as error:
                notes.extend(removed)
                QMessageBox.warning(dialog, "Quick Notes", f"Could not delete note:\n{error}")
                return
            selected_note_id = None
            refresh_notes()

        note_list.currentItemChanged.connect(
            lambda current, previous: load_selected_note()
        )
        buttons = QHBoxLayout()
        new_button = QPushButton("＋ New")
        save_button = QPushButton("Save note")
        delete_button = QPushButton("Delete")
        close_button = QPushButton("Close")
        new_button.clicked.connect(create_note)
        save_button.clicked.connect(save_current_note)
        delete_button.clicked.connect(delete_current_note)
        close_button.clicked.connect(dialog.accept)
        for button in (new_button, save_button, delete_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        refresh_notes(notes[0].get("id") if notes else None)
        if notes:
            load_selected_note()
        dialog.exec()

    def open_local_file(self):
        """Open a user-selected local file with its Windows default application."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a file to open", os.path.expanduser("~"),
            "All files (*.*)"
        )
        if not path:
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(
                self, "Could not open file",
                f"Windows could not open this file:\n{path}"
            )

    def show_workspace_notice(self, section):
        QMessageBox.information(
            self,
            section,
            f"{section} is reserved in Gia's workspace and is not connected yet."
        )

    # HEADER
    # --------------------------------------------------

    def create_header(self):
        header = QFrame()
        header.setObjectName("mainHeader")
        header.setStyleSheet(f"""
            QFrame#mainHeader {{
                background: {COLORS['surface']};
                border: 1px solid {COLORS['border']};
                border-radius: 16px;
            }}
        """)

        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 11, 20, 11)

        identity = QVBoxLayout()
        identity.setSpacing(1)

        name = QLabel("GIA")
        name.setFont(QFont("Segoe UI", 21, QFont.Weight.Bold))
        name.setStyleSheet(
            f"color: {COLORS['forest']}; border: none; letter-spacing: 2px;"
        )

        subtitle = QLabel("PERSONAL AI  /  DESKTOP COMMAND INTERFACE")
        subtitle.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        subtitle.setStyleSheet(
            f"color: {COLORS['muted']}; letter-spacing: 1.4px; border: none;"
        )

        identity.addWidget(name)
        identity.addWidget(subtitle)
        layout.addLayout(identity)
        layout.addStretch()

        system_tag = QLabel("GIA SYSTEM  •  READY")
        system_tag.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        system_tag.setStyleSheet(
            f"color: {COLORS['forest']}; background: {COLORS['surface_soft']}; "
            f"border: 1px solid {COLORS['border']}; border-radius: 9px; "
            "padding: 7px 11px;"
        )
        layout.addWidget(system_tag)

        self.settings_button = QToolButton()
        self.settings_button.setIcon(material_icon("settings", COLORS["forest"], 19))
        self.settings_button.setText(" Settings")
        self.settings_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.settings_button.setToolTip(
            "Open Gia's intelligence controls and resource monitor"
        )
        self.settings_button.setAccessibleName("Open Gia settings")
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setMinimumHeight(36)
        self.settings_button.setStyleSheet(f"""
            QToolButton {{
                color: {COLORS['text']};
                background: {COLORS['surface_soft']};
                border: 1px solid {COLORS['border']};
                border-radius: 9px;
                padding: 6px 11px;
                font-size: 9pt;
                font-weight: 600;
            }}
            QToolButton:hover {{
                color: {COLORS['forest']};
                background: #193A43;
                border-color: #4B9C98;
            }}
        """)
        self.settings_button.clicked.connect(self.open_settings_dialog)
        layout.addWidget(self.settings_button)
        return header

    def open_settings_dialog(self):
        if hasattr(self, "settings_dialog"):
            self.settings_dialog.exec()



    # CHAT AREA
    # --------------------------------------------------

    def create_chat_area(self):
        container = QFrame()
        container.setObjectName("conversationPanel")
        container.setStyleSheet(
            """
            QFrame#conversationPanel {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #0E1D27, stop:0.52 #09151E, stop:1 #0A1922
                );
                border: 1px solid #2B5662;
                border-radius: 20px;
            }
            """
        )
        panel_glow = QGraphicsDropShadowEffect(container)
        panel_glow.setBlurRadius(26)
        panel_glow.setOffset(0, 0)
        panel_glow.setColor(QColor(28, 190, 170, 34))
        container.setGraphicsEffect(panel_glow)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(8)

        heading = QLabel("Conversation")
        heading.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        heading.setStyleSheet(
            f"color: {COLORS['forest']}; border: none;"
        )

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setMinimumHeight(0)
        self.chat_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.chat_scroll.setStyleSheet(
            "background: transparent; border: none;"
        )

        self.chat_content = QWidget()
        self.chat_content.setStyleSheet("background: transparent;")

        self.chat_layout = QVBoxLayout(self.chat_content)
        self.chat_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.chat_layout.setSpacing(14)

        self.chat_scroll.setWidget(self.chat_content)

        heading_row = QHBoxLayout()
        heading_row.addWidget(heading)
        heading_row.addStretch()
        self.clear_chat_button = QToolButton()
        self.clear_chat_button.setIcon(material_icon("clear", COLORS["muted"], 17))
        self.clear_chat_button.setText(" Clear chat")
        self.clear_chat_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.clear_chat_button.setToolTip("Clear this conversation")
        self.clear_chat_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_chat_button.setStyleSheet(f"""
            QToolButton {{
                color: {COLORS['muted']}; background: transparent;
                border: 1px solid {COLORS['border']}; border-radius: 9px;
                padding: 6px 9px; font-size: 9pt;
            }}
            QToolButton:hover {{
                color: {COLORS['forest']}; background: {COLORS['surface_soft']};
            }}
            QToolButton:disabled {{ color: {COLORS['muted']}; }}
        """)
        self.clear_chat_button.clicked.connect(self.clear_chat)
        heading_row.addWidget(self.clear_chat_button)
        layout.addLayout(heading_row)
        layout.addWidget(self.chat_scroll, 1)

        # Composer is docked inside the conversation frame, below the scroll area.
        self.input_panel = self.create_input_panel()
        layout.addWidget(self.input_panel, 0)

        # Restore recent conversation from Gia's local SQLite memory.
        try:
            from Gia import get_memory_messages
            saved_messages = get_memory_messages(limit=60)
        except Exception as error:
            saved_messages = []
            print(f"Gia local memory could not be loaded: {error}")

        if saved_messages:
            for item in saved_messages:
                sender = "You" if item["role"] == "user" else "Gia"
                self.add_message(sender, item["content"])
        else:
            self.add_message(
                "Gia",
                "Good day, sir. I'm ready whenever you need me."
            )

        return container

    # --------------------------------------------------
    # CHAT MESSAGE
    # --------------------------------------------------

    def add_message(self, sender, message, image_path=None):
        row = QHBoxLayout()
        row.setSpacing(8)

        bubble = QFrame()
        bubble.setMaximumWidth(980)

        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(16, 11, 16, 11)
        bubble_layout.setSpacing(5)

        sender_label = QLabel(sender.upper())
        sender_label.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))

        message_label = QLabel(message)
        message_label.setWordWrap(True)
        message_label.setFont(QFont("Segoe UI", 10))
        message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        if sender == "You":
            bubble.setStyleSheet(
                f"""
                QFrame {{
                    background-color: {COLORS['user_bubble']};
                    border: 1px solid {COLORS['border']};
                    border-radius: 15px;
                }}
                """
            )
            sender_label.setStyleSheet(
                f"color: {COLORS['teal']}; border: none;"
            )
            message_label.setStyleSheet(
                f"color: {COLORS['text']}; border: none;"
            )
            row.addStretch()
            row.addWidget(bubble)
        else:
            bubble.setStyleSheet(
                f"""
                QFrame {{
                    background-color: {COLORS['surface_soft']};
                    border: 1px solid {COLORS['border']};
                    border-radius: 15px;
                }}
                """
            )
            sender_label.setStyleSheet(
                f"color: {COLORS['forest']}; border: none;"
            )
            message_label.setStyleSheet(
                f"color: {COLORS['text']}; border: none;"
            )
            row.addWidget(bubble)
            row.addStretch()

        bubble_layout.addWidget(sender_label)
        if image_path and os.path.exists(image_path):
            image_preview = QLabel()
            image_pixmap = QPixmap(image_path)
            if image_pixmap.isNull():
                image_preview.setText("Image preview unavailable")
            else:
                image_preview.setPixmap(
                    image_pixmap.scaled(
                        260, 190,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                )
            image_preview.setStyleSheet("border: none;")
            bubble_layout.addWidget(image_preview)
        if message:
            bubble_layout.addWidget(message_label)
        self.chat_layout.addLayout(row)

        self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()
        )

        return message_label

    def clear_chat(self):
        if self.is_worker_running() or self.is_recording:
            return
        answer = QMessageBox.question(
            self, "Clear chat",
            "Clear all visible messages and saved conversation history?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            from Gia import clear_memory_messages
            clear_memory_messages()
        except Exception as error:
            QMessageBox.warning(
                self, "Could not clear chat",
                f"Gia could not clear the saved conversation: {error}"
            )
            return
        while self.chat_layout.count():
            item = self.chat_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                child = item.layout()
                while child.count():
                    nested = child.takeAt(0)
                    if nested.widget() is not None:
                        nested.widget().deleteLater()
        self.active_gia_message = None
        self.typing_timer.stop()
        self.message_input.clear()
        self.remove_image()

    # --------------------------------------------------
    # LIVE TYPING INDICATOR AND STREAMED TEXT
    # --------------------------------------------------

    def show_typing_indicator(self):
        self.active_gia_message = self.add_message("Gia", "Gia is typing")
        self.typing_dots = 0
        self.typing_timer.start()

    def animate_typing_indicator(self):
        if self.active_gia_message is None:
            self.typing_timer.stop()
            return

        self.typing_dots = (self.typing_dots + 1) % 4
        self.active_gia_message.setText(
            "Gia is typing" + "." * self.typing_dots
        )

    def append_response_chunk(self, chunk):
        if self.active_gia_message is None:
            self.active_gia_message = self.add_message("Gia", "")

        self.typing_timer.stop()

        current_text = self.active_gia_message.text()
        if current_text.startswith("Gia is typing"):
            current_text = ""

        self.active_gia_message.setText(current_text + chunk)

        self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()
        )

    def finish_streamed_text(self):
        self.typing_timer.stop()

        if self.active_gia_message is not None:
            final_text = self.active_gia_message.text()
            if final_text.startswith("Gia is typing"):
                final_text = "I'm sorry sir, I couldn't generate a response."
                self.active_gia_message.setText(final_text)
            self.set_avatar_emotion(self.infer_avatar_emotion(final_text))

        self.active_gia_message = None

    # --------------------------------------------------
    # MESSAGE INPUT
    # --------------------------------------------------

    def create_input_panel(self):
        panel = QFrame()
        panel.setObjectName("messageComposer")
        panel.setStyleSheet(
            """
            QFrame#messageComposer {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #102631, stop:0.5 #0B1D27, stop:1 #102631
                );
                border: 1px solid #36717B;
                border-radius: 16px;
            }
            """
        )
        composer_glow = QGraphicsDropShadowEffect(panel)
        composer_glow.setBlurRadius(24)
        composer_glow.setOffset(0, 0)
        composer_glow.setColor(QColor(42, 220, 195, 58))
        panel.setGraphicsEffect(composer_glow)

        outer = QVBoxLayout(panel)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(6)

        # Attachment preview appears only after an image is selected.
        self.attachment_preview = QWidget()
        preview_layout = QHBoxLayout(self.attachment_preview)
        preview_layout.setContentsMargins(4, 2, 4, 2)
        preview_layout.setSpacing(8)

        self.attachment_thumbnail = QLabel()
        self.attachment_thumbnail.setFixedSize(54, 54)
        self.attachment_thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.attachment_thumbnail.setStyleSheet(
            f"background: {COLORS['surface_soft']}; border-radius: 9px;"
        )

        self.attachment_name = QLabel()
        self.attachment_name.setStyleSheet(
            f"color: {COLORS['text']}; border: none; font-size: 9pt;"
        )

        self.remove_image_button = QToolButton()
        self.remove_image_button.setIcon(material_icon("close", COLORS["muted"], 18))
        self.remove_image_button.setToolTip("Remove attached image")
        self.remove_image_button.setAccessibleName("Remove attached image")
        self.remove_image_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_image_button.setFixedSize(34, 34)
        self.remove_image_button.setStyleSheet(
            "QToolButton { background: transparent; border: none; border-radius: 17px; }"
            f"QToolButton:hover {{ background: {COLORS['surface_soft']}; }}"
        )
        self.remove_image_button.clicked.connect(self.remove_image)

        preview_layout.addWidget(self.attachment_thumbnail)
        preview_layout.addWidget(self.attachment_name, 1)
        preview_layout.addWidget(self.remove_image_button)
        self.attachment_preview.hide()
        outer.addWidget(self.attachment_preview)

        composer = QHBoxLayout()
        composer.setSpacing(8)

        self.attach_button = QToolButton()
        self.attach_button.setIcon(material_icon("attach", COLORS["muted"], 22))
        self.attach_button.setToolTip("Attach an image")
        self.attach_button.setAccessibleName("Attach an image")
        self.attach_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.attach_button.setFixedSize(42, 42)
        self.attach_button.setStyleSheet(
            f"""
            QToolButton {{
                background: transparent; color: {COLORS['forest']};
                border: none; border-radius: 12px;
            }}
            QToolButton:hover {{ background: {COLORS['surface_soft']}; }}
            QToolButton:disabled {{ color: {COLORS['muted']}; }}
            """
        )
        self.attach_button.clicked.connect(self.choose_image)

        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText("Write a message to Gia...")
        self.message_input.setMinimumHeight(42)
        self.message_input.setFont(QFont("Segoe UI", 10))
        self.message_input.setStyleSheet(
            f"""
            QLineEdit {{
                background-color: transparent;
                color: {COLORS['text']};
                border: none;
                padding: 8px;
            }}
            """
        )
        self.message_input.returnPressed.connect(self.send_message)

        self.mic_button = QToolButton()
        self.mic_button.setIcon(material_icon("mic", COLORS["forest"], 22))
        self.mic_button.setToolTip("Start live voice chat with Gia")
        self.mic_button.setAccessibleName("Start live voice chat with Gia")
        self.mic_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_button.setFixedSize(42, 42)
        self.mic_button.setStyleSheet(
            f"""
            QToolButton {{
                background-color: {COLORS['surface_soft']};
                border: none; border-radius: 12px;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
            QToolButton:disabled {{ background-color: {COLORS['surface_soft']}; }}
            """
        )
        self.mic_button.clicked.connect(self.toggle_voice_recording)

        self.dictation_button = QToolButton()
        self.dictation_button.setText("Aa")
        self.dictation_button.setToolTip("Dictate text into the message box")
        self.dictation_button.setAccessibleName("Dictate a message")
        self.dictation_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dictation_button.setFixedSize(42, 42)
        self.dictation_button.setStyleSheet(f"""
            QToolButton {{
                color: {COLORS['forest']};
                background-color: {COLORS['surface_soft']};
                border: none; border-radius: 12px;
                font-weight: 700; font-size: 11pt;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
            QToolButton:disabled {{ color: {COLORS['muted']}; }}
        """)
        self.dictation_button.clicked.connect(self.toggle_dictation_recording)

        self.screen_view_button = QToolButton()
        self.screen_view_button.setText("View")
        self.screen_view_button.setToolTip("Let Gia inspect a one-time screen or app snapshot")
        self.screen_view_button.setAccessibleName("Share a screen or app snapshot with Gia")
        self.screen_view_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.screen_view_button.setFixedSize(48, 42)
        self.screen_view_button.setStyleSheet(f"""
            QToolButton {{
                color: {COLORS['forest']};
                background-color: {COLORS['surface_soft']};
                border: 1px solid {COLORS['border']};
                border-radius: 12px;
                font-size: 9pt; font-weight: 700;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
            QToolButton:disabled {{ color: {COLORS['muted']}; }}
        """)
        self.screen_view_button.clicked.connect(self.share_screen_snapshot)

        self.send_button = QToolButton()
        self.send_button.setIcon(material_icon("send", "#FFFFFF", 21))
        self.send_button.setToolTip("Send message")
        self.send_button.setAccessibleName("Send message")
        self.send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_button.setFixedSize(44, 42)
        self.send_button.setStyleSheet(
            f"""
            QToolButton {{
                background-color: {COLORS['teal']};
                border: none; border-radius: 13px;
            }}
            QToolButton:hover {{ background-color: {COLORS['forest']}; }}
            QToolButton:pressed {{ background-color: #103B2C; }}
            QToolButton:disabled {{ background-color: {COLORS['sage']}; }}
            """
        )
        self.send_button.clicked.connect(self.send_message)

        composer.addWidget(self.attach_button)
        composer.addWidget(self.message_input, 1)
        composer.addWidget(self.dictation_button)
        composer.addWidget(self.mic_button)
        composer.addWidget(self.screen_view_button)
        composer.addWidget(self.send_button)
        outer.addLayout(composer)
        return panel

    def share_screen_snapshot(self):
        """Capture one user-selected screen/window snapshot; never stream in background."""
        if self.is_worker_running() or self.is_recording:
            return

        targets = {"Entire screen": 0}
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.windll.user32
                callback_type = ctypes.WINFUNCTYPE(
                    wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
                )
                user32.IsWindowVisible.argtypes = [wintypes.HWND]
                user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
                user32.GetWindowTextW.argtypes = [
                    wintypes.HWND, wintypes.LPWSTR, ctypes.c_int
                ]
                user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]

                def collect_window(hwnd, _):
                    if not user32.IsWindowVisible(hwnd):
                        return True
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length <= 0:
                        return True
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buffer, length + 1)
                    title = buffer.value.strip()
                    if title and title != self.windowTitle():
                        targets[f"{title}  ·  app window"] = int(hwnd)
                    return True

                callback = callback_type(collect_window)
                user32.EnumWindows(callback, 0)
            except Exception:
                pass

        labels = list(targets.keys())
        selected, accepted = QInputDialog.getItem(
            self, "Gia · Screen access",
            "Choose exactly what Gia may inspect:",
            labels, 0, False
        )
        if not accepted or selected not in targets:
            return

        scope = selected
        consent = QMessageBox.question(
            self, "Confirm screen sharing",
            f"Gia will capture one image of: {scope}.\n\n"
            "That image will be sent to Gemini for analysis. No continuous "
            "screen recording or background viewing will occur. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if consent != QMessageBox.StandardButton.Yes:
            return

        screen = QApplication.primaryScreen()
        if screen is None:
            QMessageBox.warning(self, "Screen unavailable", "No display is available to capture.")
            return
        pixmap = screen.grabWindow(targets[selected])
        if pixmap.isNull():
            QMessageBox.warning(
                self, "Capture failed",
                "Windows could not capture that window. Try sharing the entire screen."
            )
            return

        path = os.path.join(
            tempfile.gettempdir(), f"gia-screen-{uuid.uuid4().hex}.png"
        )
        if not pixmap.save(path, "PNG"):
            QMessageBox.warning(self, "Capture failed", "Gia could not save the screenshot.")
            return

        self._pending_screen_image_path = path
        self.add_message("You", f"Shared a one-time snapshot of {scope}.", image_path=path)
        self.start_worker(
            "text",
            f"Please inspect this user-shared {scope.lower()} screenshot and help me with what is visible.",
            image_path=path
        )

    def choose_image(self):
        if self.is_worker_running():
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose an image for Gia",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.heic *.heif)"
        )
        if not path:
            return

        try:
            if os.path.getsize(path) > 20 * 1024 * 1024:
                self.add_message(
                    "Gia",
                    "That image is larger than 20 MB. Please choose a smaller image."
                )
                return
        except OSError as error:
            self.add_message("Gia", f"I couldn't access that image: {error}")
            return

        self.selected_image_path = path
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.attachment_thumbnail.setText("No preview")
        else:
            self.attachment_thumbnail.setText("")
            self.attachment_thumbnail.setPixmap(
                pixmap.scaled(
                    52, 52,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            )
        self.attachment_name.setText(os.path.basename(path))
        self.attachment_preview.show()
        self.message_input.setFocus()

    def remove_image(self):
        self.selected_image_path = None
        self.attachment_preview.hide()
        self.attachment_thumbnail.clear()
        self.attachment_thumbnail.setText("")
        self.attachment_name.clear()

    # --------------------------------------------------
    # STATUS AND BUSY STATE
    # --------------------------------------------------

    def on_avatar_loaded(self, success):
        self.avatar_page_ready = bool(success)
        if self.avatar_page_ready:
            self.sync_avatar_state()
            self.avatar_view.page().runJavaScript(
                "window.setGiaMotionEnabled && window.setGiaMotionEnabled("
                f"{'true' if getattr(self, 'avatar_motion_enabled', True) else 'false'});"
            )
            self.avatar_view.page().runJavaScript(
                "window.setGiaMusic && window.setGiaMusic("
                f"{'true' if getattr(self, 'music_active', False) else 'false'}, "
                f"{getattr(self, 'music_level', 0.0):.4f}, false);"
            )

    def on_speech_level(self, level):
        if getattr(self, "avatar_page_ready", False):
            self.avatar_view.page().runJavaScript(
                f"window.setGiaSpeechLevel && window.setGiaSpeechLevel({max(0.0, min(1.0, float(level))):.4f});"
            )

    def sync_avatar_state(self):
        if not getattr(self, "avatar_page_ready", False):
            return
        state = self.avatar_state if self.avatar_state in {
            "idle", "listening", "thinking", "speaking"
        } else "idle"
        emotion = self.avatar_emotion if self.avatar_emotion in {
            "neutral", "happy", "curious", "confused", "empathetic", "excited"
        } else "neutral"
        self.avatar_view.page().runJavaScript(
            f"window.setGiaState && window.setGiaState('{state}');"
            f"window.setGiaEmotion && window.setGiaEmotion('{emotion}');"
        )

    def set_avatar_emotion(self, emotion):
        allowed = {"neutral", "happy", "curious", "confused", "empathetic", "excited"}
        self.avatar_emotion = emotion if emotion in allowed else "neutral"
        if hasattr(self, "core_emotion_label"):
            self.core_emotion_label.setText("MOOD  ·  " + self.avatar_emotion.upper())
        if getattr(self, "avatar_page_ready", False):
            self.avatar_view.page().runJavaScript(
                f"window.setGiaEmotion && window.setGiaEmotion('{self.avatar_emotion}');"
            )

    @staticmethod
    def infer_avatar_emotion(response_text):
        text = (response_text or "").lower()
        if any(word in text for word in (
            "i'm sorry", "i am sorry", "that sounds difficult", "understand how",
            "must be frustrating", "i understand", "don't worry", "do not worry"
        )):
            return "empathetic"
        if any(word in text for word in (
            "fantastic", "amazing", "exciting", "brilliant", "let's go", "incredible"
        )):
            return "excited"
        if any(word in text for word in (
            "great", "glad", "wonderful", "excellent", "congratulations", "nice work"
        )):
            return "happy"
        if any(word in text for word in (
            "unclear", "not sure", "couldn't determine", "could not determine", "confusing"
        )):
            return "confused"
        if "?" in text or any(word in text for word in (
            "i wonder", "let's explore", "could you tell me"
        )):
            return "curious"
        return "neutral"

    def on_music_monitor_unavailable(self, reason):
        if hasattr(self, "music_state_label"):
            self.music_state_label.setText("MUSIC  ·  UNAVAILABLE")
            self.music_state_label.setToolTip(reason)

    def on_music_update(self, active, level, beat):
        if not getattr(self, "music_enabled", True):
            return
        if self.avatar_state == "speaking" or self.is_recording:
            return
        self.music_level = level
        if hasattr(self, "music_state_label"):
            self.music_state_label.setText(
                "MUSIC  ·  VIBING" if active else "MUSIC  ·  SCANNING"
            )
        if active != self.music_active:
            self.music_active = active
            if active:
                self.music_started_at = time.monotonic()
                self.last_music_analysis_at = 0.0
                self.music_analysis_pending = False
                if hasattr(self, "left_activity_label") and not self.is_worker_running():
                    self.left_activity_label.setText("Listening to your music")
            else:
                self.music_started_at = None
                self.music_analysis_pending = False
                if hasattr(self, "left_activity_label") and not self.is_worker_running():
                    self.left_activity_label.setText("Waiting for your next instruction")

        if getattr(self, "avatar_page_ready", False):
            self.avatar_view.page().runJavaScript(
                "window.setGiaMusic && window.setGiaMusic("
                f"{'true' if active else 'false'}, {level:.4f}, "
                f"{'true' if beat else 'false'});"
            )

    def maybe_analyze_music(self):
        if not self.music_enabled or not self.music_active:
            return
        if self.music_started_at is None or self.music_analysis_pending:
            return
        if (
            self.is_worker_running() or self.is_recording
            or self.avatar_state == "speaking"
            or (self.autonomous_comment_worker is not None
                and self.autonomous_comment_worker.isRunning())
        ):
            return
        if self.vibe_comment_worker is not None and self.vibe_comment_worker.isRunning():
            return
        if (
            self.music_analysis_worker is not None
            and self.music_analysis_worker.isRunning()
        ):
            return

        now = time.monotonic()
        if now - self.music_started_at < 15:
            return
        if now - self.last_music_analysis_at < 90:
            return

        self.last_music_analysis_at = now
        self.music_analysis_pending = True
        if hasattr(self, "music_state_label"):
            self.music_state_label.setText("MUSIC  ·  LISTENING")
            self.music_state_label.setToolTip(
                "Capturing a short system-audio sample for Gemini analysis."
            )
        self.music_monitor.request_sample()

    def on_music_sample_received(self, audio_bytes):
        self.music_analysis_pending = False
        if (
            not self.music_enabled or not self.music_active
            or self.is_recording or self.avatar_state == "speaking"
            or self.is_worker_running()
        ):
            return

        self.music_analysis_worker = MusicAnalysisWorker(audio_bytes, self)
        self.music_analysis_worker.analysis_ready.connect(
            self.on_music_analysis_ready
        )
        self.music_analysis_worker.failed.connect(
            self.on_music_analysis_failed
        )
        self.music_analysis_worker.finished.connect(
            lambda: setattr(self, "music_analysis_worker", None)
        )
        if hasattr(self, "music_state_label"):
            self.music_state_label.setText("MUSIC  ·  ANALYSING")
        self.music_analysis_worker.start()

    def on_music_analysis_ready(self, observation):
        if not self.music_enabled:
            return
        if hasattr(self, "music_state_label"):
            self.music_state_label.setText(
                "MUSIC  ·  VIBING" if self.music_active else "MUSIC  ·  SCANNING"
            )
        if not observation:
            return
        if self.is_recording or self.avatar_state == "speaking" or self.is_worker_running():
            return

        self.vibe_comment_worker = VibeCommentWorker(observation, self)
        self.vibe_comment_worker.comment_ready.connect(self.on_vibe_comment_ready)
        self.vibe_comment_worker.finished.connect(
            lambda: setattr(self, "vibe_comment_worker", None)
        )
        self.vibe_comment_worker.failed.connect(
            lambda error: self.music_state_label.setToolTip(error)
        )
        self.vibe_comment_worker.start()

    def on_vibe_comment_ready(self, observation):
        self.add_message("Gia", observation)
        try:
            from Gia import save_memory_message
            save_memory_message("assistant", observation)
        except Exception:
            pass
        self.set_avatar_emotion(self.infer_avatar_emotion(observation))

    def maybe_autonomous_comment(self):
        now = time.monotonic()
        if now < self.next_autonomous_comment_at:
            return
        if (
            self.is_worker_running() or self.is_recording
            or self.avatar_state in {"listening", "thinking", "speaking"}
            or self.music_active
            or (self.vibe_comment_worker is not None
                and self.vibe_comment_worker.isRunning())
            or (self.music_analysis_worker is not None
                and self.music_analysis_worker.isRunning())
            or (self.autonomous_comment_worker is not None
                and self.autonomous_comment_worker.isRunning())
        ):
            return

        # Retry gently when there is no useful opener; successful initiations
        # are spaced widely enough to feel occasional rather than intrusive.
        self.next_autonomous_comment_at = now + 900
        self.autonomous_comment_worker = AutonomousCommentWorker(self)
        self.autonomous_comment_worker.comment_ready.connect(
            self.on_autonomous_comment_ready
        )
        self.autonomous_comment_worker.status_changed.connect(self.set_status)
        self.autonomous_comment_worker.failed.connect(
            lambda error: print(f"Gia autonomous comment unavailable: {error}")
        )
        self.autonomous_comment_worker.finished.connect(
            self.on_autonomous_comment_finished
        )
        self.autonomous_comment_worker.start()

    def on_autonomous_comment_ready(self, comment):
        self.add_message("Gia", comment)
        try:
            from Gia import save_memory_message
            save_memory_message("assistant", comment)
        except Exception:
            pass
        self.set_avatar_emotion("happy")
        self.next_autonomous_comment_at = time.monotonic() + 2700

    def on_autonomous_comment_finished(self):
        self.autonomous_comment_worker = None
        if not self.is_worker_running() and not self.is_recording:
            self.set_status("Idle")

    def on_music_analysis_failed(self, reason):
        if hasattr(self, "music_state_label"):
            self.music_state_label.setText("MUSIC  ·  VIBING")
            self.music_state_label.setToolTip(
                "Gemini music analysis failed. It will retry after the cooldown. "
                + str(reason)
            )

    def set_status(self, status):
        normalized = status.upper()
        self.avatar_state = {
            "IDLE": "idle",
            "LISTENING": "listening",
            "TRANSCRIBING": "thinking",
            "THINKING": "thinking",
            "SPEAKING": "speaking",
        }.get(normalized, "idle")
        self.sync_avatar_state()
        if hasattr(self, "model_status_label"):
            self.model_status_label.setText(normalized)
        if hasattr(self, "left_activity_label"):
            activity = {
                "IDLE": "Waiting for your next instruction",
                "LISTENING": "Microphone is listening",
                "TRANSCRIBING": "Converting speech to text",
                "THINKING": "Processing your request",
                "SPEAKING": "Speaking the response",
            }.get(normalized, status)
            self.left_activity_label.setText(activity)

    def set_busy(self, busy):
        self.message_input.setEnabled(not busy)
        self.send_button.setEnabled(not busy)
        self.mic_button.setEnabled(not busy)
        self.attach_button.setEnabled(not busy)
        self.dictation_button.setEnabled(not busy)
        self.screen_view_button.setEnabled(not busy)
        self.clear_chat_button.setEnabled(not busy)



    # --------------------------------------------------
    # REMINDERS
    # --------------------------------------------------

    def show_quick_reminder_dialog(self):
        from reminders import create_reminder, parse_reminder_text

        phrase, accepted = QInputDialog.getText(
            self, "Gia · Quick Reminder",
            "What should I remind you about? Include a date and time:",
            QLineEdit.EchoMode.Normal, "Remind me to ",
        )
        if not accepted or not phrase.strip():
            return
        try:
            title, due_at = parse_reminder_text(phrase)
            create_reminder(title, due_at)
            QMessageBox.information(
                self, "Reminder scheduled",
                f"I'll remind you to {title} on "
                f"{due_at.astimezone().strftime('%d %b %Y at %I:%M %p')}."
            )
        except Exception as error:
            QMessageBox.warning(self, "Couldn't schedule reminder", str(error))

    def show_reminders_dialog(self):
        from datetime import datetime
        from reminders import (
            cancel_reminder, complete_reminder, create_reminder,
            list_reminders, parse_reminder_text,
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("Gia — Reminders")
        dialog.setMinimumSize(560, 390)
        dialog.setStyleSheet("""
            QDialog { background: #08131B; color: #E4F2F1; }
            QLabel { color: #D8F1EE; }
            QListWidget {
                background: #0B1B24; color: #E4F2F1;
                border: 1px solid #28505B; border-radius: 10px;
                padding: 6px; font-size: 10pt;
            }
            QListWidget::item { padding: 10px; border-bottom: 1px solid #19313A; }
            QListWidget::item:selected { background: #16413F; }
            QPushButton {
                color: #D8F1EE; background: #122B35;
                border: 1px solid #28505B; border-radius: 8px;
                padding: 8px 12px; font-weight: 600;
            }
            QPushButton:hover { background: #193A43; border-color: #4B9C98; }
        """)

        layout = QVBoxLayout(dialog)
        heading = QLabel("UPCOMING REMINDERS")
        heading.setStyleSheet(
            "color: #83EBD8; font-size: 10pt; font-weight: 700; letter-spacing: 1px;"
        )
        layout.addWidget(heading)
        reminder_list = QListWidget()
        layout.addWidget(reminder_list, 1)

        def refresh():
            reminder_list.clear()
            for reminder in list_reminders():
                due = datetime.fromisoformat(reminder["due_at"]).astimezone()
                item = QListWidgetItem(
                    f'{due.strftime("%a, %d %b %Y  •  %I:%M %p")}\n'
                    f'{reminder["title"]}'
                )
                item.setData(Qt.ItemDataRole.UserRole, reminder["id"])
                reminder_list.addItem(item)
            if reminder_list.count() == 0:
                reminder_list.addItem("No upcoming reminders.")

        def selected_id():
            item = reminder_list.currentItem()
            return item.data(Qt.ItemDataRole.UserRole) if item else None

        actions = QHBoxLayout()
        add_button = QPushButton("＋  Add reminder")
        complete_button = QPushButton("Mark completed")
        cancel_button = QPushButton("Cancel reminder")
        close_button = QPushButton("Close")
        actions.addWidget(add_button)
        actions.addWidget(complete_button)
        actions.addWidget(cancel_button)
        actions.addWidget(close_button)
        layout.addLayout(actions)

        def add_reminder():
            phrase, accepted = QInputDialog.getText(
                dialog, "Create reminder",
                "What should Gia remind you about? Include a date and time:",
                QLineEdit.EchoMode.Normal, "Remind me to ",
            )
            if not accepted or not phrase.strip():
                return
            try:
                title, due_at = parse_reminder_text(phrase)
                create_reminder(title, due_at)
                QMessageBox.information(
                    dialog, "Reminder scheduled",
                    f"I'll remind you to {title} on "
                    f"{due_at.astimezone().strftime('%d %b %Y at %I:%M %p')}."
                )
                refresh()
            except Exception as error:
                QMessageBox.warning(dialog, "Couldn't schedule reminder", str(error))

        def complete_selected():
            reminder_id = selected_id()
            if not reminder_id:
                QMessageBox.information(
                    dialog, "Select a reminder", "Choose an upcoming reminder first."
                )
                return
            complete_reminder(reminder_id)
            refresh()

        def cancel_selected():
            reminder_id = selected_id()
            if not reminder_id:
                QMessageBox.information(
                    dialog, "Select a reminder", "Choose an upcoming reminder first."
                )
                return
            cancel_reminder(reminder_id)
            refresh()

        add_button.clicked.connect(add_reminder)
        complete_button.clicked.connect(complete_selected)
        cancel_button.clicked.connect(cancel_selected)
        close_button.clicked.connect(dialog.accept)
        refresh()
        dialog.exec()

    # --------------------------------------------------
    # START TEXT OR VOICE CONVERSATION
    # --------------------------------------------------

    def send_message(self):
        message = self.message_input.text().strip()
        image_path = self.selected_image_path

        if (not message and not image_path) or self.is_worker_running():
            return

        if image_path and not message:
            message = "Please describe this image."

        if not image_path and re.search(
            r"\b(?:remind me|set a reminder|create a reminder)\b",
            message, re.IGNORECASE
        ):
            self.add_message("You", message)
            self.message_input.clear()
            try:
                from reminders import create_reminder, parse_reminder_text
                title, due_at = parse_reminder_text(message)
                create_reminder(title, due_at)
                self.add_message(
                    "Gia",
                    f"Of course, sir. I'll remind you to {title} on "
                    f"{due_at.astimezone().strftime('%d %b %Y at %I:%M %p')}."
                )
            except Exception as error:
                self.add_message("Gia", f"I couldn't schedule that reminder: {error}")
            return

        self.add_message("You", message, image_path=image_path)
        self.message_input.clear()
        self.remove_image()
        self.start_worker("text", message, image_path=image_path)

    def toggle_voice_recording(self):
        if self.is_recording:
            self.stop_voice_recording()
        else:
            self.start_voice_recording()

    def start_voice_recording(self):
        if self.is_worker_running() or (
            self.recording_worker is not None and self.recording_worker.isRunning()
        ) or (
            self.live_voice_worker is not None and self.live_voice_worker.isRunning()
        ):
            return

        try:
            from Gia import get_live_system_instruction
            system_instruction = get_live_system_instruction()
        except Exception as error:
            self.add_message("Gia", f"Could not prepare voice chat: {error}")
            return

        self.is_recording = True
        self.recording_mode = "voice_chat"
        self.message_input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.attach_button.setEnabled(False)
        self.dictation_button.setEnabled(False)
        self.screen_view_button.setEnabled(False)
        self.mic_button.setIcon(material_icon("close", "#FFFFFF", 20))
        self.mic_button.setToolTip("End live voice chat")
        self.mic_button.setAccessibleName("End live voice chat")
        self.mic_button.setStyleSheet("""
            QToolButton { background-color: #D94B4B; border: none; border-radius: 12px; }
            QToolButton:hover { background-color: #B93636; }
        """)
        self.message_input.setPlaceholderText(
            "Gia voice chat is active — speak naturally, then press the button to end"
        )
        self.set_status("Connecting to Gia voice chat")
        self.update_intelligence_controls()

        self.live_voice_worker = LiveVoiceChatWorker(system_instruction, self)
        self.live_voice_worker.status_changed.connect(self.set_status)
        self.live_voice_worker.speech_level.connect(self.on_speech_level)
        self.live_voice_worker.error_occurred.connect(self.on_live_voice_error)
        self.live_voice_worker.finished.connect(self.on_live_voice_finished)
        self.live_voice_worker.start()

    def on_live_voice_error(self, error):
        self.add_message("Gia", f"Voice chat encountered a problem: {error}")

    def on_live_voice_finished(self):
        self.is_recording = False
        if self.recording_mode == "voice_chat":
            self.recording_mode = None
        self.live_voice_worker = None
        self.message_input.setEnabled(True)
        self.message_input.setPlaceholderText("Write a message to Gia...")
        self.send_button.setEnabled(True)
        self.attach_button.setEnabled(True)
        self.dictation_button.setEnabled(True)
        self.mic_button.setEnabled(True)
        self.screen_view_button.setEnabled(True)
        self.mic_button.setIcon(material_icon("mic", COLORS["forest"], 22))
        self.mic_button.setToolTip("Start live voice chat with Gia")
        self.mic_button.setAccessibleName("Start live voice chat with Gia")
        self.mic_button.setStyleSheet(f"""
            QToolButton {{
                background-color: {COLORS['surface_soft']};
                border: none;
                border-radius: 12px;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
        """)
        self.set_status("Idle")
        self.update_intelligence_controls()
        if self._close_when_worker_finishes:
            self._close_when_worker_finishes = False
            QTimer.singleShot(0, self.close)

    def toggle_dictation_recording(self):
        if self.is_recording:
            if self.recording_mode == "dictation":
                self.stop_voice_recording()
            return
        self.start_dictation_recording()

    def start_dictation_recording(self):
        if self.is_worker_running() or (
            self.recording_worker is not None and self.recording_worker.isRunning()
        ):
            return

        self.is_recording = True
        self.recording_mode = "dictation"
        self.message_input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.attach_button.setEnabled(False)
        self.mic_button.setEnabled(False)
        self.screen_view_button.setEnabled(False)
        self.dictation_button.setText("■")
        self.dictation_button.setStyleSheet(
            "QToolButton { color: white; background: #D94B4B; border: none; border-radius: 12px; font-weight: 700; }"
        )
        self.set_status("Listening")
        self.message_input.setPlaceholderText("Dictation recording… click Aa to finish")

        self.recording_worker = RecordingWorker()
        self.recording_worker.recording_started.connect(
            lambda: self.set_status("Listening")
        )
        self.recording_worker.transcription_ready.connect(self.on_transcription_ready)
        self.recording_worker.error_occurred.connect(self.on_recording_error)
        self.recording_worker.finished.connect(self.on_recording_finished)
        self.recording_worker.start()

    def stop_voice_recording(self):
        if not self.is_recording:
            return
        mode = self.recording_mode
        if mode == "voice_chat":
            if self.live_voice_worker is not None and self.live_voice_worker.isRunning():
                self.is_recording = False
                self.live_voice_worker.stop()
                self.mic_button.setEnabled(False)
                self.message_input.setPlaceholderText("Ending Gia voice chat…")
                self.set_status("Ending voice chat")
            return
        if self.recording_worker is None:
            return
        self.is_recording = False
        self.recording_worker.stop_recording()
        self.dictation_button.setEnabled(False)
        self.dictation_button.setText("…")
        self.dictation_button.setToolTip("Transcribing dictation…")
        self.message_input.setPlaceholderText("Transcribing dictation…")
        self.set_status("Transcribing dictation")

    def on_transcription_ready(self, transcript):
        # Wait until the recording worker has exited before routing the text
        # to either the dictation composer or the voice-chat response flow.
        self._pending_voice_transcript = transcript.strip()

    def on_recording_error(self, error):
        self.add_message("Gia", f"I couldn't transcribe that recording: {error}")

    def on_recording_finished(self):
        mode = self.recording_mode
        self.is_recording = False
        self.recording_mode = None
        self.recording_worker = None
        self.message_input.setEnabled(True)
        self.message_input.setPlaceholderText("Write a message to Gia...")
        self.send_button.setEnabled(True)
        self.attach_button.setEnabled(True)
        self.dictation_button.setEnabled(True)
        self.dictation_button.setText("Aa")
        self.dictation_button.setToolTip("Dictate text into the message box")
        self.dictation_button.setStyleSheet(f"""
            QToolButton {{
                color: {COLORS['forest']};
                background-color: {COLORS['surface_soft']};
                border: none; border-radius: 12px;
                font-weight: 700; font-size: 11pt;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
        """)
        self.mic_button.setEnabled(True)
        self.screen_view_button.setEnabled(True)
        self.mic_button.setIcon(material_icon("mic", COLORS["forest"], 22))
        self.mic_button.setToolTip("Start live voice chat with Gia")
        self.mic_button.setAccessibleName("Start live voice chat with Gia")
        self.update_intelligence_controls()
        self.mic_button.setStyleSheet(f"""
            QToolButton {{
                background-color: {COLORS['surface_soft']};
                border: none;
                border-radius: 12px;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
        """)
        self.set_status("Idle")

        transcript = self._pending_voice_transcript
        self._pending_voice_transcript = None
        if transcript and mode == "dictation":
            existing = self.message_input.text().strip()
            combined = f"{existing} {transcript}".strip()
            self.message_input.setText(combined)
            self.message_input.setFocus()

        if self._close_when_worker_finishes:
            self._close_when_worker_finishes = False
            QTimer.singleShot(0, self.close)

    # --------------------------------------------------
    # WORKER MANAGEMENT
    # --------------------------------------------------

    def is_worker_running(self):
        return self.worker is not None and self.worker.isRunning()

    def start_worker(self, mode, message="", image_path=None):
        self.set_busy(True)

        self.worker = GiaWorker(mode, message, image_path)
        self.worker.status_changed.connect(self.set_status)
        self.worker.speech_level.connect(self.on_speech_level)
        self.worker.user_message_received.connect(
            lambda text: self.add_message("You", text)
        )
        self.worker.typing_started.connect(self.show_typing_indicator)
        self.worker.text_chunk_received.connect(self.append_response_chunk)
        self.worker.response_finished.connect(self.finish_streamed_text)
        self.worker.error_occurred.connect(self.on_ai_error)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.start()

    def on_ai_error(self, error):
        self.add_message("Gia", f"Sorry sir, something went wrong: {error}")

    def on_worker_finished(self):
        self.typing_timer.stop()
        self.set_status("Idle")
        self.set_busy(False)
        self.worker = None
        if self._pending_screen_image_path:
            try:
                os.unlink(self._pending_screen_image_path)
            except OSError:
                pass
            self._pending_screen_image_path = None
        self.message_input.setFocus()

        if self._close_when_worker_finishes:
            self._close_when_worker_finishes = False
            QTimer.singleShot(0, self.close)

    # --------------------------------------------------
    # WINDOW CLOSE
    # --------------------------------------------------

    def closeEvent(self, event):
        if hasattr(self, "system_monitor_timer"):
            self.system_monitor_timer.stop()

        if hasattr(self, "music_monitor") and self.music_monitor.isRunning():
            self.music_monitor.stop()
            if not self.music_monitor.wait(1800):
                self._close_when_worker_finishes = True
                self.setWindowTitle("Gia — Stopping music awareness…")
                self.music_monitor.finished.connect(
                    lambda: QTimer.singleShot(0, self.close)
                )
                event.ignore()
                return

        if (
            self.startup_greeting_worker is not None
            and self.startup_greeting_worker.isRunning()
        ):
            self._close_when_worker_finishes = True
            self.setWindowTitle("Gia — Finishing startup greeting…")
            self.startup_greeting_worker.finished.connect(
                lambda: QTimer.singleShot(0, self.close)
            )
            event.ignore()
            return

        if (
            self.autonomous_comment_worker is not None
            and self.autonomous_comment_worker.isRunning()
        ):
            self._close_when_worker_finishes = True
            self.setWindowTitle("Gia — Finishing a conversation…")
            self.autonomous_comment_worker.finished.connect(
                lambda: QTimer.singleShot(0, self.close)
            )
            event.ignore()
            return

        if (
            self.vibe_comment_worker is not None
            and self.vibe_comment_worker.isRunning()
        ):
            self._close_when_worker_finishes = True
            self.setWindowTitle("Gia — Finishing music comment…")
            self.vibe_comment_worker.finished.connect(
                lambda: QTimer.singleShot(0, self.close)
            )
            event.ignore()
            return

        live_voice_active = (
            self.live_voice_worker is not None
            and self.live_voice_worker.isRunning()
        )
        if live_voice_active:
            self._close_when_worker_finishes = True
            self.live_voice_worker.stop()
            self.setWindowTitle("Gia — Ending voice chat…")
            event.ignore()
            return

        recording_active = (
            self.recording_worker is not None
            and self.recording_worker.isRunning()
        )
        if recording_active:
            self._close_when_worker_finishes = True
            self.recording_worker.stop_recording()
            self.setWindowTitle("Gia — Stopping recording…")
            event.ignore()
            return

        if self.is_worker_running():
            # Local model inference and speech playback cannot be safely force-killed.
            # Keep the window responsive until the worker has cleaned up.
            self._close_when_worker_finishes = True
            self.setWindowTitle("Gia — Finishing current task…")
            self.set_busy(True)
            event.ignore()
            return

        event.accept()


# --------------------------------------------------
# APPLICATION ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    # Packaged builds start with Windows after installation. Source runs stay
    # manual so a moving development checkout is never written into Startup.
    if getattr(sys, "frozen", False):
        try:
            from startup import ensure_packaged_windows_startup_entry
            ensure_packaged_windows_startup_entry()
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = GiaWindow()
    window.show()

    sys.exit(app.exec())
