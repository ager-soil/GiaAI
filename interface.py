import sys

from PySide6.QtCore import Qt, QThread, Signal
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
# Runs listening, Gemini and speech away from the UI.
# --------------------------------------------------

class GiaWorker(QThread):
    status_changed = Signal(str)
    user_message_received = Signal(str)
    response_received = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, mode, message=""):
        super().__init__()
        self.mode = mode
        self.message = message

    def run(self):
        try:
            # Import only inside the worker. This keeps the GUI
            # independent from Gia's microphone and API startup.
            from Gia import listen, think, speak

            if self.mode == "voice":
                self.status_changed.emit("Listening")
                user_text = listen()

                if not user_text or not user_text.strip():
                    raise RuntimeError("I couldn't hear any speech. Please try again.")

                user_text = user_text.strip()
                self.user_message_received.emit(user_text)
            else:
                user_text = self.message.strip()

            self.status_changed.emit("Thinking")
            answer = think(user_text)

            if not answer or not answer.strip():
                raise RuntimeError("Gia received an empty response from Gemini.")

            self.response_received.emit(answer.strip())

            self.status_changed.emit("Speaking")
            speak(answer.strip())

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

        # Scroll to the newest message after the layout updates.
        self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()
        )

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
            "Thinking": "Gia is processing your request...",
            "Speaking": "Gia is responding...",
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
    # START TEXT CONVERSATION
    # --------------------------------------------------

    def send_message(self):
        message = self.message_input.text().strip()

        if not message or self.is_worker_running():
            return

        self.add_message("You", message)
        self.message_input.clear()
        self.start_worker("text", message)

    # --------------------------------------------------
    # START VOICE CONVERSATION
    # --------------------------------------------------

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
        self.worker.response_received.connect(
            lambda answer: self.add_message("Gia", answer)
        )
        self.worker.error_occurred.connect(self.on_ai_error)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.start()

    def on_ai_error(self, error):
        self.add_message(
            "Gia",
            f"Sorry sir, something went wrong: {error}"
        )

    def on_worker_finished(self):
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
