# Gia AI

**Gia** is a Windows desktop assistant designed to run locally on your computer. The desktop interface is built with Python and PySide6. Conversation memory is stored in a local SQLite database, and the AI and speech engines run on the device after their one-time model setup.

## Current architecture

- **Desktop interface:** Python, PySide6 and Qt WebEngine.
- **Local AI brain:** Qwen2.5-1.5B-Instruct in GGUF Q4_K_M format, executed with llama.cpp through `llama-cpp-python`.
- **Local speech recognition:** faster-whisper using the multilingual Whisper base model on CPU with INT8 compute.
- **Local voice output:** Windows SAPI through `pyttsx3`; it uses an installed Windows voice.
- **Local memory:** SQLite under `%LOCALAPPDATA%\\Gia\\gia_memory.sqlite3`.
- **Personality settings:** Local JSON file under `%LOCALAPPDATA%\\Gia\\personality.json`.
- **Music awareness:** Windows WASAPI loopback through SoundCard. It analyses system playback locally and does not capture the physical microphone.
- **Startup greeting:** Gia greets once each time the desktop app launches, using the computer's local clock. The packaged Windows build registers itself in the user's Startup folder so Gia launches at sign-in; source checkouts remain manual.
- **3D assets:** Three.js is bundled locally in `vendor/`; no CDN is needed for the bundled renderer.

## First-run model setup

Gia does not require an AI API key. The first time you send a text message, she downloads the quantized Qwen model from the official Hugging Face repository into the local Gia model directory. The first time you use voice chat, she downloads the Whisper base speech-recognition model. These are one-time setup downloads; subsequent inference and transcription run locally.

The Qwen GGUF file is approximately 1.12 GB. Allow additional disk space for the Whisper model and runtime libraries. The model is licensed under Apache 2.0; see the upstream [Qwen model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF).

## Voice chat

The microphone control is a voice-chat control, not dictation:

1. Click the voice button and speak.
2. Click it again to finish the recording.
3. Gia transcribes the audio locally, processes it with the local Qwen model, and speaks her response using the local Windows voice.

The transcript is sent directly into the conversation and is not inserted into the message composer. Gia's response is spoken aloud. The current interaction is push-to-talk by turn; continuous hands-free wake-word listening is not enabled.

## Run from source

On Windows PowerShell:

```powershell
git clone https://github.com/ager-soil/GiaAI.git
cd GiaAI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python interface.py
```

On Windows, `llama-cpp-python` may need a compatible prebuilt wheel for your Python version and CPU. If pip attempts a native build and fails, install a matching CPU wheel before launching Gia. The project will show a clear error if the local inference dependency is unavailable.

## Data and privacy

- Conversation messages and personality settings are stored locally.
- Audio recordings are processed by the local Whisper model; Gia does not upload them.
- Text prompts and responses are processed by the local Qwen model; they are not sent to Gemini or another hosted inference API.
- Music awareness uses local system-audio loopback analysis.
- Model files are downloaded during first-time setup and then loaded from local storage.
- The current local-only build does not yet include a local vision model. Image analysis is therefore unavailable rather than silently uploading images to a cloud service.

## Project structure

```text
GiaAI/
├── tests/
├── avatar/
├── vendor/
├── Gia.py
├── interface.py
├── local_ai.py
├── startup.py
├── reminders.py
├── gia_reminder_runner.py
├── requirements.txt
└── README.md
```

## Reminders

Gia's reminder records remain local. On Windows, reminders use Task Scheduler and Windows toast notifications. The computer must be powered on and the user's interactive session available for a toast to appear.

## License

No license is currently specified for this repository. Unless a license is added, standard copyright applies and reuse is not automatically granted.
