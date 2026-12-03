"""Speak text with a local Kokoro voice.

    bin/say "Hello there"                  # speak through the PC speakers
    bin/say -o hello.m4a "Hello there"     # save to a file (wav, or anything ffmpeg can write)
    echo "Hello" | bin/say                 # read text from stdin
    bin/say --voices                       # list available voices
"""
import argparse
import json
import subprocess
import time
from contextlib import contextmanager
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "models" / "kokoro-v1.0.onnx"
VOICES = ROOT / "models" / "voices-v1.0.bin"

# Claudia's voice: a blend of Kokoro's two warmest American female voices.
DEFAULT_VOICE = "af_heart:0.7,af_bella:0.3"
LEAD_IN_SECONDS = 0.8
# Other apps drop to this fraction of their volume *slider* while Claudia speaks. PipeWire
# sliders are cubic, so 0.52 on the slider is about -17 dB: clearly under the voice but
# still audible. (0.25 on the slider is about -36 dB, which sounds like silence.)
DUCK_TO = 0.52


def _streams() -> dict[int, list[int]]:
    """Every app currently playing audio, as {stream index: [raw channel volumes]}."""
    out = subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"], capture_output=True, text=True)
    if out.returncode != 0:
        return {}
    return {s["index"]: [c["value"] for c in s["volume"].values()] for s in json.loads(out.stdout)}


def _set(index: int, volumes: list[int]) -> None:
    subprocess.run(["pactl", "set-sink-input-volume", str(index), *map(str, volumes)],
                   stderr=subprocess.DEVNULL, check=False)


def _fade(streams: dict[int, list[int]], start: float, end: float, steps: int = 6) -> None:
    for i in range(1, steps + 1):
        f = start + (end - start) * i / steps
        for idx, vols in streams.items():
            _set(idx, [round(v * f) for v in vols])
        time.sleep(0.05)


@contextmanager
def ducked(factor: float):
    """Turn every other app down while speaking, then put each one back where it was."""
    streams = _streams()
    _fade(streams, 1.0, factor)
    try:
        yield
    finally:
        _fade(streams, factor, 1.0)
        for idx, vols in streams.items():
            _set(idx, vols)  # land exactly on the original volume


def resolve_voice(kokoro: Kokoro, spec: str):
    """Accept a voice name ("af_heart") or a weighted blend ("af_heart:0.7,af_bella:0.3")."""
    if ":" not in spec and "," not in spec:
        return spec
    style = None
    for part in spec.split(","):
        name, _, weight = part.partition(":")
        vec = kokoro.get_voice_style(name.strip()) * float(weight or 1)
        style = vec if style is None else style + vec
    return style


def main() -> None:
    p = argparse.ArgumentParser(description="Speak text with a local Kokoro voice.")
    p.add_argument("text", nargs="*", help="text to speak (default: read stdin)")
    p.add_argument("-v", "--voice", default=DEFAULT_VOICE)
    p.add_argument("-s", "--speed", type=float, default=1.0)
    p.add_argument("-l", "--lang", default="en-us", help="e.g. en-us, en-gb, it, fr-fr, es")
    p.add_argument("-o", "--out", help="write audio here instead of playing it")
    p.add_argument("--voices", action="store_true", help="list voices and exit")
    p.add_argument("--play", metavar="FILE", help="play an existing audio file the same way (lead-in, ducking)")
    args = p.parse_args()

    if args.play:
        samples, rate = sf.read(args.play, dtype="float32")
        play(samples, rate)
        return

    kokoro = Kokoro(str(MODEL), str(VOICES))
    if args.voices:
        print("\n".join(sorted(kokoro.get_voices())))
        return

    text = " ".join(args.text) if args.text else sys.stdin.read()
    if not text.strip():
        sys.exit("nothing to say")

    samples, rate = kokoro.create(text, voice=resolve_voice(kokoro, args.voice), speed=args.speed, lang=args.lang)

    if args.out and args.out.endswith(".wav"):
        sf.write(args.out, samples, rate)
        return
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        sf.write(tmp.name, samples, rate)
        if args.out:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp.name, args.out], check=True)
        else:
            play(samples, rate)


def play(samples, rate) -> None:
    # The sound card sleeps when idle and fades in as it wakes, eating the first
    # words. Lead with silence so the fade lands on nothing.
    lead = np.zeros((int(rate * LEAD_IN_SECONDS),) + samples.shape[1:], dtype=samples.dtype)
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        sf.write(tmp.name, np.concatenate([lead, samples]), rate)
        with ducked(DUCK_TO):
            subprocess.run(["pw-play", tmp.name], check=True)


if __name__ == "__main__":
    main()
