# GiaAI - Gemini Integrated Assistant

**Gia** is a personal desktop and voice assistant built with Python, PySide6 and Google's Gemini API. Gia supports streamed text and speech, image understanding, and local persistent conversation memory.

## Current features

- **Voice chat:** A dedicated native-audio Gemini Live session. Start the microphone once, speak naturally, and hear Gia answer across multiple turns in the same session. The receive loop re-enters after each completed model turn, so the microphone does not need to be toggled between replies. Audio streams directly to the Live API; the app does not run a separate speech-to-text step or display a transcript. Click the microphone again to end the session.
- **Dictation:** The separate **Aa** control records speech and inserts the transcript into the message composer for review and editing before the user sends it. This remains a distinct text-entry feature.
- **Speech transcription:** Sends completed WAV recordings to the configured Gemini transcription model; temporary uploaded audio is deleted after transcription where possible.
- **Screen and app snapshots:** The **View** control lets the user select the entire screen or a visible app window and explicitly confirm a one-time screenshot before it is sent to Gemini. Gia does not continuously capture or watch the screen.
- **AI responses:** Uses Gemini to generate streamed replies, with interaction continuity during a running session. English is Gia's default language for text, greetings, and speech; she can switch naturally to Bengali or Hindi on request and handle mixed-language conversation.
- **Image understanding:** Attach an image and ask Gia to analyse it.
- **Local memory:** Saves text-chat messages in a SQLite database on the device and restores recent text conversation history when Gia is reopened. Live voice-chat audio is not transcribed or saved as text; its context lasts for the active Live session. No separate database server is required.
- **Character controls:** Character Profile, Memory, Personality, and an AI-managed Feelings section. Gia determines her conversational mood from context; users cannot manually set her mood or its intensity.
- **Webcam vision:** Open Webcam from Settings to start a local camera preview. Gia receives a single still image only after the user presses Capture for Gia. Closing the preview stops the camera; there is no background webcam capture or continuous video upload.
- **Character voice:** Uses Sulafat for native Gemini Live voice chat and Gemini TTS speech, with a soft, distinctly feminine, gentle and warm delivery that blends affectionate sweetness with elegant maturity. The Microsoft Heera OneCore and female SAPI fallbacks apply to ordinary TTS playback when Gemini TTS is unavailable; Live voice chat requires the Gemini Live connection and does not silently switch into a transcription-based pipeline. Male fallback voices are never selected.
- **3D character architecture:** The procedural Three.js renderer and avatar assets remain in the repository, but the hologram is temporarily hidden while the character composition is redesigned. The renderer can be reconnected later without rebuilding its underlying 3D architecture.
- **Speech-aware animation:** Gia's TTS PCM amplitude drives subtle mouth movement while her voice is playing.
- **Music Vibe Mode:** Detects Windows system playback through WASAPI loopback (not the microphone). When music is active, Gia captures a short audio sample and sends it to Gemini for a cautious description of audible mood, rhythm, instruments, or broad style. Her resulting observation is both spoken and displayed in chat. The uploaded sample is deleted after analysis where possible.
- **Autonomous conversation:** During quiet idle periods, Gia can occasionally initiate a short conversation herself: follow up on unfinished work, suggest a concrete task she could help with, offer research or planning ideas, ask a thoughtful question, or introduce an interesting subject. Her startup greeting is generated from local conversation context, defaults to Bengali, and includes a practical invitation for something to work on together. She offers assistance rather than claiming permission to make changes, varies her openers, and does not interrupt active conversations, voice chat, or music commentary. Autonomous prompts do not activate the microphone; microphone audio is captured only while the user explicitly starts Live voice chat.
- **Companion persona:** A capable, practical Indian AI assistant with a gentle, feminine, mature identity. When welcomed by the user, Gia can also be an affectionate romantic companion, support mature consensual adult conversations, and take part in tasteful, non-graphic romantic roleplay. She respects boundaries and autonomy, avoids possessive or manipulative behaviour, and remains focused and useful during work.

## Technology

- Python
- Google GenAI Python SDK (`google-genai`)
- Gemini Interactions API
- `sounddevice` for microphone recording and audio playback; `soundcard` for Windows system-audio loopback capture; PySide6 Qt Multimedia for opt-in webcam preview and still capture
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

- `gemini-live-1` — native real-time audio voice chat
- `gemini-3.5-transcribe` — ordinary dictation transcription
- `gemini-3.5-flash-lite` — text response generation
- `gemini-3.8-flash-tts` — spoken text responses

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

### Gia's voice

Gia uses Gemini TTS with **Sulafat** as her primary voice. Her voice direction
blends affectionate gentleness with elegant maturity: soft, distinctly feminine,
warm, graceful, naturally expressive, and composed. Bengali is her default
spoken language; she can switch to Hindi and English naturally when requested. Delivery should use a
slightly unhurried pace, clear Indian-English articulation, comfortable pauses,
and subtle intonation that responds to the emotional context without changing
Sulafat's underlying voice identity.

When Gemini TTS is unavailable, Gia first tries **Microsoft Heera** through
Windows OneCore/WinRT, which can access installed natural Windows voices that
the older SAPI interface does not expose. If OneCore is unavailable, Gia tries
an installed female SAPI voice such as Zira. Gia never silently substitutes a
male fallback voice. The OneCore fallback uses the Windows speech engine
locally and does not consume Gemini API quota.

The standard GEMINI_API_KEY remains the only credential required for Gemini
features. Developers do not need a Google Cloud project, Vertex AI setup,
Application Default Credentials, or a custom voice ID.

Gia is a capable AI assistant with an optional affectionate companion
dynamic. When the user welcomes it, she can engage in mature adult conversation
and tasteful, non-graphic romantic roleplay. She does not generate explicit
sexual content and always respects consent, boundaries, and user autonomy.

## Run Gia

### Desktop interface (recommended)

From the project directory, with your virtual environment activated, run:

```powershell
python interface.py
```

The desktop app includes the animated Gia panel, conversation history, streamed Gemini replies, image attachments, separate **Aa** dictation and native-audio Gemini Live voice-chat controls, four character controls (Profile, Memory, Personality, Feelings), webcam access inside **Settings**, one-time screen/app snapshot sharing, spoken responses, a local-time startup greeting, autonomous idle remarks, and automatic Music Vibe Mode. Music detection requires a Windows WASAPI loopback input device; if the device is unavailable, the rest of Gia continues to work normally.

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
- The **Aa** dictation recording is temporarily uploaded to the Gemini Files API for transcription; Gia attempts to delete the uploaded audio file after transcription. Live voice chat streams microphone audio directly to Gemini Live for real-time processing. It does not request or store input/output transcripts.
- Short Windows system-audio samples used by Music Vibe Mode are also uploaded to Gemini for analysis and deleted after analysis where possible. Music Vibe Mode captures system playback through WASAPI loopback, not microphone input.
- Attached images and user-confirmed screen/app snapshots are sent to Gemini for analysis and are not copied into Gia's local memory database. Screen/app sharing captures one image only after explicit selection and confirmation; it is not continuous recording.
- If a key is accidentally exposed, revoke or rotate it through the provider's console.

## Current scope and future development

Gia is an evolving desktop assistant. Conversation text is stored locally under `%LOCALAPPDATA%\\Gia\\gia_memory.sqlite3` on Windows (or `~/.local/share/Gia/gia_memory.sqlite3` on other platforms). The local database is excluded from Git by `.gitignore`. Gia still uses Gemini online to generate answers; local storage does not make the AI model itself offline. Attached image files are not copied into the memory database.

If you understand this code, please upload a detailed summary file of the project here so that I can understand it too.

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

The desktop microphone button opens a native-audio Gemini Live session. Once connected, microphone audio is streamed continuously while the session is active; Gemini handles speech understanding and generates audio replies directly. The receive loop is restarted for each completed Live response while keeping the same session and audio streams open, allowing a continuous multi-turn conversation. The application does not run a separate transcription or TTS pipeline for this mode and does not display or save voice transcripts. The same button ends the session. The separate **Aa** control remains ordinary dictation and inserts recognized text into the composer for review. Neither mode uses a wake word or listens while inactive. The **View** control captures a single user-selected screen or visible app window after confirmation; the **Webcam** control opens a local camera preview and sends only a still image after the user explicitly chooses Capture for Gia. Neither feature continuously streams visual data.

Gia gives one spoken greeting each time the desktop application launches, selected from the computer's local time. When the app is idle, she may occasionally initiate a brief, context-aware conversation using saved text-chat history; she does not listen through the microphone while idle. In a packaged Windows build, Gia registers a Startup-folder launcher so the app starts at Windows sign-in. Running from a source checkout does not register an automatic startup entry.
