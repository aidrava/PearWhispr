# PearWhispr

Offline voice typing for pearOS. Hold a hotkey (default: double-tap Left Ctrl, push-to-talk),
speak, and the text is typed into the focused app. Speech recognition runs locally with
whisper.cpp; nothing leaves the machine.

**PearWhispr is a fork of [Vocalinux](https://github.com/VocaHQ/vocalinux)
(v0.19.0, commit d69dbcf) by Jatin K Malik, licensed under the GNU Affero General Public
License v3.0 only (AGPL-3.0-only).** The upstream `LICENSE` and copyright notices are kept
unchanged; PearWhispr is distributed under the same license. The full source is this folder.

## Changes vs upstream

- Renamed: Python package `pearwhispr`, commands `pearwhispr` / `pearwhispr-gui`,
  desktop id `xyz.pearos.PearWhispr`, D-Bus name `xyz.pearos.PearWhispr`,
  data in `~/.config/pearwhispr` and `~/.local/share/pearwhispr`.
- New icon set (app tile plus tray off / recording / processing): pear-shaped bar
  silhouette on a dark olive tile with a leaf accent.
- Speed patch built in: whisper.cpp `audio_ctx` is sized to the clip length instead of
  always encoding 30 s, which makes short dictation several times faster on slow CPUs.
- Defaults tuned for 2-core / 4-thread laptops (e.g. i3-8145U, UHD 620): whisper.cpp
  `base.en`, English, 2 threads, VAD sensitivity 4, PipeWire input, a punctuation
  priming prompt.
- Upstream update checks off by default (upstream releases do not apply to the fork).
- Simplified user-level `install.sh` / `uninstall.sh`; no tests, web site or packaging
  recipes from upstream.

## Install

```bash
./install.sh                 # or: ./install.sh --no-autostart
```

Creates a venv in `~/.local/share/pearwhispr/venv` (with system site-packages for GTK),
launchers in `~/.local/bin`, a desktop entry, hicolor icons and an autostart entry.
If an existing Vocalinux install is found, its compiled packages are reused, its models
are moved to `~/.local/share/pearwhispr/models` (a symlink is left at the old path) and
its config is migrated. Otherwise dependencies come from PyPI (needs `portaudio`
headers and a compiler for `pyaudio` / `pywhispercpp`).

Requires Python 3.11+, PyGObject/GTK 3, AyatanaAppIndicator, and membership in the
`input` group for hotkeys on Wayland.

## Uninstall

```bash
./uninstall.sh               # removes venv, launchers, icons, autostart; keeps models + config
./uninstall.sh --purge       # also removes ~/.local/share/pearwhispr and ~/.config/pearwhispr
```
