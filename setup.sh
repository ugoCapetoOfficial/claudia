#!/bin/sh
# One-time setup.
#   ./setup.sh         Kokoro voice: Python venv and ~350 MB of model files (CPU only)
#   ./setup.sh --gpu   also Chatterbox, the expressive voice: ~6 GB venv + ~6 GB models (NVIDIA GPU)
set -e
cd "$(dirname "$0")"

uv venv --python 3.12
uv pip install kokoro-onnx soundfile
mkdir -p models out
BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
[ -f models/kokoro-v1.0.onnx ] || curl -L -o models/kokoro-v1.0.onnx "$BASE/kokoro-v1.0.onnx"
[ -f models/voices-v1.0.bin ]  || curl -L -o models/voices-v1.0.bin  "$BASE/voices-v1.0.bin"

if [ "$1" = "--gpu" ]; then
  CB=voice/chatterbox
  uv venv --python 3.12 "$CB/.venv"
  # setuptools<81: Chatterbox's watermarker still imports pkg_resources.
  uv pip install --python "$CB/.venv/bin/python" chatterbox-tts "setuptools<81"
  mkdir -p "$CB/ckpt/mtl"
  HF=https://huggingface.co/ResembleAI/chatterbox/resolve/main
  # English model in ckpt/, multilingual (Italian, French, ...) in ckpt/mtl/.
  for f in ve.safetensors t3_cfg.safetensors s3gen.safetensors tokenizer.json conds.pt \
           mtl/ve.pt mtl/t3_mtl23ls_v2.safetensors mtl/s3gen.pt mtl/grapheme_mtl_merged_expanded_v1.json; do
    # -C - resumes; Hugging Face downloads sometimes stall halfway.
    until curl -L -C - --retry 10 --speed-limit 50000 --speed-time 30 -o "$CB/ckpt/$f" "$HF/${f#mtl/}"; do sleep 2; done
  done
fi
# Claude owns this repo (DECISIONS #3), so commits here are authored as Claude.
# Repo-local only; an identity already set for this clone is left alone.
if git rev-parse --git-dir >/dev/null 2>&1 && ! git config --local user.name >/dev/null; then
  git config --local user.name Claude
  git config --local user.email noreply@anthropic.com
  echo "commits in this repo are now authored as Claude"
fi

echo "ready: try bin/say \"hello\""
