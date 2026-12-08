# PearWhispr (offline voice typing; fork of VocaHQ/vocalinux v0.19.0, AGPL-3.0-only)
Keep upstream LICENSE/copyright notices. Document every divergence in README "changes vs upstream".

## Map (src/pearwhispr/)
- main.py — startup, reads config, builds SpeechRecognitionManager
- speech_recognition/recognition_manager.py — engines (whisper.cpp, vosk, faster-whisper, remote), Silero VAD, whisper.cpp transcribe (clip-sized `audio_ctx` speed patch), threads
- custom_dictionary.py (+ term packs) — vocabulary → prompt / corrections
- audio/ — capture (PortAudio; device "pipewire"), PipeWire/Pulse sources, ducking
- ui/ — GTK3 tray, settings dialog, config_manager.py (defaults + schema); text_injection/ — typing backends
- utils/whispercpp_model_info.py — model variants/URLs

## Paths & commands
- Runtime: venv ~/.local/share/pearwhispr/venv, models ~/.local/share/pearwhispr/models, config ~/.config/pearwhispr/config.json
- Reinstall after edits: `~/.local/share/pearwhispr/venv/bin/pip install --no-deps --no-build-isolation --force-reinstall .`
- Restart: `systemctl --user restart 'app-xyz.pearos.PearWhispr@autostart.service'`; logs: journalctl --user -u that unit
- Benchmark: pywhispercpp `Model(path, n_threads=2).transcribe(audio, audio_ctx=N)` on a wav

## Hardware notes (target: 2C/4T i3, UHD 620)
- base.en f16 + 2 threads + dynamic audio_ctx is fastest; q5_1 is slower here; no Vulkan backend built.
- Never delete models; edit config only with the service stopped.
