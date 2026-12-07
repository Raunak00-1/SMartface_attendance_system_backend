import io
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import StreamingResponse
from gtts import gTTS

router = APIRouter(prefix="/api/tts", tags=["TTS"])


@router.get("")
def text_to_speech(text: str = Query(..., min_length=1, max_length=250)):
    try:
        buf = io.BytesIO()
        tts = gTTS(text=text, lang="en", tld="co.in")
        tts.write_to_fp(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="audio/mpeg",
            headers={"Cache-Control": "public, max-age=3600"},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS generation failed: {e}")
