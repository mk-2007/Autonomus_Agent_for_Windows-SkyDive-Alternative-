# Windows Task Assistant

A Windows agent that turns a typed goal into verified desktop actions. Ask it to open Calculator and Notepad together. It checks which are running, asks a model for the desired app set, starts each missing app, and checks the result in your Windows session. A separate note workflow previews generated text and saves it on confirmation.

## Quick start

Use Node.js 24 or later with npm. Desktop actions need an interactive Windows session with the requested apps installed. The core uses only built-in Node modules.

1. From the repository root, run `Copy-Item .env.example .env` in PowerShell.
2. Set `GEMINI_API_KEY` in your local `.env`. Choose a free-tier project in Google AI Studio if you want to stay within its free quota. Google publishes model-specific pricing and your project has its own limits. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
3. Run a desktop task.

```powershell
npm start -- --desktop "Open Calculator and Notepad"
```

The final line lists the app processes verified as running. Running the same request again skips apps already running. The current milestone supports launching these two apps. Screen reading, typing inside apps and voice input are planned extensions.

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
npm start -- "Write a note with three items to pack for a train trip"
npm start -- --save "Write a note with three items to pack for a train trip"
```

The first command prints a preview. The second generates a fresh preview and saves that text when you enter `y`. Files are created under `notes/` with unique names.

## Data and credentials

Gemini receives the request text and, in desktop mode, the IDs of supported apps currently running. Ollama receives the same planning input when selected. The local endpoint receives no Gemini key. Git ignores local environment files, generated notes and common credential files. The tracked `.env.example` contains configuration defaults and an empty key field.

## Development

Run `npm test` for the offline regression suite. Tests cover provider request formats, quota handling, validation, delayed app startup, partial execution, repeat requests, and note confirmation through the CLI. For a live desktop check, run the quick-start task twice and inspect the reported running apps.

The architecture document describes the provider boundary, action validation, Windows execution and acceptance criteria for subsequent milestones. [Architecture and roadmap](ARCHITECTURE.md)
