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
| 5 · Additional apps and multi-step goals | Move the pointer over a target, select Paint tools and navigate Settings with local sequences or a provider-generated plan. | Verify real hover, tool selection and category navigation. Reject invalid plans before execution and stop if a later target disappears. |
| 6 · Cross-app goals | Bind a goal to two to four selected windows. Observe supported state, select a single action, activate its window, act and repeat. | Complete one spoken Calculator-to-Paint task; change state during a pending decision and verify the next action changes. |
| 7 · Native Esc detection | Arm a Rust keyboard listener before an interactive turn can act. Pass Esc to the active application and signal cancellation to the turn. | Measure Esc to cancellation and Esc to session completion during blocked inference and an in-flight Windows action. Verify that neither case admits a subsequent action. |

Phase 2 uses a 16 kHz mono PCM recording from the default Windows microphone. F8 bounds capture to one utterance, with a maximum duration of 20 seconds. Gemini accepts the in-memory WAV, or Windows desktop dictation processes it locally. Speech and planning settings are independent. A cloud HTTP 429 can switch to Windows dictation when configured. The CLI displays a transcript for correction or submission. Only a submitted command reaches the typed desktop controller. The CLI times transcript preparation and desktop execution separately.

Phase 3 assigns a fresh turn to each submitted task and replacement. A local Esc watcher cancels that turn. Inference runs independently of the session input loop, so a slow result can be discarded while the user supplies a correction. The controller checks its turn before admitting a native action. Once admitted, an operation can finish and its effect is recorded on the original turn. The session waits for native execution to settle before starting the replacement.

Interactive Notepad execution separates opening, editing and saving. Each operation locates the target document. Save checks the editor text before invoking the menu command. On interruption, the controller inspects the editor when available and reads the reserved file. The unattended Windows acceptance test stops after a real edit, checks the first file, then verifies a corrected document on disk.

Phase 4 binds an interactive session to the chosen top-level window handle, process, app and title. The picker lists eligible Calculator and Notepad windows. Spoken and typed control requests share a local resolver. It matches one visible digit button or menu by observed name or automation ID. A brief nonactivating outline previews the control at its screen coordinates. Before invocation, the controller and native adapter recheck the window and control identity, visibility, enabled state and bounds. Calculator display text and Notepad menu expansion provide the verification result. Optional Windows speech synthesis reads that result.

Additional providers implement the same planning contract. Keep transport failures distinct from invalid proposals so a malformed response cannot trigger execution or a provider switch.

The workspace coordinator gives each window an alias for the lifetime of the goal. The model chooses a single control on each round. The coordinator rechecks observations after inference and activation, bounds retries after state changes, and rejects repeated actions against identical observations. A completion response must cite matching current state or a verified step. The planner judges whether that evidence satisfies the user's wording; the coordinator checks the cited facts. A stopped goal can leave completed effects in more than one app.
