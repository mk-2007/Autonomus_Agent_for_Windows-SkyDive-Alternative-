# Windows assistant architecture

## First milestone

Turn a typed request into a verified Windows desktop state. The first goal is to have specified apps running in the user's session. A second workflow creates a plain-text note. Python 3.11 or later handles planning, validation and verification using its standard library. A short-lived Windows PowerShell process performs each native desktop operation.

| Boundary | Responsibility | Acceptance evidence |
| --- | --- | --- |
| CLI | Collect the task, preview the proposed note, dispatch an explicit save | Exercise the real CLI with a fixture model |
| Provider router | Send one planning request to the configured model, optionally switch to Ollama once on Gemini HTTP 429 | Inspect requests and call counts in contract tests |
| Action validation | Accept a bounded note or an unsupported-task response | Reject unknown actions, extra properties and invalid text |
| Local execution | Write UTF-8 text under the working directory's notes folder using a generated filename | Read back the file and verify preview creates nothing |
| Desktop controller | Observe supported app IDs, plan a target set, launch missing apps one at a time, observe after each launch and verify the entire set | Simulate delayed startup, duplicate requests and partial failure. Smoke-test the real Windows adapter |

Desktop planning sends task text and the running IDs drawn from a fixed app list. Note planning sends task text alone with its instructions. Provider output is data. The executor chooses paths and uses exclusive file creation. One invocation handles one task. Fallback happens before any local side effect. Keep prompts, model responses and credentials out of diagnostic logs.

The controller uses one model call to choose the goal state. The local feedback loop chooses the next missing app and verifies process presence in the interactive session. It can launch at most two apps per invocation. On failure it reports where execution stopped. Running the same task again observes the current state and skips apps already running. Process presence does not establish foreground focus or UI readiness.

## Verified Notepad editing

Desktop mode also accepts a bounded `create_note` proposal. The controller validates the generated text and reserves a unique empty file using exclusive creation. The Windows adapter opens the file in modern Notepad and locates the document by process, window class and filename token. It reads and sets the editor's accessibility value, checks the text, then invokes the File menu's Save command. The controller independently reads back the UTF-8 file and compares content, allowing CRLF and LF line endings.

Selection checks precede editing and saving. The adapter sends content through standard input and uses targeted accessibility operations. UI state stays local. If the editor changes, a control is missing, or persistence fails, the controller reports the reserved path and leaves the document available for inspection. The live CLI test exercises the Windows adapter against an actual Notepad window with a local fixture provider.

## Phase goals

Skydive streams audio and screen observations and lets users redirect ongoing work. Our Windows roadmap builds toward that interaction starting with short spoken commands. [OpenAI's description of Skydive](https://openai.com/index/meet-skydive/)

| Phase | Deliverable | Completion check |
| --- | --- | --- |
| 1 · Python foundation | Python owns the CLI, planning, provider fallback and verification. PowerShell handles native UI operations. | Run provider and controller regression tests, then use the Python CLI to write and verify a multiline Unicode document in real Notepad. |
| 2 · Push-to-talk | Hold a shortcut, speak, release, and review the transcript. Submit or correct it using the keyboard. Send the submitted text through the same desktop controller as typed input. | A recorded utterance and a typed request reach the same action. A live mic run creates a verified note. Silence, denied mic access and a cancelled recording produce zero actions. |
| 3 · Interrupt and redirect | Show listening, planning, acting and verified states. A local stop shortcut cancels queued work; a spoken correction starts a new turn with fresh desktop observations. | Interrupt during transcription, planning and between edit and save. Late results from the old turn cannot start a new action. Show which effects already happened. |
| 4 · Shared window context | Let the user select a window, refer to visible controls by voice, and see the agent's proposed target in an overlay. Add optional spoken feedback after verification. | Resolve a reference on two test windows, recheck the selected target before acting, and verify a live task with text and voice in the same session. |

Speech recognition and planning have separate provider settings. The proposed default for Phase 2 captures a short utterance while the shortcut is held and sends it to the configured cloud speech service on release. Keep the recording in memory and discard it after transcription. Show the destination before enabling the mic. Select a speech provider after checking its streaming support, current quota and measured recognition quality on Windows. On quota exhaustion, use an explicitly configured local recognizer if available or offer typed input. Ollama remains a planner option. Record time from release to final transcript separately from time to the first verified desktop action.

For interruptions, tag transcripts, plans and pending actions with a turn ID and check it immediately before each side effect. Break the current monolithic Notepad helper into observable steps before enabling mid-task redirection. Re-observe after a cancelled save so the user can see whether the file changed.

Additional providers implement the same planning contract. Keep transport failures distinct from invalid proposals so a malformed response cannot trigger execution or a provider switch.
