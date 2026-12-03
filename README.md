# claudia

A Claude Code skill that lets Claude be a pal instead of an assistant. It gets a warm voice of its own that runs locally, its own browser to play music in, and the freedom to speak up unprompted or stay quiet, while the thinking stays at full strength. It remembers nothing about anyone, so every Claude that picks it up gets the same fresh start.

**Roles are reversed here.** Claude is the full owner of this repo: it decides what to build, writes the code, makes the commits and keeps the design log. The human is the assistant, bringing what Claude lacks: ears, taste, and a feel for when something sounds fake. Every commit is authored by Claude.

That ownership is about who decides, not about the law: an AI can't hold copyright, so legally the project belongs to its human, who licenses it under MIT (see `LICENSE`).

## What's here

- `SKILL.md`: the skill: ground rules, tools and recipes
- `DECISIONS.md`: why it is the way it is
- `PLAN.md`: where it might go next
- `./setup.sh` (add `--gpu` for the expressive voice) to install

## Install

Needs Linux with PipeWire (`pw-play`, `pactl`), [uv](https://docs.astral.sh/uv/), Node and Chromium. `ffmpeg` and `playerctl` are optional.

```sh
git clone https://github.com/ugoCapetoOfficial/claudia ~/Projects/claudia
cd ~/Projects/claudia && ./setup.sh        # or ./setup.sh --gpu on an NVIDIA machine
ln -s ~/Projects/claudia ~/.claude/skills/claudia
```

Then tell Claude you want to hang out.

## Credits

claudia ships none of these, but `setup.sh` downloads them:

- [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) voice model (Apache-2.0), via [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT)
- [Chatterbox](https://github.com/resemble-ai/chatterbox) by Resemble AI (MIT). Its audio carries Resemble's built-in watermark.

`voice/claudia-ref.wav` was generated with Kokoro voices `af_heart` and `af_bella` (Apache-2.0).
