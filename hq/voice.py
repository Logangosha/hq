"""Lewis reads aloud (12e-8c, owner 2026-11-22): the chat's speak button gets its audio from HQ, made here with
Kokoro's voice bm_lewis (British), on this computer, offline: nothing leaves it. The model lives in data/voice (not in
git: about 340 MB, downloaded on the owner's OK). The page asks for one sentence at a time, so Lewis starts in about a
second and the next sentence is made while this one plays. When Kokoro or its files aren't there, the page reads with
the browser's own voice (Microsoft David) instead."""
import io
import re
import threading
import wave
from pathlib import Path

from hq.domains import ROOT

VOICE = "bm_lewis"
LANG = "en-gb"
FOLDER = ROOT / "data" / "voice"
MODEL, VOICES = FOLDER / "kokoro-v1.0.onnx", FOLDER / "voices-v1.0.bin"
MOST = 600  # characters asked for at once: the page sends a sentence; anything longer is cut, never made for minutes

_lock = threading.Lock()  # one sentence made at a time: Kokoro uses the whole processor anyway
_kokoro = None


def available() -> bool:
    """Kokoro is installed and its two files are in data/voice."""
    if not (MODEL.is_file() and VOICES.is_file()):
        return False
    try:
        import kokoro_onnx  # noqa: F401
    except Exception:
        return False
    return True


def _load():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(str(MODEL), str(VOICES))
    return _kokoro


def warm() -> None:
    """Load the model (about 2 s) before the first press, when a chat page opens."""
    if available():
        with _lock:
            _load()


def clean(text: str) -> str:
    """What Lewis says: plain words, short enough for one go."""
    t = re.sub(r"\s+", " ", re.sub(r"[*_`#<>]", "", re.sub(r"<[^>]*>", "", str(text or "")))).strip()
    return t[:MOST]


def to_wav(samples, rate: int) -> bytes:
    """Kokoro's sound (numbers from -1 to 1) as a 16-bit WAV file the browser plays."""
    import numpy as np
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()


FIRST, NEXT = 0.5, 0.1  # seconds of silence before the first sentence and the rest (owner, 2026-11-22: the first words
# were cut off while the speakers woke up)


def speak(text: str, first: bool = False) -> bytes | None:
    """One sentence in Lewis's voice, as WAV; None when there's nothing to say or Kokoro isn't there."""
    import numpy as np
    t = clean(text)
    if not t or not available():
        return None
    with _lock:
        samples, rate = _load().create(t, voice=VOICE, speed=1.0, lang=LANG)
    lead = np.zeros(int(rate * (FIRST if first else NEXT)), dtype=samples.dtype)
    return to_wav(np.concatenate([lead, samples]), rate)
