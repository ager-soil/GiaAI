import base64
import io
import os

import sounddevice as sd
import soundfile as sf
from dotenv import load_dotenv
from google import genai


load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("Gemini API key not found!")

client = genai.Client(
    api_key=API_KEY,
    http_options={"api_version": "v1beta"}
)

GIA = (
    "You are Gia, a calm, warm, and gentle Indian AI. "
    "Call me sir. Answer in two short sentences."
)

last_id = None


def listen():
    """Record a four-second voice clip and transcribe it."""
    audio = sd.rec(64000, samplerate=16000, channels=1)
    sd.wait()

    wav = io.BytesIO()
    sf.write(wav, audio, 16000, format="WAV")
    data = base64.b64encode(wav.getvalue()).decode()

    response = client.interactions.create(
        model="gemini-3.5-transcribe",
        input=[{
            "type": "audio",
            "data": data,
            "mime_type": "audio/wav"
        }]
    )

    return response.output_text


def think(text):
    """Send text to Gemini and continue the current conversation."""
    global last_id

    response = client.interactions.create(
        model="gemini-3.5-flash-lite",
        input=text,
        system_instruction=GIA,
        previous_interaction_id=last_id
    )

    last_id = response.id
    return response.output_text


def speak(text):
    """Generate Gia's spoken response and play it."""
    style = {
        "type": "speech_metadata",
        "style": "calm, warm, and gentle Indian"
    }

    response = client.interactions.create(
        model="gemini-3.8-flash-tts",
        input=[{
            "type": "text",
            "text": text,
            "annotations": [style]
        }],
        response_format={"type": "audio"},
        generation_config={
            "speech_config": [{"voice": "Sulafat"}]
        }
    )

    if not response.output_audio or not response.output_audio.data:
        raise RuntimeError("Gia did not receive audio output!")

    audio_bytes = base64.b64decode(response.output_audio.data)
    sound, rate = sf.read(io.BytesIO(audio_bytes))

    sd.play(sound, rate)
    sd.wait()


if __name__ == "__main__":
    while True:
        input("Press Enter and talk ")
        user_text = listen()
        print("You:", user_text)

        answer = think(user_text)
        print("Gia:", answer)

        speak(answer)
