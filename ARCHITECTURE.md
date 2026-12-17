# Windows assistant architecture

## First milestone

Turn a typed request into a plain-text note. This exercises the same boundaries a desktop action needs, with an outcome a user can inspect on disk. Use Node.js 24 and its built-in HTTP client, filesystem API and test runner. A single process keeps installation small on Windows.

| Boundary | Responsibility | Acceptance evidence |
| --- | --- | --- |
| CLI | Collect the task, preview the proposed note, dispatch an explicit save | Exercise the real CLI with a fixture model |
| Provider router | Send one planning request to the configured model, optionally switch to Ollama once on Gemini HTTP 429 | Inspect requests and call counts in contract tests |
| Action validation | Accept a bounded note or an unsupported-task response | Reject unknown actions, extra properties and invalid text |
| Local execution | Write UTF-8 text under the working directory's notes folder using a generated filename | Read back the file and verify preview creates nothing |

Only the task text and the planning instructions go to the model. Provider output is data. The executor chooses paths and uses exclusive file creation. One invocation handles one task. Provider retries and fallback happen before any local side effect. Keep prompts, model responses and credentials out of diagnostic logs.

## Subsequent milestones

1. Add a Windows adapter for opening the saved note. Bind each operation to a typed action and verify the resulting window in a Windows integration test.
2. Add observation for a user-selected window. Capture the minimum necessary state, expose the intended destination before cloud processing, and test redaction on recorded fixtures.
3. Introduce multi-step execution with bounded steps, cancellation and an observation after each action. Test interruption and partial completion before enabling additional write operations.
4. Add voice input and a desktop UI over the same action boundary. Compare providers on a fixed set of Windows tasks before changing defaults.

Additional providers implement the same planning contract. Keep transport failures distinct from invalid proposals so a malformed response cannot trigger execution or a provider switch.
