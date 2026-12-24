"""Offline inference and speech services for Gia.

The first-run model download is the only network-dependent setup step.
After the model and speech assets are cached, inference and transcription run
on the local Windows machine.
"""
import os
import tempfile
from pathlib import Path

DATA_ROOT = Path(os.getenv("LOCALAPPDATA") or (Path.home() / ".local" / "share")) / "Gia"
MODEL_ROOT = DATA_ROOT / "models"
CHAT_MODEL_REPO = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
CHAT_MODEL_FILE = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
WHISPER_MODEL_SIZE = "base"

_llm = None
_whisper = None


def ensure_chat_model():
    """Download the quantized chat model once, then reuse its local file."""
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    model_path = MODEL_ROOT / CHAT_MODEL_FILE
    if model_path.exists() and model_path.stat().st_size > 100_000_000:
        return model_path

    try:
        from huggingface_hub import hf_hub_download
    except ImportError as error:
        raise RuntimeError(
            "Gia's local model downloader is missing. Install the project "
            "requirements, then restart Gia."
        ) from error

    try:
        downloaded = hf_hub_download(
            repo_id=CHAT_MODEL_REPO,
            filename=CHAT_MODEL_FILE,
            local_dir=str(MODEL_ROOT),
        )
        return Path(downloaded)
    except Exception as error:
        raise RuntimeError(
            "Gia couldn't download her local AI model. Connect to the internet "
            "for this one-time setup, then try again. "
            f"Details: {error}"
        ) from error


def get_chat_model():
    """Load Qwen GGUF through llama.cpp using CPU inference."""
    global _llm
    if _llm is not None:
        return _llm

    model_path = ensure_chat_model()
    try:
        from llama_cpp import Llama
    except ImportError as error:
        raise RuntimeError(
            "The local inference engine (llama-cpp-python) is not installed. "
            "Install the Gia requirements before chatting."
        ) from error

    cpu_count = os.cpu_count() or 4
    _llm = Llama(
        model_path=str(model_path),
        n_ctx=4096,
        n_threads=max(2, min(8, cpu_count - 1)),
        n_batch=256,
        n_gpu_layers=0,
        verbose=False,
    )
    return _llm


def stream_chat(messages, on_text, max_tokens=512):
    """Generate a local response and stream text chunks to the UI."""
    model = get_chat_model()
    try:
        stream = model.create_chat_completion(
            messages=messages,
            temperature=0.72,
            top_p=0.85,
            repeat_penalty=1.08,
            max_tokens=max_tokens,
            stream=True,
        )
        parts = []
        for event in stream:
            choices = event.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            chunk = delta.get("content")
            if isinstance(chunk, str) and chunk:
                parts.append(chunk)
                on_text(chunk)
        return "".join(parts).strip()
    except Exception as error:
        raise RuntimeError(f"Gia's local AI engine encountered an error: {error}") from error


def _get_whisper_model():
    """Load the multilingual Whisper base model for offline transcription."""
    global _whisper
    if _whisper is not None:
        return _whisper

    try:
        from faster_whisper import WhisperModel
    except ImportError as error:
        raise RuntimeError(
            "Gia's offline speech-recognition engine is missing. "
            "Install the project requirements, then restart Gia."
        ) from error

    whisper_root = MODEL_ROOT / "faster-whisper"
    whisper_root.mkdir(parents=True, exist_ok=True)
    try:
        _whisper = WhisperModel(
            WHISPER_MODEL_SIZE,
            device="cpu",
            compute_type="int8",
            download_root=str(whisper_root),
        )
    except Exception as error:
        raise RuntimeError(
            "Gia couldn't prepare the local speech-recognition model. "
            "Connect once to download it, then try again. "
            f"Details: {error}"
        ) from error
    return _whisper


def transcribe_audio_bytes(audio_bytes):
    """Transcribe WAV bytes locally; audio is never uploaded."""
    if not audio_bytes:
        raise ValueError("The recording is empty.")

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as audio_file:
            audio_file.write(audio_bytes)
            temporary_path = audio_file.name

        model = _get_whisper_model()
        segments, _info = model.transcribe(
            temporary_path,
            beam_size=3,
            vad_filter=True,
        )
        transcript = " ".join(segment.text.strip() for segment in segments)
        return transcript.strip()
    except RuntimeError:
        raise
    except Exception as error:
        raise RuntimeError(f"Local speech recognition failed: {error}") from error
    finally:
        if temporary_path:
            try:
                os.unlink(temporary_path)
            except OSError:
                pass


def speak_locally(text, audio_level_callback=None):
    """Use the installed Windows SAPI voice; no cloud TTS or network request."""
    if not text or not text.strip():
        return
    try:
        import pyttsx3

        engine = pyttsx3.init(driverName="sapi5")
        engine.setProperty("rate", 178)
        engine.setProperty("volume", 1.0)
        if audio_level_callback is not None:
            engine.connect(
                "started-utterance",
                lambda _name: audio_level_callback(0.22),
            )
            engine.connect(
                "finished-utterance",
                lambda _name, _completed: audio_level_callback(0.0),
            )
        engine.say(text.strip())
        engine.runAndWait()
        engine.stop()
    except Exception as error:
        if audio_level_callback is not None:
            try:
                audio_level_callback(0.0)
            except Exception:
                pass
        raise RuntimeError(
            "Gia couldn't access the local Windows speech voice. "
            "Check that a Windows SAPI voice is installed. "
            f"Details: {error}"
        ) from error


def reset_models_for_tests():
    """Clear cached model objects; intended for isolated unit tests."""
    global _llm, _whisper
    _llm = None
    _whisper = None
