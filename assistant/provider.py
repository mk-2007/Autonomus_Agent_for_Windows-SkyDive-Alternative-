"""Cloud and loopback model transports for structured proposals."""

import http.client
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

NOTE = ('For a request to write a note return only JSON with exactly two fields: '
        '{"action":"create_note","text":"note content"}. Otherwise return {"action":"unsupported"}.')


class ProviderError(RuntimeError):
    def __init__(self, provider, status):
        super().__init__(f"{provider} returned HTTP {status}")
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(provider, url, headers, payload):
    handlers = [NoRedirect()]
    if provider == "Ollama":
        handlers.append(ProxyHandler({}))
    req = Request(url, data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json", **headers})
    try:
        with build_opener(*handlers).open(req, timeout=60) as response:
            data = json.load(response)
    except HTTPError as error:
        error.close()
        raise ProviderError(provider, error.code) from None
    except (URLError, OSError, http.client.HTTPException):
        raise RuntimeError(f"{provider} connection failed or timed out.") from None
    except (ValueError, UnicodeError):
        raise ValueError(f"{provider} returned an unreadable response.") from None
    if not isinstance(data, dict):
        raise ValueError(f"{provider} returned an invalid response.")
    return data


def gemini_content(parts, instruction, model, key, send, *, json_response=False):
    if not key.strip():
        raise ValueError("Set GEMINI_API_KEY to use Gemini.")
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
        raise ValueError("Invalid Gemini model name.")
    body = {"systemInstruction": {"parts": [{"text": instruction}]},
            "contents": [{"role": "user", "parts": parts}]}
    if json_response:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    data = send("Gemini", f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"x-goog-api-key": key.strip()}, body)
    try:
        candidate = data["candidates"][0]
        if candidate["finishReason"] == "STOP":
            return "".join(p["text"] for p in candidate["content"]["parts"] if not p.get("thought"))
    except (KeyError, IndexError, TypeError, AttributeError):
        pass
    raise ValueError("Gemini did not return a complete response.")


def generate(task, instruction=NOTE, *, env=None, send=request):
    env = os.environ if env is None else env
    provider = env.get("PROVIDER", "gemini")
    fallback = env.get("LOCAL_FALLBACK", "false")
    if fallback not in ("true", "false") or provider not in ("gemini", "ollama"):
        raise ValueError("Set PROVIDER to gemini or ollama and LOCAL_FALLBACK to true or false.")
    if provider == "gemini":
        key = env.get("GEMINI_API_KEY", "").strip()
        if not key:
            raise ValueError("Set GEMINI_API_KEY or choose PROVIDER=ollama.")
        model = env.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
        try:
            return provider, gemini_content([{"text": task}], instruction, model, key, send, json_response=True)
        except ProviderError as error:
            if error.status != 429 or fallback != "true":
                raise

    port = env.get("OLLAMA_PORT", "11434")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("Invalid OLLAMA_PORT.")
    data = send("Ollama", f"http://127.0.0.1:{port}/api/generate", {}, {
        "model": env.get("OLLAMA_MODEL", "qwen2.5:3b"), "prompt": task,
        "system": instruction, "stream": False, "format": "json",
    })
    if data.get("done") is not True or not isinstance(data.get("response"), str):
        raise ValueError("Ollama did not return a complete proposal.")
    return "ollama", data["response"]
