import base64
from pathlib import Path

from .desktop import powershell
from .provider import ProviderError, gemini_content, request


def windows_transcript(audio):
    script = Path(__file__).resolve().parents[1] / "src/windows/transcribe.ps1"
    return powershell(["-ExecutionPolicy", "RemoteSigned", "-File", script],
                      payload=base64.b64encode(audio), timeout=60)


def transcribe(audio, env, *, send=request, local=windows_transcript):
    provider = env.get("SPEECH_PROVIDER", "gemini")
    if provider == "windows":
        return local(audio)
    if provider != "gemini":
        raise ValueError("Set SPEECH_PROVIDER to gemini or windows.")
    fallback = env.get("SPEECH_FALLBACK", "typed")
    if fallback not in ("windows", "typed"):
        raise ValueError("Set SPEECH_FALLBACK to windows or typed.")
    part = {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(audio).decode("ascii")}}
    try:
        return gemini_content([part], "Transcribe the spoken words verbatim in their original language. "
                              "Return only the transcript. Return an empty response if there is no speech.",
                              env.get("SPEECH_MODEL", "gemini-3.5-flash-lite"),
                              env.get("GEMINI_API_KEY", ""), send)
    except ProviderError as error:
        if error.status != 429 or fallback != "windows":
            raise
        return local(audio)
