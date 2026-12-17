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

### Write a document in Notepad

```powershell
py -3 -X utf8 -m assistant --desktop "Open Notepad, write a packing list for a train trip, save it and verify the file"
```

This workflow targets modern Windows 11 Notepad. It opens a fresh file under `notes/`, enters the generated content in the editor and chooses Save. The CLI prints the file path after the saved text matches the proposal. Keep the target document selected until verification finishes. If the editor or Save command becomes unavailable, the CLI reports the reserved file path for inspection. Each new writing request creates a new document.

## Provider settings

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

Run `py -3 -X utf8 -m unittest discover -s tests -v` for the offline regression suite. For the real Notepad integration test, run the following in an interactive Windows session. It uses a fixture model, leaves its document open under `notes/`, and verifies multiline Unicode text on disk.

```powershell
$env:TEST_LIVE_NOTEPAD = '1'
py -3 -X utf8 -m unittest discover -s tests -v
Remove-Item Env:TEST_LIVE_NOTEPAD
```

The architecture document describes the provider boundary, action validation, Windows execution and acceptance criteria for subsequent milestones. [Architecture and roadmap](ARCHITECTURE.md)
