"""Generate one line with Chatterbox's built-in voice.

    .venv/bin/python try.py out.wav "text" [exaggeration]
"""
import sys
from pathlib import Path

import torchaudio
from chatterbox.tts import ChatterboxTTS

out, text = sys.argv[1], sys.argv[2]
exaggeration = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5

model = ChatterboxTTS.from_local(Path(__file__).parent / "ckpt", device="cuda")
wav = model.generate(text, exaggeration=exaggeration, cfg_weight=0.5)
torchaudio.save(out, wav, model.sr)
print("saved", out)
