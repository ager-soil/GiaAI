import queue
import re
import sys
import threading

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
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

    def __init__(self, mode, message=""):
        super().__init__()
        self.mode = mode
        self.message = message

    def run(self):
        audio_queue = queue.Queue()
        audio_errors = []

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

            # The audio consumer speaks completed sentences while the
            # text producer continues receiving Gemini response chunks.
            def play_queued_sentences():
                while True:
                    sentence = audio_queue.get()

                    if sentence is None:
                        break

                    try:
                        self.status_changed.emit("Speaking")
                        stream_speak(sentence)
                    except Exception as error:
                        audio_errors.append(str(error))
                    finally:
                        self.status_changed.emit("Thinking")

            audio_thread = threading.Thread(
                target=play_queued_sentences,
                name="GiaAudioStream",
                daemon=True
            )
            audio_thread.start()

            text_buffer = ""

            def receive_text_chunk(chunk):
                nonlocal text_buffer

                self.text_chunk_received.emit(chunk)
                text_buffer += chunk

                # Queue each complete sentence for speech immediately.
                while True:
                    match = re.search(r"(?<=[.!?])\s+", text_buffer)
                    if not match:
                        break

                    sentence = text_buffer[:match.start()].strip()
                    text_buffer = text_buffer[match.end():]

                    if sentence:
                        audio_queue.put(sentence)

            try:
                think_stream(user_text, receive_text_chunk)

                # Speak any final words that do not end in punctuation.
                if text_buffer.strip():
                    audio_queue.put(text_buffer.strip())

                self.response_finished.emit()

            finally:
                audio_queue.put(None)
                audio_thread.join()

            if audio_errors:
                self.error_occurred.emit(
                    "The text response was received, but speech playback "
                    f"encountered an issue: {audio_errors[0]}"
                )

        except Exception as error:
            self.error_occurred.emit(str(error))


# --------------------------------------------------
# MAIN WINDOW
# --------------------------------------------------

class GiaWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Gia — Personal AI Assistant")
        self.setMinimumSize(850, 600)
        self.resize(1100, 750)

        self.worker = None
        self.active_gia_message = None
        self.typing_dots = 0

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
        main_layout.addWidget(self.create_chat_area(), 1)
        main_layout.addWidget(self.create_voice_panel())
        main_layout.addWidget(self.create_input_panel())

    # --------------------------------------------------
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

        self.status_label = QLabel("● IDLE")
        self.status_label.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setMinimumWidth(125)

        layout.addLayout(identity)
        layout.addStretch()
        layout.addWidget(self.status_label)

        return header

    # --------------------------------------------------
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

        self.add_message(
            "Gia",
            "Good day, sir. I'm ready whenever you need me."
        )

        return container

    # --------------------------------------------------
    # CHAT MESSAGE
    # --------------------------------------------------

    def add_message(self, sender, message):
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
    # VOICE PANEL
    # --------------------------------------------------

    def create_voice_panel(self):
        panel = QFrame()
        panel.setStyleSheet(
            f"""
            QFrame {{
                background-color: {COLORS['surface_soft']};
                border: 1px solid {COLORS['border']};
                border-radius: 18px;
            }}
            """
        )

        layout = QHBoxLayout(panel)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(16)

        voice_info = QVBoxLayout()
        voice_info.setSpacing(4)

        title = QLabel("Voice assistant")
        title.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title.setStyleSheet(
            f"color: {COLORS['forest']}; border: none;"
        )

        self.voice_description = QLabel("Gia is ready to listen")
        self.voice_description.setFont(QFont("Segoe UI", 9))
        self.voice_description.setStyleSheet(
            f"color: {COLORS['muted']}; border: none;"
        )

        voice_info.addWidget(title)
        voice_info.addWidget(self.voice_description)

        self.mic_button = QPushButton("🎙  Start listening")
        self.mic_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_button.setMinimumHeight(44)
        self.mic_button.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {COLORS['forest']};
                color: white;
                border: none;
                border-radius: 13px;
                padding: 10px 20px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {COLORS['teal']};
            }}
            QPushButton:disabled {{
                background-color: {COLORS['sage']};
            }}
            """
        )
        self.mic_button.clicked.connect(self.start_voice)

        layout.addLayout(voice_info)
        layout.addStretch()
        layout.addWidget(self.mic_button)

        return panel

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
                border-radius: 16px;
            }}
            """
        )

        layout = QHBoxLayout(panel)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText(
            "Write a message to Gia..."
        )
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

        self.send_button = QPushButton("Send  ➤")
        self.send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_button.setMinimumHeight(42)
        self.send_button.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {COLORS['teal']};
                color: white;
                border: none;
                border-radius: 11px;
                padding: 9px 19px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {COLORS['forest']};
            }}
            QPushButton:disabled {{
                background-color: {COLORS['sage']};
            }}
            """
        )
        self.send_button.clicked.connect(self.send_message)

        layout.addWidget(self.message_input, 1)
        layout.addWidget(self.send_button)

        return panel

    # --------------------------------------------------
    # STATUS AND BUSY STATE
    # --------------------------------------------------

    def set_status(self, status):
        status_styles = {
            "Idle": (COLORS["forest"], "● IDLE"),
            "Listening": (COLORS["teal"], "● LISTENING"),
            "Thinking": (COLORS["thinking"], "● THINKING"),
            "Speaking": (COLORS["speaking"], "● SPEAKING"),
        }

        color, label = status_styles[status]
        self.status_label.setText(label)
        self.status_label.setStyleSheet(
            f"""
            color: {color};
            background-color: {COLORS['surface_soft']};
            border: none;
            border-radius: 12px;
            padding: 10px 14px;
            """
        )

        descriptions = {
            "Idle": "Gia is ready to listen",
            "Listening": "Gia is listening to you...",
            "Thinking": "Gia is preparing her response...",
            "Speaking": "Gia is speaking while writing...",
        }
        self.voice_description.setText(descriptions[status])

    def set_busy(self, busy):
        self.message_input.setEnabled(not busy)
        self.send_button.setEnabled(not busy)
        self.mic_button.setEnabled(not busy)

        if busy:
            self.mic_button.setText("Gia is working...")
        else:
            self.mic_button.setText("🎙  Start listening")

    # --------------------------------------------------
    # START TEXT OR VOICE CONVERSATION
    # --------------------------------------------------

    def send_message(self):
        message = self.message_input.text().strip()

        if not message or self.is_worker_running():
            return

        self.add_message("You", message)
        self.message_input.clear()
        self.start_worker("text", message)

    def start_voice(self):
        if self.is_worker_running():
            return

        self.start_worker("voice")

    # --------------------------------------------------
    # WORKER MANAGEMENT
    # --------------------------------------------------

    def is_worker_running(self):
        return self.worker is not None and self.worker.isRunning()

    def start_worker(self, mode, message=""):
        self.set_busy(True)

        self.worker = GiaWorker(mode, message)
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

    # --------------------------------------------------
    # WINDOW CLOSE
    # --------------------------------------------------

    def closeEvent(self, event):
        if self.is_worker_running():
            self.worker.wait()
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
