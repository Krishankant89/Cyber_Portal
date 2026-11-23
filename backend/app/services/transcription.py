import io
from openai import AsyncOpenAI
from app.core.config import settings
from app.core.logging import logger

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "audio.ogg",
) -> dict:
    """Transcribe audio bytes using OpenAI Whisper."""
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename

    response = await client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_file,
        response_format="verbose_json",
        language=None,
    )

    logger.info(
        "transcription_complete",
        language=response.language,
        duration=getattr(response, "duration", None),
    )
    return {
        "text": response.text,
        "language": response.language or "en",
    }