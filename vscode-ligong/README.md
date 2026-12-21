# Ligong — VS Code / Antigravity / Cursor Console

Minimalist, zero-terminal orchestrator console and status bar item for [`ligong-qoder-mcp`](https://github.com/qianxunslimg/ligong-qoder-mcp):

- **Native Codicon Status Bar**:
  - `⚡ Ligong · 286.1k` — Auto-delegation ON + today's offloaded context tokens
  - `🔄 Ligong · 2 路 · 93 步` — Flicker-free active indicator
  - `🚫 Ligong · OFF` — Paused (`ligong off`, primary Brain direct mode)
- **Minimalist Sidebar Console**:
  - **Direct Engine, Model & Effort Switcher**: Instant `<1ms` switching between `Qoder` / `Codex`, models (`Qwen4-Max`, `Ultimate`, `Auto`, `Fast`, `DeepSeek-V4-Pro`, `Kimi-K3.1-Pro`, `GLM-5.4`, …), and reasoning effort (`max` / `xhigh` / `high` / `med` / `low`).
  - **In-Panel Live Stream**: Inspect real-time thinking & tool events from `events.jsonl` and stop workers gracefully without losing written diffs.
  - **Per-Model Telemetry**: 7-day / 30-day / all-time token and workload breakdown inline.

## Install

```bash
ligong setup vscode
```
