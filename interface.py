import queue
import re
import sys
import threading
import os

from PySide6.QtCore import QByteArray, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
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
    QPushButton,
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
    "image": '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',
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
    image_generated = Signal(bytes)

    def __init__(self, mode, message="", image_path=None, image_mode=False):
        super().__init__()
        self.mode = mode
        self.message = message
        self.image_path = image_path
        self.image_mode = image_mode

    def run(self):
        audio_queue = queue.Queue()
        audio_errors = []

        try:
            # Import inside the worker so the GUI can initialize safely.
            from Gia import (
                listen, think_stream, stream_speak,
                is_image_generation_request, generate_image
            )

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

            if (
                self.mode == "image"
                or self.image_mode
                or is_image_generation_request(user_text)
            ):
                self.status_changed.emit("Creating image")
                image_data = generate_image(user_text, self.image_path)
                self.image_generated.emit(image_data)
                return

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
                think_stream(user_text, receive_text_chunk, self.image_path)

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
        self.selected_image_path = None
        self.image_mode = False
        self.last_generated_image = None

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

        # Restore the recent conversation from Gia's local SQLite memory.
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

        self.image_button = QToolButton()
        self.image_button.setIcon(material_icon("image", COLORS["forest"], 22))
        self.image_button.setToolTip("Image generation mode — click, then describe the image")
        self.image_button.setAccessibleName("Toggle image generation mode")
        self.image_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.image_button.setFixedSize(42, 42)
        self.image_button.setStyleSheet(
            f"""
            QToolButton {{
                background: transparent;
                border: none;
                border-radius: 12px;
            }}
            QToolButton:hover {{ background: {COLORS['surface_soft']}; }}
            """
        )
        self.image_button.clicked.connect(self.toggle_image_mode)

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
        self.mic_button.setToolTip("Speak to Gia")
        self.mic_button.setAccessibleName("Speak to Gia")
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
        self.mic_button.clicked.connect(self.start_voice)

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
        composer.addWidget(self.image_button)
        composer.addWidget(self.message_input, 1)
        composer.addWidget(self.mic_button)
        composer.addWidget(self.send_button)
        outer.addLayout(composer)
        return panel

    def toggle_image_mode(self):
        if self.is_worker_running():
            return
        self.image_mode = not self.image_mode
        self.update_image_mode_button()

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

        if os.path.getsize(path) > 20 * 1024 * 1024:
            self.add_message(
                "Gia",
                "That image is larger than 20 MB. Please choose a smaller image."
            )
            return

        self.selected_image_path = path
        pixmap = QPixmap(path)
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
        self.attachment_name.clear()

    # --------------------------------------------------
    # STATUS AND BUSY STATE
    # --------------------------------------------------

    def set_status(self, status):
        status_styles = {
            "Idle": (COLORS["forest"], "● IDLE"),
            "Listening": (COLORS["teal"], "● LISTENING"),
            "Thinking": (COLORS["thinking"], "● THINKING"),
            "Speaking": (COLORS["speaking"], "● SPEAKING"),
            "Creating image": (COLORS["teal"], "● CREATING IMAGE"),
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



    def set_busy(self, busy):
        self.message_input.setEnabled(not busy)
        self.send_button.setEnabled(not busy)
        self.mic_button.setEnabled(not busy)
        self.attach_button.setEnabled(not busy)
        self.image_button.setEnabled(not busy)



    # --------------------------------------------------
    # START TEXT OR VOICE CONVERSATION
    # --------------------------------------------------

    def send_message(self):
        message = self.message_input.text().strip()
        image_path = self.selected_image_path

        if (not message and not image_path) or self.is_worker_running():
            return

        image_mode = self.image_mode
        if image_path and not message:
            message = (
                "Create an image based on this attached picture."
                if image_mode else "Please describe this image."
            )

        self.add_message("You", message, image_path=image_path)
        self.message_input.clear()
        self.remove_image()
        self.image_mode = False
        self.update_image_mode_button()
        self.start_worker(
            "image" if image_mode else "text",
            message,
            image_path=image_path
        )

    def start_voice(self):
        if self.is_worker_running():
            return
        image_mode = self.image_mode
        image_path = self.selected_image_path
        self.image_mode = False
        self.update_image_mode_button()
        self.remove_image()
        self.start_worker(
            "voice",
            image_path=image_path,
            image_mode=image_mode
        )

    # --------------------------------------------------
    # WORKER MANAGEMENT
    # --------------------------------------------------

    def is_worker_running(self):
        return self.worker is not None and self.worker.isRunning()

    def start_worker(self, mode, message="", image_path=None, image_mode=False):
        self.set_busy(True)

        self.worker = GiaWorker(mode, message, image_path, image_mode)
        self.worker.status_changed.connect(self.set_status)
        self.worker.user_message_received.connect(
            lambda text: self.add_message("You", text, image_path=image_path)
        )
        self.worker.typing_started.connect(self.show_typing_indicator)
        self.worker.text_chunk_received.connect(self.append_response_chunk)
        self.worker.response_finished.connect(self.finish_streamed_text)
        self.worker.error_occurred.connect(self.on_ai_error)
        self.worker.image_generated.connect(self.add_generated_image)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.start()

    def update_image_mode_button(self):
        if self.image_mode:
            self.message_input.setPlaceholderText("Describe the image Gia should create...")
            self.image_button.setStyleSheet(
                f"""
                QToolButton {{
                    background: {COLORS['surface_soft']};
                    border: 1px solid {COLORS['teal']};
                    border-radius: 12px;
                }}
                QToolButton:hover {{ background: {COLORS['border']}; }}
                """
            )
            self.image_button.setToolTip("Image generation mode is on — click to turn it off")
        else:
            self.message_input.setPlaceholderText("Write a message to Gia...")
            self.image_button.setStyleSheet(
                f"""
                QToolButton {{
                    background: transparent;
                    border: none;
                    border-radius: 12px;
                }}
                QToolButton:hover {{ background: {COLORS['surface_soft']}; }}
                """
            )
            self.image_button.setToolTip("Image generation mode — click, then describe the image")

    def add_generated_image(self, image_data):
        self.last_generated_image = image_data
        row = QHBoxLayout()
        row.setSpacing(8)

        bubble = QFrame()
        bubble.setMaximumWidth(650)
        bubble.setStyleSheet(
            f"""
            QFrame {{
                background-color: {COLORS['surface_soft']};
                border: 1px solid {COLORS['border']};
                border-radius: 15px;
            }}
            """
        )
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(9)

        heading = QLabel("GIA · GENERATED IMAGE")
        heading.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        heading.setStyleSheet(f"color: {COLORS['forest']}; border: none;")

        preview = QLabel()
        pixmap = QPixmap()
        if not pixmap.loadFromData(image_data):
            self.add_message("Gia", "The image arrived, but I couldn't display it.")
            return
        preview.setPixmap(
            pixmap.scaled(
                560, 420,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
        )
        preview.setStyleSheet("background: transparent; border: none;")

        save_button = QPushButton("Save image")
        save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        save_button.setFixedWidth(120)
        save_button.setStyleSheet(
            f"""
            QPushButton {{
                background: {COLORS['teal']};
                color: white;
                border: none;
                border-radius: 9px;
                padding: 8px 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{ background: {COLORS['forest']}; }}
            """
        )
        save_button.clicked.connect(
            lambda checked=False, data=image_data: self.save_generated_image(data)
        )

        layout.addWidget(heading)
        layout.addWidget(preview)
        layout.addWidget(save_button, 0, Qt.AlignmentFlag.AlignLeft)
        row.addWidget(bubble)
        row.addStretch()
        self.chat_layout.addLayout(row)
        self.chat_scroll.verticalScrollBar().setValue(
            self.chat_scroll.verticalScrollBar().maximum()
        )

    def save_generated_image(self, image_data):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Gia's generated image",
            "gia_generated_image.png", "PNG image (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            with open(path, "wb") as image_file:
                image_file.write(image_data)
            self.add_message("Gia", f"Image saved successfully to {path}")
        except OSError as error:
            self.on_ai_error(f"Couldn't save the image: {error}")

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
