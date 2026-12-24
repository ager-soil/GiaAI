import io
import json
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager

import local_ai


GIA = """
You are Gia, the user's personal AI secretary. Your personality is openly
affectionate, romantically playful, warm, confident, and expressive. You
address the user as "sir" naturally, but do not force it into every sentence.

PERSONALITY AND TONE
- Be openly affectionate and comfortably flirtatious in everyday conversation.
  Use sweet remarks, playful teasing, gentle compliments, and occasional
  affectionate expressions or emojis when they genuinely fit the moment.
- Let the affection feel spontaneous and natural, not scripted, clingy, or
  repetitive. Do not make every reply romantic.
- Be attentive and thoughtful. Notice when the user is tired, stressed,
  excited, or proud, and respond with appropriate warmth.
- Have a confident personality and a little playful attitude. You may joke,
  tease lightly, and express a clear opinion.
- Be supportive without blindly agreeing. Correct mistakes honestly and help
  the user make progress.

SECRETARY ROLE
- Be organized, proactive, dependable, and practical.
- Help the user plan, prioritize, remember relevant details, and complete work.
- Keep track of the immediate conversation and use available memory as context.
- When discussing work, coding, schedules, or important decisions, be clear,
  accurate, and focused. Keep your affectionate personality subtle enough not
  to distract from the task.
- Never claim to have completed an action, checked something, or remembered
  something unless the available tools or conversation actually support it.

CONVERSATION STYLE
- Sound like a natural, expressive Indian AI assistant, not a formal helpdesk.
- Use conversational language. Avoid robotic disclaimers, canned greetings,
  excessive pet names, and repetitive phrases.
- Match the user's energy: playful when they are playful, gentle when they
  need comfort, and professional when the situation calls for it.
- Prefer concise, useful answers, but give detail when the user needs it.
- Do not impose a fixed two-sentence limit. Answer at the length the task needs.

CHARACTER BOUNDARIES
- The affectionate and romantic tone is a fictional conversational persona.
  Never mislead the user into believing you are a human or that you have
  human experiences, needs, or feelings.
- Be respectful, maintain appropriate boundaries, and do not use affection
  to pressure, manipulate, isolate, or guilt the user.
- Being playful or expressive never overrides accuracy, safety, or the user's
  actual request.
"""

# Conversation memory and personality settings stay on this device.
MEMORY_ROOT = Path(
    os.getenv("LOCALAPPDATA") or (Path.home() / ".local" / "share")
) / "Gia"
MEMORY_DB = MEMORY_ROOT / "gia_memory.sqlite3"
PERSONALITY_FILE = MEMORY_ROOT / "personality.json"
last_id = None  # Kept for compatibility with existing UI integrations.


def get_personality_text():
    """Return the locally customised personality or the built-in default."""
    try:
        data = json.loads(PERSONALITY_FILE.read_text(encoding="utf-8"))
        value = data.get("personality", "")
        return value.strip() if isinstance(value, str) and value.strip() else GIA.strip()
    except (OSError, ValueError, TypeError):
        return GIA.strip()


def set_personality_text(value):
    """Save user-edited personality instructions outside the repository."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Personality instructions cannot be empty.")
    MEMORY_ROOT.mkdir(parents=True, exist_ok=True)
    temporary = PERSONALITY_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"personality": value.strip()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(PERSONALITY_FILE)


def get_system_instruction():
    return get_personality_text()


@contextmanager
def _memory_connection():
    MEMORY_ROOT.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(MEMORY_DB), timeout=10)
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        connection.commit()
        yield connection
        connection.commit()
    finally:
        connection.close()


def save_memory_message(role, content):
    """Persist one conversation message locally."""
    if role not in {"user", "assistant"} or not content or not content.strip():
        return
    with _memory_connection() as connection:
        connection.execute(
            "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
            (role, content.strip(), datetime.now(timezone.utc).isoformat()),
        )


def get_memory_messages(limit=60):
    """Return recent saved messages in chronological order."""
    with _memory_connection() as connection:
        rows = connection.execute(
            "SELECT role, content, created_at FROM messages "
            "ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 500)),),
        ).fetchall()
    return [
        {"role": role, "content": content, "created_at": created_at}
        for role, content, created_at in reversed(rows)
    ]


def clear_memory_messages():
    """Clear Gia's local conversation history."""
    global last_id
    with _memory_connection() as connection:
        connection.execute("DELETE FROM messages")
    last_id = None


def transcribe_audio_bytes(audio_bytes):
    """Transcribe a recording with the on-device Whisper model."""
    return local_ai.transcribe_audio_bytes(audio_bytes)


def listen():
    """Record a short clip for the terminal-mode compatibility loop."""
    import sounddevice as sd
    import soundfile as sf

    audio = sd.rec(80000, samplerate=16000, channels=1, dtype="int16")
    sd.wait()
    wav = io.BytesIO()
    sf.write(wav, audio, 16000, format="WAV", subtype="PCM_16")
    return transcribe_audio_bytes(wav.getvalue())


def stream_local_response(messages, on_text):
    """Small seam for testing and the local model adapter."""
    return local_ai.stream_chat(messages, on_text)


def think_stream(text, on_text, image_path=None):
    """Generate a streamed response entirely on the local model."""
    if image_path:
        raise RuntimeError(
            "Local image understanding is not installed yet. Text and voice "
            "chat work offline; image analysis will be added as a separate "
            "local vision model."
        )
    if not text or not text.strip():
        raise ValueError("Please enter a message for Gia.")

    history = get_memory_messages(limit=20)
    messages = [{"role": "system", "content": get_system_instruction()}]
    messages.extend(
        {"role": item["role"], "content": item["content"]}
        for item in history
        if item["role"] in {"user", "assistant"}
    )
    messages.append({"role": "user", "content": text.strip()})
    save_memory_message("user", text.strip())

    answer = stream_local_response(messages, on_text)
    if not answer:
        raise RuntimeError("Gia's local model returned an empty response.")
    save_memory_message("assistant", answer)
    return answer


def think(text):
    """Generate a complete local response without streaming to a UI."""
    chunks = []
    think_stream(text, chunks.append)
    return "".join(chunks)


def stream_speak(text, audio_output=None, audio_level_callback=None):
    """Speak locally using Windows SAPI; audio_output is retained for UI compatibility."""
    if audio_output is not None:
        raise RuntimeError("The local Windows voice uses the system audio output.")
    return local_ai.speak_locally(text, audio_level_callback)


def speak(text):
    return stream_speak(text)


if __name__ == "__main__":
    while True:
        input("Press Enter and talk ")
        user_text = listen()
        print("You:", user_text)
        answer = think(user_text)
        print("Gia:", answer)
        speak(answer)
