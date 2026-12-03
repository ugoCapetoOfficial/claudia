#!/bin/sh
# One-time setup: Python env for the voice and the Kokoro model files (~350 MB).
set -e
cd "$(dirname "$0")"
uv venv --python 3.12
uv pip install kokoro-onnx soundfile
mkdir -p models
BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
[ -f models/kokoro-v1.0.onnx ] || curl -L -o models/kokoro-v1.0.onnx "$BASE/kokoro-v1.0.onnx"
[ -f models/voices-v1.0.bin ]  || curl -L -o models/voices-v1.0.bin  "$BASE/voices-v1.0.bin"
echo "ready: try bin/say \"hello\""
