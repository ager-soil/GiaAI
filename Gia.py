import base64
import io
import sounddevice as sd
import soundfile as sf
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("Gemini API key not found!")

client = genai.Client(
    api_key=API_KEY,http_options={"api_version": "v1beta"})
GIA = ("You are Gia, a calm,warm, and gentle Indian AI."
    "Call me sir. Answer in two short sentences.")
last_id = None

def listen():
    audio = sd.rec(64000, samplerate=16000, channels=1)
    sd.wait()
    wav = io.BytesIO()
    sf.write(wav, audio, 16000, format="WAV")
    data = base64.b64encode(wav.getvalue()).decode()
    r = client.interactions.create(
    model="gemini-3.5-transcribe",
    input=[{"type": "audio", "data": data,
    "mime_type":"audio/wav"}])
    return r.output_text

def think(text):
    global last_id
    r = client.interactions.create(
    model="gemini-3.5-flash-lite", input=text,
    system_instruction=GIA,
    previous_interaction_id=last_id)
    last_id = r.id
    return r.output_text

def speak(text):
    style = {"type": "speech_metadata",
    "style": "calm,warm, and gentle Indian"}
    r = client.interactions.create(
    model="gemini-3.8-flash-tts",
    input=[{"type":"text", "text": text,
    "annotations": [style]}],
    response_format={"type": "audio"},
    generation_config={"speech_config":
    [{"voice": "Sulafat"}]})
    wav = base64.b64decode(r.output_audio.data)
    sound, rate = sf.read(io.BytesIO(wav))
    sd.play(sound, rate)
    sd.wait()

if __name__ == "__main__":
    while True:
        input("Press Enter and talk ")
        text = listen()
        print("You:", text)
        answer = think(text)
        print("Gia:", answer)
        speak(answer)

if not r.output_audio or not r.output_audio.data:
    raise RuntimeError("Gia did not receive audio output!")

wav = base64.b64decode(r.output_audio.data)