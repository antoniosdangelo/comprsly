# Comprsly

Comprsly fixes your spelling and grammar as you type in AI chats, then optionally shortens the whole prompt using a small AI model that runs entirely on your own PC. Nothing you type leaves your computer.

[comprsly.com](https://comprsly.com) · [Get it free on the Microsoft Store](https://apps.microsoft.com/detail/9N8W5HPJ4DHV)

![The Comprsly review card, listing three ticked spelling and grammar fixes above an Apply 3 fixes button](docs/screenshot.png)

**Version 1.1.3** (December 2026).

- **Windows 10 and 11:** on the Microsoft Store, or as a [direct download](https://github.com/antoniosdangelo/comprsly/releases/download/windows/ComprslySetup.exe).
- **Mac (beta):** a [free download](https://github.com/antoniosdangelo/comprsly/releases/download/mac/Comprsly-mac.tar.gz) for Macs with Apple silicon.
- **Linux (beta):** a [single download](https://github.com/antoniosdangelo/comprsly/releases/download/linux/Comprsly-x86_64.AppImage) for X11 desktops.

## What it does

A small round badge appears in the box you are already typing in. Click it and you get two steps.

1. **Spelling and grammar.** Each fix is listed with the old text struck through and the correction beside it. Confident ones are ticked, less certain ones are left for you to check. Nothing changes until you click Apply.
2. **Make it concise.** Optional, and runs the local model. Your prompt and the shorter version sit side by side with the tokens saved, and again nothing changes until you click.

**Where it appears:** Claude (including Claude Code), ChatGPT, Gemini (including the Chrome side panel), Perplexity, Copilot, Grok and DeepSeek, plus Le Chat, Poe, Hugging Face, You.com, Pi and Character.AI.

**In a terminal:** Windows Terminal, PowerShell, Command Prompt, Git Bash, WSL, and the integrated terminal in VS Code, Cursor and Windsurf. It only wakes up when an AI CLI is actually running there, so an ordinary prompt is left alone. The CLIs it recognises are Claude Code, Codex CLI, Copilot CLI and Gemini CLI.

Everywhere else it stays out of the way, by design.

## Install

**Windows:** open the [Microsoft Store listing](https://apps.microsoft.com/detail/9N8W5HPJ4DHV) and click Get. Prefer not to use the Store? Run the [direct installer](https://github.com/antoniosdangelo/comprsly/releases/download/windows/ComprslySetup.exe). It is not signed yet, so Windows may warn you: click More info, then Run anyway.

**Mac (beta):** download [Comprsly-mac.tar.gz](https://github.com/antoniosdangelo/comprsly/releases/download/mac/Comprsly-mac.tar.gz), open it and drag Comprsly into Applications. It is not signed by Apple yet, so the first time you open it go to System Settings, then Privacy & Security, and click Open Anyway. Then allow Accessibility when asked.

**Linux (beta):** download [Comprsly-x86_64.AppImage](https://github.com/antoniosdangelo/comprsly/releases/download/linux/Comprsly-x86_64.AppImage), make it executable (right click, Properties, Allow executing, or `chmod +x` in a terminal) and run it. It works in X11 sessions, not Wayland, so pick "Xorg" or "X11" on the login screen if your desktop offers both. Both steps work on Linux: the first time you click Compress, Comprsly downloads its AI model, about 1 GB, once. Run it with `--check` from a terminal to see what it can reach.

Launch Comprsly once and a short setup screen walks you through it. After that it runs in the background and appears when you type in a supported app. It is free and there is no account.

## Privacy

Spelling and grammar run on your PC with a rules engine: no model, no network. The shortening step uses a small open model running locally on your CPU. There is no account, no sign in and no telemetry. Settings, history and logs live in `%LOCALAPPDATA%\Comprsly`, on your machine only.

Full policy: [comprsly.com/privacy](https://comprsly.com/privacy/)

## Build it yourself

```
pip install -r product/build/requirements.txt
python product/backend/main.py
```

The tests:

```
python -m unittest discover -s product/backend -p "test_*.py"
```

More detail, including how to package the installer, is in [CONTRIBUTING.md](CONTRIBUTING.md).

## Roadmap

- [x] R1 · Fixes spelling and grammar and shortens prompts on your PC, nothing leaves your machine (L)
- [x] R2 · A badge in the box you type in, one click to review the changes (M)
- [x] R3 · Works with Claude Code in the terminal (M)
- [x] R4 · Works with Copilot CLI (S)
- [x] R5 · Works with Codex CLI and Gemini CLI (M)
- [x] R6 · Windows installer with a download link that always has the newest version (M)
- [x] R7 · Comprsly for Mac (L)
- [x] R8 · Installs as a folder, so cleaning temp files can no longer break it (S)
- [x] R9 · The badge stays inside short and collapsed text boxes (S)
- [x] R10 · A bigger, easier to see terminal badge and an optional desktop shortcut (S)
- [x] R11 · Comprsly for Linux as a single download (M)
- [ ] R12 · Spanish language support (M)
- [x] R13 · The Microsoft Store version catches up with the newest release (S)
- [ ] R14 · Uses less memory when you are not typing (S)
- [ ] R15 · A signed Windows installer, so Windows no longer shows a warning (M)

Up next: R12

## Help

**The badge does not appear.** Check that **AI chat apps** is on in Settings, General, and that you are in one of the apps listed above. The badge only shows once there is text in the box, and in a terminal only when an AI CLI is running.

**Step 2 is unavailable.** The model is not on your device. Open Settings, AI and download it, about 1 GB.

**Something else.** `%LOCALAPPDATA%\Comprsly\debug.log` records what Comprsly is doing and is the fastest way to see what went wrong.

Questions: [contact@comprsly.com](mailto:contact@comprsly.com)

## License

MIT, see [product/LICENSE](product/LICENSE).
