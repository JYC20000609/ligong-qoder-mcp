# ⚡ Ligong (力工) — VS Code / Cursor Status Bar Capsule

Zero-dependency status bar companion for [`ligong-qoder-mcp`](https://github.com/qianxunslimg/ligong-qoder-mcp):

- **3 Playful States at a Glance**:
  - `⚡ 力工 · 待命 (189.1k)` — Auto-delegation ON + today's offloaded context tokens
  - `🏃 力工 2路搬砖 · 46轮` — Animated spinner while local `qodercli` / `codex` workers run
  - `☕ 力工 · 摸鱼中 (OFF)` — Paused (`ligong off`, Brain-direct full-speed mode)
- **Rich Hover Popover**: 1-click ON/OFF toggle, live worker turn/activity cards, direct `progress.md` Trace & `ligong watch` terminal links, and pending worktree `Merge` / `Clean` buttons.
- **Zero Overhead**: Pure Node stdlib (`fs.watch` + lightweight tail reads of `~/.config/ligong/state.json` and `~/.cache/ligong/`), zero npm runtime dependencies.

## Install

```bash
cd vscode-ligong
python3 scripts/package_vsix.py
code --install-extension ligong-statusbar-0.2.0.vsix
```
