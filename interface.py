import queue
import re
import sys
import threading
import os

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QIcon, QPainter, QPixmap, QPen, QBrush,
    QLinearGradient, QRadialGradient, QPainterPath
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QToolButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


# --------------------------------------------------
# GIA COLOR THEME — CALM AGRITECH
# --------------------------------------------------

COLORS = {
    "background": "#F3F7F2",
    "surface": "#FFFFFF",
    "surface_soft": "#EAF2E9",
    "forest": "#174D3A",
    "sage": "#7C9B82",
    "teal": "#438D87",
    "text": "#20372D",
    "muted": "#829389",
    "border": "#DCE7DC",
    "user_bubble": "#E5F0E5",
    "thinking": "#A87935",
    "speaking": "#527CBA",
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
# BACKGROUND WORKER
# Streams text and queues sentence-sized TTS jobs.
# Audio generation/playback runs alongside text generation.
# --------------------------------------------------

class GiaWorker(QThread):
    status_changed = Signal(str)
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
                    batch = audio_queue.get()
                    if batch is None:
                        break

                    try:
                        self.status_changed.emit("Speaking")
                        # Use Gia's standalone playback path for each batch.
                        # This lets sounddevice open/close the device cleanly
                        # and avoids a persistent stream blocking audio output.
                        stream_speak(batch)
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
                if force or len(pending_sentences) >= 3 or len(batch_text) >= 320:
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


# GIA HOLOGRAPHIC AVATAR
# Real-time 3D translucent wire-mesh sculpture rendered with OpenGL.
# --------------------------------------------------

class GiaAvatar(QOpenGLWidget):
    """Animated, faceless glass-hologram bust rendered as real-time 3D geometry."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.phase = 0.0
        self.setMinimumHeight(340)
        self.setMinimumWidth(250)
        self.setAutoFillBackground(False)
        self.setUpdateBehavior(QOpenGLWidget.UpdateBehavior.PartialUpdate)
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(33)
        self.animation_timer.timeout.connect(self.advance_animation)
        self.animation_timer.start()

    def set_state(self, state):
        self.state = state.lower()
        self.update()

    def advance_animation(self):
        self.phase += 0.018 if self.state == "idle" else 0.043
        self.update()

    def initializeGL(self):
        from OpenGL.GL import (
            glClearColor, glEnable, glBlendFunc, glDepthFunc, glHint,
            GL_BLEND, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA,
            GL_DEPTH_TEST, GL_LEQUAL, GL_LINE_SMOOTH,
            GL_LINE_SMOOTH_HINT, GL_NICEST
        )
        glClearColor(0.012, 0.035, 0.043, 0.0)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glEnable(GL_LINE_SMOOTH)
        glHint(GL_LINE_SMOOTH_HINT, GL_NICEST)

    def resizeGL(self, width, height):
        from OpenGL.GL import glViewport
        glViewport(0, 0, max(1, width), max(1, height))

    def _face_point(self, lat, lon):
        import math
        # A tapered, softly sculpted head silhouette: broad temples,
        # narrower jaw and a smooth featureless chin.
        y = 1.34 - 2.30 * lat / 48
        ring = math.sin(math.pi * lat / 48)
        jaw = 0.78 + 0.22 * max(0.0, min(1.0, (y + 0.82) / 0.95))
        rx = 0.73 * ring * jaw
        rz = 0.56 * ring * (0.94 + 0.06 * jaw)
        return (rx * math.cos(lon), y, rz * math.sin(lon))

    def _draw_head(self, GL):
        import math
        from OpenGL.GL import glBegin, glEnd, glColor4f, glVertex3f, GL_QUAD_STRIP, GL_LINE_STRIP
        # Translucent glass volume with a soft cyan-to-blue vertical tint.
        for lat in range(48):
            yblend = lat / 48
            glBegin(GL_QUAD_STRIP)
            for j in range(97):
                lon = 2 * math.pi * j / 96
                for row in (lat, lat + 1):
                    x, y, z = self._face_point(row, lon)
                    shade = row / 48
                    glColor4f(0.22 + 0.10 * shade, 0.78 + 0.16 * shade,
                              0.91 + 0.07 * shade, 0.075 + 0.035 * (1 - shade))
                    glVertex3f(x, y, z)
            glEnd()

        # Fine latitude/longitude filaments embedded in the glass.
        glColor4f(0.40, 0.96, 1.0, 0.42)
        for lat in range(3, 46, 2):
            glBegin(GL_LINE_STRIP)
            for j in range(97):
                p = self._face_point(lat, 2 * math.pi * j / 96)
                glVertex3f(*p)
            glEnd()
        for j in range(0, 96, 4):
            glBegin(GL_LINE_STRIP)
            for lat in range(1, 48):
                glVertex3f(*self._face_point(lat, 2 * math.pi * j / 96))
            glEnd()

        # A few brighter contour arcs make the silhouette read as glass.
        for lat in (5, 8, 12, 17, 23, 29, 35, 40, 44):
            glColor4f(0.40, 0.98, 1.0, 0.48 if lat in (8, 40) else 0.22)
            glBegin(GL_LINE_STRIP)
            for j in range(97):
                glVertex3f(*self._face_point(lat, 2 * math.pi * j / 96))
            glEnd()

    def _draw_hair(self, GL):
        import math
        from OpenGL.GL import glBegin, glEnd, glColor4f, glVertex3f, GL_LINE_STRIP
        # Crown sweep and long, individually animated holographic filaments.
        for side in (-1, 1):
            for strand in range(25):
                phase = self.phase * (0.70 + strand * 0.006) + strand * 0.29
                offset = strand * 0.014
                alpha = max(0.13, 0.76 - strand * 0.022)
                glColor4f(0.20 + 0.10 * (strand % 3), 0.88 + 0.10 * (strand % 2),
                          1.0, alpha)
                glBegin(GL_LINE_STRIP)
                for step in range(49):
                    t = step / 48
                    # Each filament sweeps from the crown, over the temple,
                    # and streams behind the shoulder in a loose S-curve.
                    x = side * (0.10 + 0.28*t + 0.53*t*t + offset)
                    y = 1.48 - 2.82*t + 0.14*math.sin(t*math.pi*2 + phase)
                    z = 0.36 + 0.16*math.sin(t*math.pi) + 0.11*math.cos(phase + t*3.2)
                    x += side * 0.055 * math.sin(phase + t*4.0) * t
                    glVertex3f(x, y, z)
                glEnd()

        # Swept cap strands over the crown, creating the layered hair silhouette.
        for strand in range(19):
            phase = self.phase * 0.16 + strand * 0.22
            glColor4f(0.22, 0.91, 1.0, 0.20 + (strand % 4) * 0.055)
            glBegin(GL_LINE_STRIP)
            for step in range(41):
                t = step / 40
                angle = -2.55 + 2.35*t
                x = 0.78 * math.cos(angle)
                y = 1.12 + 0.34 * math.sin(angle) + 0.035*math.sin(phase + t*5)
                z = 0.10 + 0.48*t + 0.04*math.sin(phase + t*3)
                glVertex3f(x, y, z)
            glEnd()

    def _draw_shoulders_and_drape(self, GL):
        import math
        from OpenGL.GL import glBegin, glEnd, glColor4f, glVertex3f, GL_QUAD_STRIP, GL_LINE_STRIP
        # Narrow luminous neck joins the featureless head to the bust.
        for band in range(18):
            y0 = -0.58 - 0.56 * band / 18
            y1 = -0.58 - 0.56 * (band + 1) / 18
            r0 = 0.245 + 0.105 * band / 18
            r1 = 0.245 + 0.105 * (band + 1) / 18
            glBegin(GL_QUAD_STRIP)
            for j in range(49):
                a = 2 * math.pi * j / 48
                for y, radius in ((y0, r0), (y1, r1)):
                    glColor4f(0.25, 0.88, 0.91, 0.105)
                    glVertex3f(radius * math.cos(a), y, radius * 0.82 * math.sin(a))
            glEnd()

        # Shoulder and upper torso volume, softly translucent.
        for band in range(22):
            v0 = band / 22
            v1 = (band + 1) / 22
            glBegin(GL_QUAD_STRIP)
            for j in range(65):
                a = 2 * math.pi * j / 64
                for v in (v0, v1):
                    width = 0.28 + 0.92 * v
                    x = width * math.cos(a)
                    y = -0.70 - 0.82 * v + 0.20 * abs(math.cos(a))
                    z = 0.34 * math.sin(a) - 0.06
                    glColor4f(0.16, 0.83 + 0.10*v, 0.82 + 0.16*v, 0.08)
                    glVertex3f(x, y, z)
            glEnd()

        # Delicate diagonal glass ribbons echo the draped holographic garment.
        for ribbon in range(9):
            glColor4f(0.20, 0.92, 0.88, 0.25 + (ribbon % 3) * 0.08)
            glBegin(GL_LINE_STRIP)
            for step in range(65):
                t = step / 64
                x = -1.02 + 2.04*t
                y = -0.78 - 0.48*math.sin(t*math.pi) - ribbon*0.025
                z = 0.36 + 0.08*math.sin(t*math.pi*2 + ribbon*0.18)
                glVertex3f(x, y, z)
            glEnd()

        # Fine mesh curves across the shoulders.
        for row in range(1, 10):
            glColor4f(0.32, 0.91, 0.87, 0.20)
            glBegin(GL_LINE_STRIP)
            for step in range(49):
                t = step / 48
                x = -1.12 + 2.24*t
                y = -1.18 - row*0.025 + 0.20*math.sin(t*math.pi)
                z = 0.25 + 0.09*math.cos(t*math.pi*2 + row*0.2)
                glVertex3f(x, y, z)
            glEnd()

    def paintGL(self):
        import math
        from OpenGL.GL import (
            glClear, GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
            glMatrixMode, GL_PROJECTION, GL_MODELVIEW, glLoadIdentity,
            glFrustum, glTranslatef, glRotatef, glScalef, glPushMatrix, glPopMatrix,
            glColor4f, glBegin, glEnd, glVertex3f, GL_LINES, glLineWidth
        )
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        aspect = max(1, self.width()) / max(1, self.height())
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        near_plane = 0.1
        top = near_plane * math.tan(math.radians(31.0) / 2.0)
        glFrustum(-top*aspect, top*aspect, -top, top, near_plane, 40.0)

        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        glTranslatef(0.0, -0.02, -5.15)
        yaw = math.sin(self.phase * 0.20) * (1.3 if self.state == "idle" else 2.4)
        breath = 1.0 + math.sin(self.phase * 1.05) * 0.009
        glRotatef(yaw, 0.0, 1.0, 0.0)
        glScalef(breath, breath, breath)

        # Soft halo rings behind the sculpture.
        glColor4f(0.12, 0.82, 0.82, 0.16)
        glLineWidth(1.2)
        glBegin(GL_LINES)
        for i in range(48):
            a = i * math.pi * 2 / 48
            x, y = math.cos(a)*1.17, math.sin(a)*1.17
            glVertex3f(x, y, -0.58)
            glVertex3f(x*1.018, y*1.018, -0.58)
        glEnd()

        glPushMatrix()
        self._draw_shoulders_and_drape(None)
        self._draw_head(None)
        self._draw_hair(None)
        glPopMatrix()

        # Drifting light motes around the hair and shoulders.
        for i in range(24):
            a = self.phase*0.18 + i*math.pi*2/24
            x = math.cos(a) * (1.02 + (i % 4)*0.10)
            y = -1.05 + ((self.phase*0.10 + i*0.17) % 2.85)
            z = 0.50 + math.sin(a)*0.24
            alpha = 0.25 + 0.35*(0.5 + 0.5*math.sin(self.phase + i))
            glColor4f(0.30, 1.0, 0.88, alpha)
            glBegin(GL_LINES)
            glVertex3f(x-0.012, y, z)
            glVertex3f(x+0.012, y, z)
            glEnd()
        glLineWidth(1.0)


# MAIN WINDOW
# --------------------------------------------------

class GiaWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Gia — Personal AI Assistant")
        self.setMinimumSize(850, 600)
        self.resize(1100, 750)

        self.worker = None
        self.recording_worker = None
        self.is_recording = False
        self.active_gia_message = None
        self.typing_dots = 0
        self.selected_image_path = None
        self._close_when_worker_finishes = False

        self.typing_timer = QTimer(self)
        self.typing_timer.setInterval(350)
        self.typing_timer.timeout.connect(self.animate_typing_indicator)

        self.build_interface()
        self.set_status("Idle")

    # --------------------------------------------------
    # INTERFACE STRUCTURE
    # --------------------------------------------------

    def build_interface(self):
        central = QWidget()
        central.setStyleSheet(
            f"background-color: {COLORS['background']};"
        )
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(28, 22, 28, 22)
        main_layout.setSpacing(18)

        main_layout.addWidget(self.create_header())

        workspace = QHBoxLayout()
        workspace.setSpacing(16)
        workspace.addWidget(self.create_gia_panel(), 0)

        conversation_column = QVBoxLayout()
        conversation_column.setSpacing(14)
        conversation_column.addWidget(self.create_chat_area(), 1)
        conversation_column.addWidget(self.create_input_panel(), 0)
        workspace.addLayout(conversation_column, 1)

        main_layout.addLayout(workspace, 1)

    # --------------------------------------------------
    # GIA PERSONALITY PANEL
    # --------------------------------------------------

    def create_gia_panel(self):
        panel = QFrame()
        panel.setObjectName("giaPersonalityPanel")
        panel.setFixedWidth(326)
        panel.setStyleSheet("""
            QFrame#giaPersonalityPanel {
                background-color: #071619;
                border: 1px solid #1B4544;
                border-radius: 22px;
            }
        """)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(10)

        # Gia's sculpture occupies the upper part of the side panel.
        self.avatar = GiaAvatar()
        layout.addWidget(self.avatar, 3)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background: #1D4140; border: none;")
        layout.addWidget(divider)

        workspace_title = QLabel("PERSONAL WORKSPACE")
        workspace_title.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        workspace_title.setStyleSheet(
            "color: #83BFAF; letter-spacing: 1.4px; border: none;"
        )
        layout.addWidget(workspace_title)

        def workspace_tile(title, description):
            tile = QFrame()
            tile.setStyleSheet("""
                QFrame {
                    background: #102629;
                    border: 1px solid #1B3D3F;
                    border-radius: 11px;
                }
            """)
            tile_layout = QVBoxLayout(tile)
            tile_layout.setContentsMargins(10, 8, 8, 8)
            tile_layout.setSpacing(2)

            title_label = QLabel(title)
            title_label.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            title_label.setStyleSheet("color: #D9F5ED; border: none;")

            description_label = QLabel(description)
            description_label.setFont(QFont("Segoe UI", 7))
            description_label.setStyleSheet("color: #82A69D; border: none;")

            tile_layout.addWidget(title_label)
            tile_layout.addWidget(description_label)
            return tile

        row_one = QHBoxLayout()
        row_one.setSpacing(8)
        row_one.addWidget(workspace_tile("My Day", "Daily overview"), 1)
        row_one.addWidget(workspace_tile("Reminders", "Things to remember"), 1)

        row_two = QHBoxLayout()
        row_two.setSpacing(8)
        row_two.addWidget(workspace_tile("Quick Notes", "Saved thoughts"), 1)
        row_two.addWidget(workspace_tile("My Files", "Personal documents"), 1)

        layout.addLayout(row_one)
        layout.addLayout(row_two)
        return panel

    # HEADER
    # --------------------------------------------------

    def create_header(self):
        header = QFrame()
        header.setStyleSheet(
            f"""
            QFrame {{
                background-color: {COLORS['surface']};
                border: 1px solid {COLORS['border']};
                border-radius: 18px;
            }}
            """
        )

        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 16, 22, 16)

        identity = QVBoxLayout()
        identity.setSpacing(3)

        name = QLabel("Gia")
        name.setFont(QFont("Segoe UI", 23, QFont.Weight.Bold))
        name.setStyleSheet(
            f"color: {COLORS['forest']}; border: none;"
        )

        subtitle = QLabel("YOUR PERSONAL AI ASSISTANT")
        subtitle.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        subtitle.setStyleSheet(
            f"color: {COLORS['muted']}; letter-spacing: 2px; border: none;"
        )

        identity.addWidget(name)
        identity.addWidget(subtitle)

        layout.addLayout(identity)
        layout.addStretch()
        return header

    # CHAT AREA
    # --------------------------------------------------

    def create_chat_area(self):
        container = QFrame()
        container.setStyleSheet(
            f"""
            QFrame {{
                background-color: {COLORS['surface']};
                border: 1px solid {COLORS['border']};
                border-radius: 20px;
            }}
            """
        )

        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(15)

        heading = QLabel("Conversation")
        heading.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))
        heading.setStyleSheet(
            f"color: {COLORS['forest']}; border: none;"
        )

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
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

        layout.addWidget(heading)
        layout.addWidget(self.chat_scroll, 1)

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
        bubble.setMaximumWidth(650)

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
                self.active_gia_message.setText(
                    "I'm sorry sir, I couldn't generate a response."
                )

        self.active_gia_message = None

    # --------------------------------------------------
    # MESSAGE INPUT
    # --------------------------------------------------

    def create_input_panel(self):
        panel = QFrame()
        panel.setStyleSheet(
            f"""
            QFrame {{
                background-color: {COLORS['surface']};
                border: 1px solid {COLORS['border']};
                border-radius: 18px;
            }}
            """
        )

        outer = QVBoxLayout(panel)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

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
        self.mic_button.setToolTip("Start voice recording")
        self.mic_button.setAccessibleName("Start voice recording")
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
        composer.addWidget(self.mic_button)
        composer.addWidget(self.send_button)
        outer.addLayout(composer)
        return panel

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

    def set_status(self, status):
        # Activity is expressed through Gia's animated sculpture, not text badges.
        self.avatar.set_state(status)

    def set_busy(self, busy):
        self.message_input.setEnabled(not busy)
        self.send_button.setEnabled(not busy)
        self.mic_button.setEnabled(not busy)
        self.attach_button.setEnabled(not busy)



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
        ):
            return

        self.is_recording = True
        self.message_input.setEnabled(False)
        self.send_button.setEnabled(False)
        self.attach_button.setEnabled(False)
        self.mic_button.setIcon(material_icon("close", "#FFFFFF", 20))
        self.mic_button.setToolTip("Stop recording")
        self.mic_button.setAccessibleName("Stop recording")
        self.mic_button.setStyleSheet("""
            QToolButton { background-color: #D94B4B; border: none; border-radius: 12px; }
            QToolButton:hover { background-color: #B93636; }
        """)
        self.set_status("Listening")
        self.message_input.setPlaceholderText("Listening… click stop when finished")

        self.recording_worker = RecordingWorker()
        self.recording_worker.recording_started.connect(
            lambda: self.set_status("Listening")
        )
        self.recording_worker.transcription_ready.connect(self.on_transcription_ready)
        self.recording_worker.error_occurred.connect(self.on_recording_error)
        self.recording_worker.finished.connect(self.on_recording_finished)
        self.recording_worker.start()

    def stop_voice_recording(self):
        if not self.is_recording or self.recording_worker is None:
            return
        self.is_recording = False
        self.recording_worker.stop_recording()
        self.mic_button.setEnabled(False)
        self.mic_button.setIcon(material_icon("mic", COLORS["muted"], 20))
        self.mic_button.setToolTip("Transcribing recording…")
        self.mic_button.setAccessibleName("Transcribing recording")
        self.message_input.setPlaceholderText("Transcribing audio…")

    def on_transcription_ready(self, transcript):
        self.message_input.setText(transcript)
        self.message_input.setFocus()
        self.message_input.setCursorPosition(len(transcript))

    def on_recording_error(self, error):
        self.add_message("Gia", f"I couldn't transcribe that recording: {error}")

    def on_recording_finished(self):
        self.is_recording = False
        self.recording_worker = None
        self.message_input.setEnabled(True)
        self.message_input.setPlaceholderText("Write a message to Gia...")
        self.send_button.setEnabled(True)
        self.attach_button.setEnabled(True)
        self.mic_button.setEnabled(True)
        self.mic_button.setIcon(material_icon("mic", COLORS["forest"], 22))
        self.mic_button.setToolTip("Start voice recording")
        self.mic_button.setAccessibleName("Start voice recording")
        self.mic_button.setStyleSheet(f"""
            QToolButton {{
                background-color: {COLORS['surface_soft']};
                border: none;
                border-radius: 12px;
            }}
            QToolButton:hover {{ background-color: {COLORS['border']}; }}
        """)
        self.set_status("Idle")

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
        self.message_input.setFocus()

        if self._close_when_worker_finishes:
            self._close_when_worker_finishes = False
            QTimer.singleShot(0, self.close)

    # --------------------------------------------------
    # WINDOW CLOSE
    # --------------------------------------------------

    def closeEvent(self, event):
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
            # Network calls cannot be safely force-killed. Keep the window
            # responsive and close automatically when the worker has cleaned up.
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
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = GiaWindow()
    window.show()

    sys.exit(app.exec())
