# Windows Task Assistant project graph

Use this diagram to follow a turn. The [machine-readable graph](project-graph.json) indexes every tracked file, lists module-level definitions in Python and named functions in Rust and PowerShell, and connects local imports, adapter scripts and native entry points. Its edges point from caller to dependency. Runtime callbacks, external services and user interactions appear in the diagram below. The [agent handoff](CONTEXT.md) records working agreements and verification commands.

```mermaid
flowchart TD
  CLI["python -m assistant"] --> Note["Default note preview or save"]
  CLI --> Desktop["--desktop"]
  CLI --> Voice["--voice"]
  CLI --> Window["--window · choose one window"]
  CLI --> Workspace["--workspace · choose 2–4 windows"]
  Desktop & Voice & Window & Workspace --> Session["run_session · one Turn per task"]
  Session --> Watch["watch_escape"]
  Watch --> Hook["Rust watch-esc · Windows keyboard hook"]
  Watch --> Poll["Python polling fallback"]
  Hook & Poll --> Cancel["Turn.cancel · wake reads and stop new actions"]
  Session --> Capture["Voice input · F8 capture and transcript review"]
  Capture --> Speech["Windows dictation or Gemini"]
  Session --> DC["Desktop controller · launch apps or edit note"]
  Session --> WC["Selected-window controller · resolve control and steps"]
  Session --> Cross["Workspace loop · observe, plan one step, recheck"]
  Note & DC & WC & Cross --> Router["Provider router · Gemini or Ollama"]
  Cross --> Adapter["Window adapter · list, observe, activate, invoke"]
  WC --> Adapter
  WC --> Overlay["Preview or hover at verified control bounds"]
  Adapter --> Paint["Rust Paint reader · controls and selected tool"]
  Adapter --> PS["PowerShell UI Automation · window-controls.ps1"]
  DC --> NP["Notepad stages · open, edit, save, verify file"]
  NP --> Edit["edit-notepad.ps1"]
  DC --> Launch["Windows process launch and observation"]
  Adapter --> Verify["Read updated app state"]
  Verify --> Cross
```

## Updating the graph

After staging added or renamed files, run `py -3 tools/project_graph.py` from the repository root. Review the JSON diff alongside the code change. Update this diagram when entry points or runtime boundaries change. The file index covers tracked project inputs. Local credentials, compiled executables, generated notes and test output stay outside the index.
