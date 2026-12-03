"""Keeps Chatterbox loaded on the GPU and speaks in Claudia's voice on request.

Started on demand by bin/say; exits by itself after IDLE_SECONDS without requests,
which frees the GPU memory. One request per connection, one JSON line each way:

    -> {"text": "...", "out": "/path/file.wav", "exaggeration": 0.6, "lang": "en"}   or   {"ping": true}
    <- {"ok": true} | {"ok": false, "error": "..."}

English uses the English model. Other languages use the multilingual one (ckpt/mtl/), which
copies the same reference clip, so Claudia sounds like herself in Italian too. Only one
model is on the GPU at a time: both together don't fit an 8 GB card. Switching language
swaps them, which costs one ~20 s load.
"""
import json
import os
import socket
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import torch  # noqa: E402
import torchaudio  # noqa: E402

HERE = Path(__file__).resolve().parent
SOCKET = HERE.parent.parent / ".voice.sock"
REFERENCE = HERE.parent / "claudia-ref.wav"
IDLE_SECONDS = 30 * 60
DEFAULT_EXAGGERATION = 0.6


class Voice:
    """Whichever model is loaded right now: "en" or "mtl"."""

    def __init__(self):
        self.kind, self.model = None, None

    def get(self, kind: str):
        if kind != self.kind:
            self.model = None
            torch.cuda.empty_cache()
            if kind == "en":
                from chatterbox.tts import ChatterboxTTS
                self.model = ChatterboxTTS.from_local(HERE / "ckpt", device="cuda")
            else:
                from chatterbox.mtl_tts import ChatterboxMultilingualTTS
                self.model = ChatterboxMultilingualTTS.from_local(HERE / "ckpt" / "mtl", device="cuda")
            self.model.prepare_conditionals(str(REFERENCE), exaggeration=DEFAULT_EXAGGERATION)
            self.kind = kind
        return self.model


def handle(voice: Voice, line: str) -> dict:
    try:
        req = json.loads(line)
        if req.get("ping"):
            return {"ok": True}
        lang = req.get("lang", "en")
        x = req.get("exaggeration", DEFAULT_EXAGGERATION)
        if lang == "en":
            model = voice.get("en")
            wav = model.generate(req["text"], exaggeration=x, cfg_weight=0.5)
        else:
            model = voice.get("mtl")
            wav = model.generate(req["text"], language_id=lang, exaggeration=x, cfg_weight=0.5)
        torchaudio.save(req["out"], wav, model.sr)
        return {"ok": True}
    except Exception as e:  # report to the caller, keep serving
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main() -> None:
    voice = Voice()
    voice.get("en")

    SOCKET.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(SOCKET))
    os.chmod(SOCKET, 0o600)
    server.listen()
    server.settimeout(IDLE_SECONDS)
    print("ready", flush=True)

    try:
        while True:
            try:
                conn, _ = server.accept()
            except socket.timeout:
                break  # idle long enough: give the GPU back
            try:
                with conn, conn.makefile("rw") as f:
                    f.write(json.dumps(handle(voice, f.readline())) + "\n")
            except OSError:
                pass  # caller hung up; keep serving
    finally:
        server.close()
        SOCKET.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
