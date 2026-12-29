# Windows Task Assistant

A Windows agent that turns a typed goal into verified desktop actions. Ask it to open Calculator and Notepad, or have it write a new document in Notepad, save through the File menu, and check the contents on disk. A separate CLI workflow previews generated text and saves it on confirmation.

## Quick start

Use Python 3.11 or later from the repository root. Desktop actions need an interactive Windows session with the requested apps installed. The core uses the Python standard library and Windows PowerShell.

1. From the repository root, run `Copy-Item .env.example .env` in PowerShell.
2. Set `GEMINI_API_KEY` in your local `.env`. Choose a free-tier project in Google AI Studio if you want to stay within its free quota. Google publishes model-specific pricing and your project has its own limits. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
3. Run a desktop task.

```powershell
py -3 -X utf8 -m assistant --desktop "Open Calculator and Notepad"
```

The final line lists the app processes verified as running. Running the same launch request again skips apps already running.

### Stop or redirect a task

Press **Esc** during a `--desktop` or `--voice` task. The agent reports which operations started or completed. A Windows operation already in progress can finish. For a stopped Notepad edit, check the reported editor and file state: text can be visible in the window while the reserved file is still empty.

At the replacement prompt, type a corrected request, enter `/voice` to dictate one, or press Enter to finish. A replacement starts with a fresh observation of running apps. Pending planning and transcription responses from the stopped turn are discarded. A request already sent to a provider can still consume quota.

### Write a document in Notepad

```powershell
py -3 -X utf8 -m assistant --desktop "Open Notepad, write a packing list for a train trip, save it and verify the file"
```

This workflow targets modern Windows 11 Notepad. It opens a fresh file under `notes/`, enters the generated content in the editor and chooses Save. The CLI prints the file path after the saved text matches the proposal. Keep the target document selected until verification finishes. If the editor or Save command becomes unavailable, the CLI reports the reserved file path for inspection. Each new writing request creates a new document.

## Provider settings

### Push-to-talk on Windows

Install the optional microphone dependency once from the repository root.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
.\.venv\Scripts\python.exe -X utf8 -m assistant --voice
```

Keep the voice terminal active. Hold **F8**, wait for **Recording**, say a command such as “Create a packing list in Notepad,” then release F8. Capture stops after 20 seconds. Esc cancels while waiting or recording. Review the transcript, enter **E** to replace it or **R** to send it to the same desktop planner used by `--desktop`. Enter on an empty review prompt cancels. After submission, the usual desktop verification runs.

| Speech setting | Default | Purpose |
| --- | --- | --- |
| `SPEECH_PROVIDER` | `gemini` | Use Gemini audio transcription or `windows` for the first installed Windows desktop speech recognizer |
| `SPEECH_MODEL` | `gemini-3.5-flash-lite` | Audio-capable Gemini model available to your project, using `GEMINI_API_KEY` |
| `SPEECH_FALLBACK` | `typed` | Offer keyboard input on transcription failure. Set to `windows` to try local speech first on cloud HTTP 429 |

The CLI shows the audio destination before opening the microphone. It keeps the short WAV recording in memory. With cloud speech selected, it uploads the recording on release. With local speech selected, the Windows recognizer transcribes it on the PC. The reviewed text then follows `PROVIDER`. For fully local operation choose `SPEECH_PROVIDER=windows` and `PROVIDER=ollama` with an installed Ollama model. A recognition error offers a typed command for review. [Gemini audio documentation](https://ai.google.dev/gemini-api/docs/audio)

### Use a control in a selected window

Open Calculator, modern Notepad, Paint or Settings, then start the window picker from the voice environment.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m assistant --window
```

Select the numbered window. In Calculator, type `press seven` or enter `/voice`, hold F8 and say “seven.” Review the transcript and enter **R**. The assistant briefly outlines the target, checks it again, invokes it, and reports the observed display. Enter `/window` to switch to Notepad and try `open File menu`. Press Esc during a turn to stop, or Enter at the command prompt to finish.

Enter `/controls` to see the available targets in the selected window. Calculator supports digits, Notepad supports File, Edit and View, and Paint supports Pencil and Eraser. Settings supports visible categories in the English navigation pane, including System, Gaming and Accessibility. Audio follows your speech settings. Use `--window --speak` for local narration of verified results.

### Hover and multi-step goals

In Paint, say **“hover over Pencil then select Eraser.”** The pointer moves over Pencil without clicking. The assistant then selects Eraser and checks that Paint reports it active. Direct commands and sequences joined by `then` resolve locally.

In Settings, try **“goal: visit Gaming then return to System.”** The explicit `goal` prefix enables the configured Gemini or Ollama planner for this turn. It receives the goal, app ID, and available control names and IDs. The agent displays the plan and performs up to eight hover or invoke steps in the selected window. It checks each result before continuing and stops if a target changes or verification fails. Press Esc to interrupt. Goals are limited to the controls the adapter exposes, so selecting a Paint tool and drawing on its canvas are different capabilities.

### One goal across selected apps

Open two to four supported windows, then run:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m assistant --workspace
```

Select windows by number, for example `1,2`. Enter `/voice`, hold F8, speak one goal, and review the transcript. With Calculator and Paint selected, try **“Press seven in Calculator, then select Pencil in Paint once the display ends in seven.”** You can also enter the goal as text. Use `/windows` to choose a different set, Esc to stop a running goal, or Enter at the goal prompt to finish.

Workspace mode needs a configured Gemini or Ollama planner. Each decision receives the goal, selected app aliases, visible supported control IDs and names, supported state and verified action history. State includes the Calculator display, selected Paint tool, selected Settings category or expanded Notepad menu. Window titles and screen coordinates stay local. The agent chooses one step at a time, checks that Windows granted focus, and reads the workspace again before deciding what comes next. A goal can use up to eight control actions.

### Desktop model settings

| Setting | Default | Purpose |
| --- | --- | --- |
| `PROVIDER` | `gemini` | Choose `gemini` or `ollama` |
| `GEMINI_API_KEY` | Empty | Key for your Google project |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model available to your project |
| `LOCAL_FALLBACK` | `false` | Set to `true` to try Ollama once when Gemini returns HTTP 429 |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Installed local model tag |
| `OLLAMA_PORT` | `11434` | Port of Ollama on IPv4 loopback |

For fallback, start Ollama and install the configured model, for example with `ollama pull qwen2.5:3b`. Use `ollama list` to check installed tags. To run entirely locally, set `PROVIDER=ollama`. An HTTP 429 can represent a short rate limit or exhausted quota. With fallback disabled, the CLI reports the error and stops. The Google project's billing tier determines charges. [Ollama generate API](https://docs.ollama.com/api/generate) · [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)

## Notes

```powershell
py -3 -X utf8 -m assistant "Write a note with three items to pack for a train trip"
py -3 -X utf8 -m assistant --save "Write a note with three items to pack for a train trip"
```

The first command prints a preview. The second generates a fresh preview and saves that text when you enter `y`. Files are created under `notes/` with unique names.

## Data and credentials

Gemini receives the request text and, in desktop mode, the IDs of supported apps currently running. Ollama receives the same planning input when selected. The local endpoint receives no Gemini key. Git ignores local environment files, generated notes and common credential files. The tracked `.env.example` contains configuration defaults and an empty key field.

## Development

Agents joining the project can start with the [handoff notes](docs/agents/CONTEXT.md) and [project graph](docs/agents/PROJECT_GRAPH.md). The graph includes a machine-readable inventory of all tracked files and their local dependencies.

### Native Windows accessibility and Esc

With the stable Rust MSVC toolchain and Visual Studio C++ build tools installed, build the native helper from the repository root:

```powershell
cargo build --release --locked --manifest-path native/Cargo.toml
```

The assistant automatically uses the release executable for Paint control lists and snapshots. Without the executable it uses the PowerShell reader. Both return control names, identifiers and screen rectangles, and snapshots also report the selected tool. A native read error stops that operation so the agent can report a changed or unavailable window.

Desktop, voice, selected-window and workspace turns use the release executable to listen for Esc across applications. The listener passes the key through to the foreground app. Rebuild the executable after updating from the Paint-only release. A source checkout without a release executable uses the Python polling listener.

During inference, Esc releases the waiting turn and discards any late model result. During a Windows action, Esc blocks the next action. The session waits for the current operation to finish and accounts for its effects before accepting a replacement.

To measure both paths on an interactive Windows desktop, close any open menus and let the benchmark control its new Paint window. Run the two commands separately:

```powershell
py -3 -m benchmarks.escape_latency --samples 5 --backend native
py -3 -m benchmarks.escape_latency --samples 5 --backend poll
```

Each sample starts its clock immediately before injecting Esc. The output gives elapsed milliseconds until the turn receives cancellation (`cancel_ms`), the controller observes the stop (`stopped_ms`), and the session returns (`returned_ms`). Paint samples also report when the admitted tool selection returns (`action_finish_ms`) and verify the selected tool. The benchmark holds Esc for 50 ms so both listeners can see it. Session return includes waiting for key release. The model fixture blocks locally and consumes no API quota.

Medians from five trials per scenario and backend on the development PC, in milliseconds:

| Work in progress | Listener | Cancellation received | Controller stopped | Session returned |
| --- | --- | ---: | ---: | ---: |
| Blocked model call | Rust hook | 1.19 | 1.63 | 66.16 |
| Blocked model call | Python polling | 10.89 | 11.10 | 67.21 |
| Paint tool selection | Rust hook | 0.79 | 1324.54 | 1325.15 |
| Paint tool selection | Python polling | 10.20 | 1346.28 | 1346.49 |

Run `py -3 -X utf8 -m unittest discover -s tests -v` for the offline regression suite. For the real Notepad integration test, run the following in an interactive Windows session. It uses a fixture model, leaves its document open under `notes/`, and verifies multiline Unicode text on disk.

```powershell
$env:TEST_LIVE_NOTEPAD = '1'
py -3 -X utf8 -m unittest discover -s tests -v
Remove-Item Env:TEST_LIVE_NOTEPAD
```

Set `TEST_WINDOWS_SPEECH=1` to include a synthesized English command through the installed Windows recognizer and a real Notepad save. Set `TEST_LIVE_VOICE=1` only for an attended microphone run, using the voice virtual environment. Both speech checks use a fixture planner. The attended test shows the heard words and lets you correct them before submitting.

Set `TEST_WINDOW_CONTROLS=1` to exercise the selected-window session with a new Calculator window and a test document in Notepad. The test uses Windows speech synthesis and recognition, previews each real target, and checks the Calculator display and File menu state.

Set `TEST_APP_WORKFLOWS=1` to include the real Paint and Settings check. It uses Windows speech recognition and a fixture goal planner, moves the pointer, changes the active Paint tool and navigates Settings categories.

Set `TEST_WORKSPACE_GOALS=1` for the cross-app voice acceptance test. It opens fresh Calculator and Paint windows, uses local speech recognition and a deterministic fixture planner, and checks both apps' final state. Offline tests also simulate an external display change during activation and verify that the old decision is discarded.

The architecture document describes the provider boundary, action validation, Windows execution and acceptance criteria for subsequent milestones. [Architecture and roadmap](ARCHITECTURE.md)
