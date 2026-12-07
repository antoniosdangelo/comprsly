# Comprsly

Comprsly fixes your spelling and grammar as you type in AI chats and everyday apps, then, in AI chats, optionally shortens the whole prompt by cutting the padding. Everything runs on your own computer. Nothing you type leaves it.

[comprsly.com](https://comprsly.com) · [Get it free on the Microsoft Store](https://apps.microsoft.com/detail/9N8W5HPJ4DHV)

![The Comprsly review card, listing three ticked spelling and grammar fixes above an Apply 3 fixes button](docs/screenshot.png)

## Install

**Version 1.1.6** (December 2026). Free, no account.

**Windows 10 and 11:** open the [Microsoft Store listing](https://apps.microsoft.com/detail/9N8W5HPJ4DHV) and click Get. Prefer not to use the Store? Run the [direct installer](https://github.com/antoniosdangelo/comprsly/releases/download/windows/ComprslySetup.exe). It is not signed yet, so Windows may warn you: click More info, then Run anyway.

**Mac (beta, Apple silicon):** download [Comprsly-mac.tar.gz](https://github.com/antoniosdangelo/comprsly/releases/download/mac/Comprsly-mac.tar.gz), open it and drag Comprsly into Applications. It is not signed by Apple yet, so the first time you open it go to System Settings, then Privacy & Security, and click Open Anyway. Then allow Accessibility when asked.

**Linux (beta, X11 desktops):** download [Comprsly-x86_64.AppImage](https://github.com/antoniosdangelo/comprsly/releases/download/linux/Comprsly-x86_64.AppImage), make it executable (right click, Properties, Allow executing, or `chmod +x` in a terminal) and run it. It works in X11 sessions, not Wayland, so pick "Xorg" or "X11" on the login screen if your desktop offers both. Run it with `--check` from a terminal to see what it can reach.

Launch Comprsly once and it runs in the background, appearing when you type in a supported app.

## Use

1. **Type in an AI chat as usual.** A small round badge appears in the box once there is text in it.
2. **Click the badge** to see the spelling and grammar fixes. Each one shows the old text struck through and the correction beside it. Confident ones are ticked, less certain ones are left for you to check.
3. **Click Apply** to write the ticked fixes into the box. Nothing changes until you do.
4. **Optionally, click Compress.** It cuts the padding from your prompt (greetings, hedges, filler, sign-offs) and shows the result side by side with the tokens saved. Apply it or leave it. It is instant and needs no download. On Windows you can switch on a local AI model in Settings for a deeper rewrite, a one time download of about 1 GB.

Filler and wordy phrases are trimmed in English and Spanish prompts.

**Where it appears:** Claude (including Claude Code), ChatGPT, Gemini (including the Chrome side panel), Perplexity, Copilot, Grok and DeepSeek, plus Le Chat, Poe, Hugging Face, You.com, Pi and Character.AI.

**In a terminal:** Windows Terminal, PowerShell, Command Prompt, Git Bash, WSL, and the integrated terminal in VS Code, Cursor and Windsurf, but only while an AI CLI is running there: Claude Code, Codex CLI, Copilot CLI or Gemini CLI.

**In everyday apps (Windows):** Slack, Teams, Discord, and plain text boxes on web pages in Chrome and Edge, like forms, comments and email subject lines. Here it fixes spelling and grammar only, with no Compress. Each app has its own switch in Settings.

**On a Mac and Linux** the badge works in any text box, and Compress shows only in AI apps and AI chat tabs.

It never shows on password boxes, and on Windows never on the browser address bar. Everywhere else it stays out of the way, by design.

## Privacy

Spelling and grammar run on your computer with a rules engine: no model, no network. The shortening step uses rules too, or, if you switch it on in Windows Settings, a small open model running locally on your CPU. There is no account, no sign in and no telemetry. Settings, history and logs stay on your machine, in `%LOCALAPPDATA%\Comprsly` on Windows, `~/Library/Application Support/Comprsly` on a Mac and `~/.local/share/Comprsly` on Linux.

Full policy: [comprsly.com/privacy](https://comprsly.com/privacy/)

## Help

**The badge does not appear.** Check that **AI chat apps** is on in Settings, General, and that you are in one of the apps listed above. The badge only shows once there is text in the box, and in a terminal only when an AI CLI is running.

**Compress says there is nothing to cut.** The prompt is already tight. On Windows, the AI model in Settings can rewrite it shorter.

**Something else.** The `debug.log` file in the folder above records what Comprsly is doing and is the fastest way to see what went wrong.

Questions: [contact@comprsly.com](mailto:contact@comprsly.com)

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
- [x] R14 · Uses less memory when you are not typing (S)
- [ ] R15 · A signed Windows installer, so Windows no longer shows a warning (M)
- [ ] R16 · Spelling and grammar in everyday apps like Slack, Teams and web forms (M)
- [ ] R17 · Spelling and grammar in email bodies, Notion and Word, without losing formatting (L)
- [ ] R18 · Compress without the AI model: instant, nothing to download (M)

Up next: R12


## Build from source

```
pip install -r product/build/requirements.txt
python product/backend/main.py
```

Run the tests with `python -m unittest discover -s product/backend -p "test_*.py"`. Packaging the installers is covered in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [product/LICENSE](product/LICENSE).
