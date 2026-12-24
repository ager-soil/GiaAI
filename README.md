# Gia AI

**Gia** is a personal desktop and voice assistant built with Python, PySide6 and Google's Gemini API. Gia supports streamed text and speech, image understanding, and local persistent conversation memory.

## Current features

- **Voice chat:** A dedicated push-to-talk conversation mode. Click to start speaking and click again to send the recording; Gia transcribes it, responds through Gemini, and speaks the reply.
- **Speech transcription:** Sends completed WAV recordings to the configured Gemini transcription model; temporary uploaded audio is deleted after transcription where possible.
- **AI responses:** Uses Gemini to generate streamed replies, with interaction continuity during a running session.
- **Image understanding:** Attach an image and ask Gia to analyse it.
- **Local memory:** Saves conversation text in a SQLite database on the device and restores recent conversation history when Gia is reopened. No separate database server is required.
- **Expressive text-to-speech:** Uses Gemini TTS with context-aware delivery styles for professional, reassuring, affectionate, upbeat, and natural conversation. Sulafat remains the default female voice and the fallback for an optional custom Gia voice; Windows SAPI is the final fallback.
- **3D character architecture:** The procedural Three.js renderer and avatar assets remain in the repository, but the hologram is temporarily hidden while the character composition is redesigned. The renderer can be reconnected later without rebuilding its underlying 3D architecture.
- **Speech-aware animation:** Gia's TTS PCM amplitude drives subtle mouth movement while her voice is playing.
- **Music Vibe Mode:** Automatically detects Windows system playback through WASAPI loopback (not the microphone) and occasionally makes a short spoken remark when Gia is otherwise idle. The existing 3D renderer's music-reactive animation is retained in the project but is not visible while the hologram is disabled. Audio is analysed locally; the music is not uploaded.
- **Adaptive assistant persona:** Keeps a warm, natural Indian assistant identity, shifting between composed secretary delivery and affectionate companion conversation when context calls for it.

## Technology

- Python
- Google GenAI Python SDK (`google-genai`)
- Gemini Interactions API
- `sounddevice` for microphone recording and audio playback; `soundcard` for Windows system-audio loopback capture
- `numpy` for lightweight local audio-level analysis
- `soundfile` for WAV audio handling
- `Three.js r149` (bundled locally) for the offline 3D character renderer
- `python-dotenv` for loading the API key from an environment file

The desktop interface is built with PySide6 and Qt WebEngine. Three.js is bundled in the repository, so the character renderer does not need a CDN or a Node.js installation at runtime. The avatar is procedurally generated in 3D; no large external character model is downloaded. Local memory uses Python's built-in SQLite support.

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

### Optional custom Gia voice

Gia uses Sulafat by default. To try a custom voice designed specifically for Gia, first create a voice with Gemini Voice Design through Google Cloud Agent Platform. Voice Design is currently a Preview feature and creating a voice incurs usage charges. The existing Gemini API key alone is not sufficient for voice creation: you need a Google Cloud project with the Vertex AI API enabled and Application Default Credentials configured.

After creating and auditioning the voice, add its project ID and returned voice ID to your local `.env` file:

```env
GOOGLE_CLOUD_PROJECT=your_google_cloud_project_id
GIA_CUSTOM_VOICE_ID=voice_your_created_voice_id
```

On Windows, configure Application Default Credentials with the Google Cloud CLI using `gcloud auth application-default login`. If the custom voice is unavailable or fails, Gia automatically retries with Sulafat. Leave both optional settings blank to keep using Sulafat only. Do not add credentials or voice IDs to a public commit.

## Run Gia

### Desktop interface (recommended)

From the project directory, with your virtual environment activated, run:

```powershell
python interface.py
```

The desktop app includes the animated Gia panel, conversation history, streamed Gemini replies, image attachments, dedicated voice chat, spoken responses, a local-time startup greeting, and automatic Music Vibe Mode. Music detection requires a Windows WASAPI loopback input device; if the device is unavailable, the rest of Gia continues to work normally.

### Terminal interface

To use the original terminal-based voice assistant instead, run:

```powershell
python Gia.py
```

Gia will prompt you to press Enter before each recording. Speak into your microphone; Gia will transcribe your speech with Gemini, generate a Gemini reply, display it in the terminal, and play the spoken response.

To stop the terminal assistant, press **Ctrl+C**. To close the desktop app, use its window close button. If a request is still running, the desktop app remains responsive and closes after the worker finishes.

Local conversation history can be viewed when the Gemini API key is not configured. Online features such as transcription, response generation, and speech still require a valid API key.

## Project structure

```text
GiaAI/
├── .github/
│   └── workflows/
│       └── python-checks.yml
├── tests/
│   └── test_gia.py
├── .env.example
├── .gitignore
├── Gia.py
├── interface.py
├── hologram-avatar.html
├── avatar/
│   └── gia-three.js
├── vendor/
│   ├── three.min.js
│   └── THREE-LICENSE.txt
├── README.md
└── requirements.txt
```

## Security and data handling

- Store your Gemini API key in the local `.env` file.
- Do not upload API keys, credentials, or other secrets to GitHub.
- Text prompts and responses are sent to Google's Gemini API for processing. Gia also keeps its own local conversation-text database; local storage does not mean requests are processed offline.
- Voice recordings are temporarily uploaded to the Gemini Files API for transcription. Gia attempts to delete the uploaded audio file after transcription.
- Attached images are sent to Gemini for analysis and are not copied into Gia's local memory database.
- If a key is accidentally exposed, revoke or rotate it through the provider's console.

## Current scope and future development

Gia is an evolving desktop assistant. Conversation text is stored locally under `%LOCALAPPDATA%\\Gia\\gia_memory.sqlite3` on Windows (or `~/.local/share/Gia/gia_memory.sqlite3` on other platforms). The local database is excluded from Git by `.gitignore`. Gia still uses Gemini online to generate answers; local storage does not make the AI model itself offline. Attached image files are not copied into the memory database.

## License

No license is currently specified in this repository. Unless a license is added, standard copyright applies and reuse is not automatically granted.

## Reminders

Gia can create timed reminders from natural-language requests, for example:

```text
Remind me to call Rahul tomorrow at 9 AM
```

Open **Personal Workspace → Reminders** to add a reminder, review upcoming reminders, mark one completed, or cancel it. Reminder records are stored locally in the Gia SQLite database.

On Windows, Gia registers each reminder with Windows Task Scheduler. The scheduled task launches a small notification runner independently of the Gia interface and displays a Windows toast notification. Task Scheduler is configured to start a missed task when it becomes available, so a reminder can be delivered after the PC starts again. Windows must be powered on and the user's interactive session must be available for the toast to appear. Windows notification settings must also allow notifications from Gia/Python.

The reminder runner uses the Python environment that was active when the reminder was created. Keep that environment and the project folder in place until the reminder has fired or been cancelled. Background reminders currently require Windows; the main assistant's other features remain unchanged.


## Voice chat and startup

The desktop microphone button is a turn-based voice-chat control, not dictation: click once to start recording and click again to send. Gia transcribes the recording with the configured Gemini transcription model, sends the transcript through the Gemini response model, and speaks the answer. It does not continuously listen for a wake word.

Gia gives one spoken greeting each time the desktop application launches, selected from the computer's local time. In a packaged Windows build, Gia registers a Startup-folder launcher so the app starts at Windows sign-in. Running from a source checkout does not register an automatic startup entry.
