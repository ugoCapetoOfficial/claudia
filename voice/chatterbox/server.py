"""Keeps Chatterbox loaded on the GPU and speaks in Claudia's voice on request.

Started on demand by bin/say; exits by itself after IDLE_SECONDS without requests,
which frees the GPU memory. One request per connection, one JSON line each way:

    -> {"text": "...", "out": "/path/file.wav", "exaggeration": 0.6}   or   {"ping": true}
    <- {"ok": true} | {"ok": false, "error": "..."}
"""
import json
import os
import socket
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import torchaudio  # noqa: E402
from chatterbox.tts import ChatterboxTTS  # noqa: E402

HERE = Path(__file__).resolve().parent
SOCKET = HERE.parent.parent / ".voice.sock"
REFERENCE = HERE.parent / "claudia-ref.wav"
IDLE_SECONDS = 30 * 60
DEFAULT_EXAGGERATION = 0.6


def handle(model, line: str) -> dict:
    try:
        req = json.loads(line)
        if req.get("ping"):
            return {"ok": True}
        wav = model.generate(req["text"], exaggeration=req.get("exaggeration", DEFAULT_EXAGGERATION), cfg_weight=0.5)
        torchaudio.save(req["out"], wav, model.sr)
        return {"ok": True}
    except Exception as e:  # report to the caller, keep serving
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main() -> None:
    model = ChatterboxTTS.from_local(HERE / "ckpt", device="cuda")
    model.prepare_conditionals(str(REFERENCE), exaggeration=DEFAULT_EXAGGERATION)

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
                    f.write(json.dumps(handle(model, f.readline())) + "\n")
            except OSError:
                pass  # caller hung up; keep serving
    finally:
        server.close()
        SOCKET.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
