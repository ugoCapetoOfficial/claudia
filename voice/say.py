"""Speak text in Claudia's voice.

    bin/say "Hello there"                  # speak through the PC speakers
    bin/say -o hello.m4a "Hello there"     # save to a file (wav, or anything ffmpeg can write)
    echo "Hello" | bin/say                 # read text from stdin
    bin/say --play clip.wav                # play any audio file the same way
    bin/say --voices                       # list Kokoro voices

Two engines:
- chatterbox (default when installed): expressive, on the GPU, copying Claudia's voice
  from voice/claudia-ref.wav. A small server (voice/chatterbox/server.py) keeps the model
  loaded; it starts on first use (~20 s) and exits after 30 idle minutes. With the
  multilingual model installed (setup.sh --gpu), -l it, -l fr-fr etc. use it too.
- kokoro: light, CPU-only, instant to start. Claudia's original voice, and the source of
  the reference clip. Used for other voices, languages Chatterbox lacks, or when it's missing.
"""
import argparse
import json
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
KOKORO_MODEL = ROOT / "models" / "kokoro-v1.0.onnx"
KOKORO_VOICES = ROOT / "models" / "voices-v1.0.bin"
CB_DIR = ROOT / "voice" / "chatterbox"
CB_PYTHON = CB_DIR / ".venv" / "bin" / "python"
CB_SOCKET = ROOT / ".voice.sock"
# Languages the multilingual Chatterbox model speaks (chatterbox/mtl_tts.py).
CB_LANGS = set("ar da de el en es fi fr he hi it ja ko ms nl no pl pt ru sv sw tr zh".split())

# Claudia's Kokoro voice: a blend of its two warmest American female voices.
DEFAULT_VOICE = "af_heart:0.7,af_bella:0.3"
LEAD_IN_SECONDS = 0.8
# Other apps drop to this fraction of their volume *slider* while Claudia speaks. PipeWire
# sliders are cubic, so 0.52 on the slider is about -17 dB: clearly under the voice but
# still audible. (0.25 on the slider is about -36 dB, which sounds like silence.)
DUCK_TO = 0.52


# --- ducking -------------------------------------------------------------------------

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


def play(samples, rate) -> None:
    # The sound card sleeps when idle and fades in as it wakes, eating the first
    # words. Lead with silence so the fade lands on nothing.
    lead = np.zeros((int(rate * LEAD_IN_SECONDS),) + samples.shape[1:], dtype=samples.dtype)
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        sf.write(tmp.name, np.concatenate([lead, samples]), rate)
        with ducked(DUCK_TO):
            subprocess.run(["pw-play", tmp.name], check=True)


# --- engines -------------------------------------------------------------------------

def cb_lang(kokoro_lang: str) -> str | None:
    """The Chatterbox language for a Kokoro one (en-us -> en, cmn -> zh), if installed."""
    if not (CB_PYTHON.exists() and (CB_DIR / "ckpt" / "t3_cfg.safetensors").exists()):
        return None
    lang = {"cmn": "zh"}.get(kokoro_lang, kokoro_lang.split("-")[0])
    if lang == "en":
        return lang
    mtl = (CB_DIR / "ckpt" / "mtl" / "t3_mtl23ls_v2.safetensors").exists()
    return lang if mtl and lang in CB_LANGS else None


def _ask_server(request: dict) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect(str(CB_SOCKET))
        f = s.makefile("rw")
        f.write(json.dumps(request) + "\n")
        f.flush()
        return json.loads(f.readline())


def _start_server() -> None:
    log = open(ROOT / "out" / "voice-server.log", "a")
    subprocess.Popen([str(CB_PYTHON), "-I", str(CB_DIR / "server.py")], stdout=log, stderr=log,
                     stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(240):  # model load takes ~20 s
        time.sleep(0.5)
        try:
            if _ask_server({"ping": True}).get("ok"):
                return
        except (OSError, ValueError):
            pass
    raise RuntimeError("voice server did not start; see out/voice-server.log")


def chatterbox(text: str, exaggeration: float, lang: str):
    (ROOT / "out").mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", dir=ROOT / "out") as tmp:
        req = {"text": text, "out": tmp.name, "exaggeration": exaggeration, "lang": lang}
        try:
            reply = _ask_server(req)
        except OSError:
            _start_server()
            reply = _ask_server(req)
        if not reply.get("ok"):
            raise RuntimeError(reply.get("error"))
        return sf.read(tmp.name, dtype="float32")


def kokoro(text: str, voice: str, speed: float, lang: str):
    from kokoro_onnx import Kokoro

    k = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
    style = voice
    if ":" in voice or "," in voice:  # weighted blend, e.g. "af_heart:0.7,af_bella:0.3"
        style = None
        for part in voice.split(","):
            name, _, weight = part.partition(":")
            vec = k.get_voice_style(name.strip()) * float(weight or 1)
            style = vec if style is None else style + vec
    return k.create(text, voice=style, speed=speed, lang=lang)


# --- cli -----------------------------------------------------------------------------

def main() -> None:
    p = argparse.ArgumentParser(description="Speak text in Claudia's voice.")
    p.add_argument("text", nargs="*", help="text to speak (default: read stdin)")
    p.add_argument("-e", "--engine", choices=["auto", "chatterbox", "kokoro"], default="auto")
    p.add_argument("-x", "--exaggeration", type=float, default=0.6, help="chatterbox emotion, ~0.3 calm to ~1.0 dramatic")
    p.add_argument("-v", "--voice", help=f"kokoro voice or blend (default {DEFAULT_VOICE}); implies kokoro")
    p.add_argument("-s", "--speed", type=float, default=1.0, help="kokoro only")
    p.add_argument("-l", "--lang", default="en-us", help="e.g. it, fr-fr, en-gb (Kokoro codes); Chatterbox when it speaks it, else kokoro")
    p.add_argument("-o", "--out", help="write audio here instead of playing it")
    p.add_argument("--play", metavar="FILE", help="play an existing audio file the same way (lead-in, ducking)")
    p.add_argument("--voices", action="store_true", help="list kokoro voices and exit")
    args = p.parse_args()

    if args.play:
        play(*sf.read(args.play, dtype="float32"))
        return
    if args.voices:
        from kokoro_onnx import Kokoro
        print("\n".join(sorted(Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES)).get_voices())))
        return

    text = " ".join(args.text) if args.text else sys.stdin.read()
    if not text.strip():
        sys.exit("nothing to say")

    engine, lang = args.engine, cb_lang(args.lang)
    if engine == "auto":
        engine = "kokoro" if args.voice or not lang else "chatterbox"

    if engine == "chatterbox":
        try:
            samples, rate = chatterbox(text, args.exaggeration, lang or "en")
        except Exception as e:  # never go silent: fall back to the light voice
            print(f"chatterbox failed ({e}); using kokoro", file=sys.stderr)
            engine = "kokoro"
    if engine == "kokoro":
        samples, rate = kokoro(text, args.voice or DEFAULT_VOICE, args.speed, args.lang)

    if not args.out:
        play(samples, rate)
    elif args.out.endswith(".wav"):
        sf.write(args.out, samples, rate)
    else:
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            sf.write(tmp.name, samples, rate)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp.name, args.out], check=True)


if __name__ == "__main__":
    main()
