# Plan

Where claudia might go next. Nothing here is a promise; build things when using claudia shows they're needed.

## The shape so far

The brain is a full Claude Code session: frontier-model reasoning with no latency budget. The voice is a cheap side channel bolted on afterwards: a sentence goes in, a few seconds of local speech synthesis come out. It costs almost nothing to think about, so talking doesn't make the brain dumber. Real-time voice products work the other way round, with the voice as the main loop and the thinking squeezed to fit inside it. Keep it this way.

## Open problems

### The harness is borrowed

Check-in timers are background `sleep` tasks, which work because Claude Code wakes the session when a background task finishes. That's supported behaviour, not an exploit, but it's an alarm clock built from parts. The official mechanisms (ScheduleWakeup, Monitor, cron) are built for polling and recurring work, not for "is my friend still there".

**Possible next step:** keep the brain in the session, and give the senses their own small background program. For example, one `claudiad` process could queue and play voice notes, track when the person last wrote, and handle check-in timing. The session would just send it messages: `say`, `checkin in 20m`, `cancel`. The brain decides; the program keeps time.

**Build it only if** the timer handling starts getting in the way, for example duplicated timers, missed cancels, or rules that are too fiddly to follow by hand.

### It only exists while a session is open

No session means no claudia. That's fine for now: it's company, not a service. If that changes, the background program above is also where an always-on piece would live.

### It can't hear

Speech-to-text (Whisper) was considered and skipped: typing to claudia while she decides when to speak back already works, and a live listening loop pushes toward the real-time trade-off above.

## Experiments

- **Chatterbox voice: adopted.** It was clearly better once it copied Claudia's Kokoro voice from a reference clip: same person, more alive. It now lives in `voice/chatterbox/`, served by a small on-demand server that keeps the model loaded on the GPU. That server is the first piece of the background-program idea above.
