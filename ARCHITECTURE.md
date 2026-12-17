# Windows assistant architecture

## First milestone

Turn a typed request into a verified Windows desktop state. The first goal is to have specified apps running in the user's session. A second workflow creates a plain-text note. Use Node.js 24 and its built-in HTTP client, filesystem API and test runner. A single process keeps installation small on Windows.

| Boundary | Responsibility | Acceptance evidence |
| --- | --- | --- |
| CLI | Collect the task, preview the proposed note, dispatch an explicit save | Exercise the real CLI with a fixture model |
| Provider router | Send one planning request to the configured model, optionally switch to Ollama once on Gemini HTTP 429 | Inspect requests and call counts in contract tests |
| Action validation | Accept a bounded note or an unsupported-task response | Reject unknown actions, extra properties and invalid text |
| Local execution | Write UTF-8 text under the working directory's notes folder using a generated filename | Read back the file and verify preview creates nothing |
| Desktop controller | Observe supported app IDs, plan a target set, launch missing apps one at a time, observe after each launch and verify the entire set | Simulate delayed startup, duplicate requests and partial failure. Smoke-test the real Windows adapter |

Desktop planning sends task text and the running IDs drawn from a fixed app list. Note planning sends task text alone with its instructions. Provider output is data. The executor chooses paths and uses exclusive file creation. One invocation handles one task. Fallback happens before any local side effect. Keep prompts, model responses and credentials out of diagnostic logs.

The controller uses one model call to choose the goal state. The local feedback loop chooses the next missing app and verifies process presence in the interactive session. It can launch at most two apps per invocation. On failure it reports where execution stopped. Running the same task again observes the current state and skips apps already running. Process presence does not establish foreground focus or UI readiness.

## Subsequent milestones

1. Add a Windows adapter for opening the saved note. Bind each operation to a typed action and verify the resulting window in a Windows integration test.
2. Add observation for a user-selected window. Capture the minimum necessary state, expose the intended destination before cloud processing, and test redaction on recorded fixtures.
3. Introduce multi-step execution with bounded steps, cancellation and an observation after each action. Test interruption and partial completion before enabling additional write operations.
4. Add voice input and a desktop UI over the same action boundary. Compare providers on a fixed set of Windows tasks before changing defaults.

Additional providers implement the same planning contract. Keep transport failures distinct from invalid proposals so a malformed response cannot trigger execution or a provider switch.
