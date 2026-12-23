# Gia AI

**Gia** is a personal desktop and voice assistant built with Python, PySide6 and Google's Gemini API. Gia supports streamed text and speech, image understanding, and local persistent conversation memory.

## Current features

- **Voice input:** Records audio from the default microphone using `sounddevice`.
- **Speech transcription:** Sends recorded WAV audio to the Gemini transcription model.
- **AI responses:** Uses Gemini to generate streamed replies, with interaction continuity during a running session.
- **Image understanding:** Attach an image and ask Gia to analyse it.
- **Local memory:** Saves conversation text in a SQLite database on the device and restores recent conversation history when Gia is reopened. No separate database server is required.
- **Text-to-speech:** Generates spoken responses with Gemini TTS and plays them through the default audio output.
- **Assistant persona:** Configured with a calm, warm, gentle Indian style and concise replies.

## Technology

- Python
- Google GenAI Python SDK (`google-genai`)
- Gemini Interactions API
- `sounddevice` for audio recording and playback
- `soundfile` for WAV audio handling
- `python-dotenv` for loading the API key from an environment file

The desktop interface is built with PySide6. Local memory uses Python's built-in SQLite support.

## Requirements

- Python installed on your computer
- A working microphone and audio output device
- An internet connection
- A Gemini API key with access to the models used by this project

The model identifiers currently configured in `Gia.py` are:

- `gemini-3.5-transcribe` — speech transcription
- `gemini-3.5-flash-lite` — response generation
- `gemini-3.8-flash-tts` — speech generation

Model availability and API access depend on your Google AI account and may change over time.

## Installation

Clone the repository:

```bash
git clone https://github.com/ager-soil/GiaAI.git
cd GiaAI
```

Create and activate a virtual environment (Windows PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the dependencies:

```powershell
python -m pip install -r requirements.txt
```

If PowerShell blocks virtual-environment activation, you can run the project using the environment's Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configure your Gemini API key

Create a file named `.env` in the project root, alongside `Gia.py`, and add:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Replace the placeholder with your own API key. Keep this file private: **never commit or publish your `.env` file or API key.**

## Run Gia

From the project directory, with your virtual environment activated, run:

```powershell
python Gia.py
```

Gia will prompt you to press Enter before each recording. Speak into your microphone; Gia will transcribe your speech, generate a reply, display it in the terminal, and play the spoken response.

To stop the running assistant, press **Ctrl+C** in the terminal.

## Project structure

```text
GiaAI/
├── Gia.py
├── requirements.txt
└── .env                 # Create this locally; do not commit it
```

## Security

- Store your Gemini API key in the local `.env` file.
- Do not upload API keys, credentials, or other secrets to GitHub.
- If a key is accidentally exposed, revoke or rotate it through the provider's console.

## Current scope and future development

Gia is an evolving desktop assistant. Conversation text is stored locally under `%LOCALAPPDATA%\\Gia\\gia_memory.sqlite3` on Windows (or `~/.local/share/Gia/gia_memory.sqlite3` on other platforms). The local database is excluded from Git by `.gitignore`. Gia still uses Gemini online to generate answers; local storage does not make the AI model itself offline. Attached image files are not copied into the memory database.

## License

No license is currently specified in this repository. Unless a license is added, standard copyright applies and reuse is not automatically granted.
