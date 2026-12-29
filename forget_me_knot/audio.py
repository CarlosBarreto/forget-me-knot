"""Cuts and joins real voices with the standard library. Mono, 16 bit, 24 kHz."""

import io
import math
import sys
import wave
from array import array

RATE = 24000


def read_wav(data: bytes) -> array:
    """Decode a WAV. Raises ValueError when it is not one we can use."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            channels, rate, width = w.getnchannels(), w.getframerate(), w.getsampwidth()
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as error:
        raise ValueError(f"not a WAV file: {error}") from error
    if width != 2 or channels not in (1, 2) or not 8000 <= rate <= 96000:
        raise ValueError("expected 16-bit mono or stereo audio")
    samples = array("h")
    samples.frombytes(frames[:len(frames) - len(frames) % (2 * channels)])
    if sys.byteorder == "big":
        samples.byteswap()
    if channels == 2:
        samples = array("h", ((a + b) // 2 for a, b in zip(samples[::2], samples[1::2])))
    if rate != RATE and samples:
        step, last = rate / RATE, len(samples) - 1
        out = array("h")
        for i in range(int(len(samples) / step)):
            pos = i * step
            k = int(pos)
            nxt = samples[min(k + 1, last)]
            out.append(int(samples[k] + (nxt - samples[k]) * (pos - k)))
        samples = out
    return samples


def write_wav(samples: array) -> bytes:
    if sys.byteorder == "big":
        samples = array("h", samples)
        samples.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    return out.getvalue()


def seconds(samples) -> float:
    return len(samples) / RATE


def silence(duration: float) -> array:
    return array("h", bytes(2 * int(duration * RATE)))


def cut(samples: array, start: float, end: float, margin=0.12) -> array:
    piece = samples[max(0, int((start - margin) * RATE)):int((end + margin) * RATE)]
    fade = min(int(0.03 * RATE), len(piece) // 2)
    for i in range(fade):
        piece[i] = piece[i] * i // fade
        piece[-1 - i] = piece[-1 - i] * i // fade
    return piece


def level(samples: array, target=3200, peak=30000) -> array:
    """Bring each voice to a similar loudness without clipping."""
    if not samples:
        return samples
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    top = max(max(samples), -min(samples))
    if rms < 40:
        return samples                      # silence: amplifying it only adds noise
    gain = min(target / rms, peak / top, 8.0)
    return array("h", (int(s * gain) for s in samples))
