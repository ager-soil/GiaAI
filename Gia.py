import base64
import io
import os
import re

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

TEXT_MODEL = "gemini-3.5-flash-lite"
TRANSCRIPTION_MODEL = "gemini-3.5-transcribe"
TTS_MODEL = "gemini-3.8-flash-tts"
IMAGE_MODEL = "gemini-nano-banana-3"
VOICE_NAME = "Sulafat"
VOICE_STYLE = "calm, warm, and gentle Indian"

last_id = None



def is_image_generation_request(text):
    """Recognize clear image-creation requests from typed or transcribed speech."""
    if not text:
        return False

    value = text.strip().lower()
    image_words = (
        r"(?:image|picture|photo|illustration|artwork|wallpaper|logo|"
        r"poster|portrait|landscape|thumbnail|icon|drawing|painting|"
        r"cartoon|scene|character|mascot|sticker|avatar|banner|cover|"
        r"background|sketch|visual)"
    )

    creation_intent = (
        r"\b(?:create|generate|make|draw|design|paint|illustrate|render)\b"
        r".{0,100}\b" + image_words + r"\b"
    )
    request_intent = (
        r"\b(?:i want|i need|can you make|could you create|please make|"
        r"please create|show me)\b.{0,100}\b" + image_words + r"\b"
    )
    image_of = r"\b" + image_words + r"\s+of\b"

    # Avoid treating questions about image creation as requests to generate one.
    if re.match(
        r"^(?:how|what|why|when|where|explain|teach me|tell me about)\b",
        value
    ):
        return False

    direct_drawing = (
        r"\b(?:(?:can|could) you |please )?"
        r"(?:draw|paint|sketch|illustrate)\s+(?:me\s+)?"
        r"(?:a|an|the)\s+\w+"
    )

    return bool(
        re.search(creation_intent, value)
        or re.search(request_intent, value)
        or re.search(image_of, value)
        or re.search(direct_drawing, value)
    )


def generate_image(prompt, image_path=None):
    """
    Generate an image with Gemini and return its raw image bytes.

    An optional attached image is included as a visual reference for edits.
    This uses the existing Gemini API-key client and does not alter Gia's
    normal text-conversation history.
    """
    prompt = (prompt or "").strip()
    if not prompt:
        prompt = "Create an image based on the attached visual reference."

    contents = [{"type": "text", "text": prompt}]

    if image_path:
        import mimetypes

        mime_type, _ = mimetypes.guess_type(image_path)
        if mime_type not in {
            "image/jpeg", "image/png", "image/webp", "image/gif",
            "image/bmp", "image/heic", "image/heif"
        }:
            raise ValueError(
                "Please choose a supported image (JPG, PNG, WEBP, GIF, BMP or HEIC)."
            )

        with open(image_path, "rb") as image_file:
            image_bytes = image_file.read()

        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError(
                "That image is larger than 20 MB. Please choose a smaller image."
            )

        contents.append({
            "type": "image",
            "data": base64.b64encode(image_bytes).decode("utf-8"),
            "mime_type": mime_type
        })

    interaction = client.interactions.create(
        model=IMAGE_MODEL,
        input=contents if len(contents) > 1 else prompt,
        store=False
    )

    generated_image = getattr(interaction, "output_image", None)
    if generated_image and getattr(generated_image, "data", None):
        return base64.b64decode(generated_image.data)

    raise RuntimeError(
        "Gemini did not return an image. Please try a clearer prompt."
    )



def listen():
    """Record a four-second voice clip and transcribe it."""
    audio = sd.rec(64000, samplerate=16000, channels=1)
    sd.wait()

    wav = io.BytesIO()
    sf.write(wav, audio, 16000, format="WAV")
    data = base64.b64encode(wav.getvalue()).decode()

    response = client.interactions.create(
        model=TRANSCRIPTION_MODEL,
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
        model=TEXT_MODEL,
        input=text,
        system_instruction=GIA,
        previous_interaction_id=last_id
    )

    last_id = response.id
    return response.output_text


def think_stream(text, on_text, image_path=None):
    """
    Stream Gemini's response, optionally including a local image.

    Images are sent inline as base64 multimodal input. The final interaction
    ID is saved for the next conversational turn.
    """
    global last_id

    if image_path:
        import mimetypes

        mime_type, _ = mimetypes.guess_type(image_path)
        if mime_type not in {
            "image/jpeg", "image/png", "image/webp",
            "image/gif", "image/bmp", "image/heic", "image/heif"
        }:
            raise ValueError("Please choose a supported image (JPG, PNG, WEBP, GIF, BMP or HEIC).")

        with open(image_path, "rb") as image_file:
            image_bytes = image_file.read()

        if len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("That image is larger than 20 MB. Please choose a smaller image.")

        image_data = base64.b64encode(image_bytes).decode("utf-8")
        interaction_input = [
            {"type": "image", "data": image_data, "mime_type": mime_type},
            {"type": "text", "text": text or "Please describe this image."}
        ]
    else:
        interaction_input = text

    stream = client.interactions.create(
        model=TEXT_MODEL,
        input=interaction_input,
        system_instruction=GIA,
        previous_interaction_id=last_id,
        stream=True
    )

    response_parts = []

    for event in stream:
        if event.event_type == "interaction.created":
            interaction = getattr(event, "interaction", None)
            if interaction and getattr(interaction, "id", None):
                last_id = interaction.id

        elif event.event_type == "step.delta":
            delta = getattr(event, "delta", None)
            if (
                delta
                and getattr(delta, "type", None) == "text"
                and getattr(delta, "text", None)
            ):
                text_chunk = delta.text
                response_parts.append(text_chunk)
                on_text(text_chunk)

        elif event.event_type == "interaction.completed":
            interaction = getattr(event, "interaction", None)
            if interaction:
                interaction_status = getattr(interaction, "status", None)
                interaction_id = getattr(interaction, "id", None)

                if interaction_id and interaction_status != "requires_continuation":
                    last_id = interaction_id

    return "".join(response_parts)


def stream_speak(text):
    """
    Stream speech audio for one sentence and play PCM chunks as they arrive.

    Gemini 3.8 TTS streaming returns raw 24 kHz, mono, 16-bit PCM audio.
    """
    if not text or not text.strip():
        return

    response_stream = client.models.generate_content_stream(
        model=TTS_MODEL,
        contents=[{
            "role": "user",
            "parts": [{
                "text": text.strip(),
                "speech_metadata": {"style": VOICE_STYLE}
            }]
        }],
        config={
            "response_modalities": ["AUDIO"],
            "speech_config": {
                "voice_config": {"voice": VOICE_NAME}
            }
        }
    )

    # Keep one output stream open while this sentence's PCM chunks arrive.
    with sd.RawOutputStream(
        samplerate=24000,
        channels=1,
        dtype="int16"
    ) as audio_output:
        for chunk in response_stream:
            if not chunk.candidates or not chunk.candidates[0].content:
                continue

            for part in chunk.candidates[0].content.parts or []:
                if part.inline_data and part.inline_data.data:
                    audio_output.write(part.inline_data.data)


def speak(text):
    """Compatibility helper for terminal mode; plays streamed speech."""
    stream_speak(text)


if __name__ == "__main__":
    while True:
        input("Press Enter and talk ")
        user_text = listen()
        print("You:", user_text)

        answer = think(user_text)
        print("Gia:", answer)

        speak(answer)
