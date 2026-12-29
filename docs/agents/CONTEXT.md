# Agent handoff

Build an original Windows assistant that accepts a spoken or typed goal, acts on supported desktop controls and verifies what happened. The user wants phase-sized deliveries, parallel work with distinct ownership, review, tests and several focused commits per merge. Prefer Rust for latency-sensitive Windows operations. Python coordinates models, speech and turns. Start with the [project graph](PROJECT_GRAPH.md), [architecture and phase history](../../ARCHITECTURE.md) and [setup and benchmark instructions](../../README.md).

## Current baseline

Phases 1–6 cover provider routing, Notepad, push-to-talk, interruption and redirect, selected-window controls, hover and multi-step actions, and adaptive goals across selected windows. PR 5 introduced the Rust Paint reader. Phase 7 adds event-driven Esc and measures both cancellation delivery and the time until a turn can return. The phase implementation is identifiable by commits `a34c5b7`, `877b567`, `3d66a30` and `b346612`. Check the current branch and PR before starting new work. [Phase 7 PR](https://github.com/mk-2007/Autonomus_Agent_for_Windows-SkyDive-Alternative-/pull/6)

| Area | Where to work | Behavior to preserve |
| --- | --- | --- |
| Model and speech routing | `assistant/provider.py`, `speech.py`, `voice.py` | Gemini quota fallback is configurable. Ollama is loopback. Speech provider choice is separate. Review the transcript before acting. |
| Cancellation | `native/src/escape.rs`, `assistant/escape.py`, `session.py`, `turn.py` | One listener per turn. Startup must succeed before dispatch. A late model result cannot authorize another action. An admitted Windows call settles and records its effect before redirect. |
| Supported controls | `assistant/window_controls.py`, `window_native.py`, `native/src/main.rs`, `src/windows/window-controls.ps1` | Recheck window identity, target and bounds before acting. Keep the Paint snapshot schema compatible across native and PowerShell readers. |
| Cross-app goals | `assistant/workspace_session.py`, `cross_app.py` | Bind selected windows to aliases. Reobserve after inference and activation. Admit one bounded step at a time and verify completion evidence. |
| Desktop notes | `assistant/desktop.py`, `notepad_stages.py`, `src/windows/edit-notepad.ps1` | Reserve a new path and confirm saved text from disk. Report partial effects when stopped. |

## Working together

1. Inspect `git status -sb` and `git log -5 --oneline`. Agree on each agent's files and any shared protocol before editing. Use separate branches or worktrees for simultaneous independent changes.
2. Run the offline suite with `py -3 -X utf8 -m unittest discover -s tests -v`. Build native changes with `cargo build --release --locked --manifest-path native/Cargo.toml`. The runtime selects the release executable under `native/target/release/`.
3. Schedule foreground, microphone and Esc-injection tests serially on the Windows desktop. The [README](../../README.md) lists the opt-in test flags and the benchmark. The attended voice check needs a person at the microphone. Synthesized speech and a blocked model fixture exercise different paths from live microphone and network calls.
4. Review the diff, update the graph for new modules and record results with hardware-dependent timings identified as local measurements. Keep API keys in local configuration and share only the tracked example. Use focused commits and merge after verification.

## Evidence and open limits

Phase 7 verification covered 54 unattended Python tests across the suite and a foreground retry. Two existing live window tests initially encountered foreground restrictions in a background shell. Both passed from a foreground Windows console. The attended microphone test was skipped. The Rust release build and 20 end-to-end benchmark trials completed.

Five trials per scenario and listener on the development PC measured median native Esc delivery at 1.19 ms during blocked inference and 0.79 ms during an admitted Paint action. Python polling measured 10.89 ms and 10.20 ms respectively. The native model turn observed the stop at 1.63 ms. The Paint turn waited about 1.32 seconds for its verified tool selection. No follow-up action ran in any trial.

The agent observes supported accessibility controls and app-specific state. Screen-wide visual reasoning, arbitrary controls and continuous voice have no implementation in this baseline. Select the next phase with the user before expanding those boundaries.
