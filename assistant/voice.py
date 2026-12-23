"""One push-to-talk turn, from microphone audio to a reviewed desktop task."""

from array import array
import ctypes
from io import BytesIO
import os
import subprocess
import time
import unicodedata
import wave

from .desktop import run_desktop
from .speech import transcribe

RATE = 16000
BLOCK = 320
MAX_SECONDS = 20


def capture(*, pressed=None, stream=None, pause=time.sleep, report=print, turn=None):
    device_errors = (OSError,)
    if pressed is None:
        if os.name != "nt":
            raise RuntimeError("Push-to-talk requires Windows.")
        pressed = lambda key: bool(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000)
    if stream is None:
        try:
            import sounddevice
        except ImportError:
            raise RuntimeError("Install requirements-voice.txt to use the microphone.") from None
        stream = sounddevice.RawInputStream
        device_errors += (sounddevice.PortAudioError,)
    report("Hold F8 and speak after 'Recording'. Release to transcribe. Esc cancels.")

    def cancelled():
        if turn:
            if pressed(0x1B):
                turn.cancel()
            turn.check()
            return False
        return pressed(0x1B)

    while not pressed(0x77):
        if cancelled():
            return None
        pause(0.02)
    pcm = bytearray()
    try:
        with stream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as mic:
            report("Recording (20 second limit)...")
            while pressed(0x77) and len(pcm) < MAX_SECONDS * RATE * 2:
                if cancelled():
                    return None
                block, overflow = mic.read(BLOCK)
                if overflow:
                    raise RuntimeError("Microphone input overflowed. Please try again.")
                pcm.extend(block)
    except device_errors as error:
        raise RuntimeError(f"Microphone unavailable: {error}") from None
    if cancelled():
        return None
    # Ignore taps and clips below a low PCM amplitude threshold.
    if len(pcm) < RATE // 5 * 2 or max(map(abs, array("h", pcm)), default=0) < 120:
        return None
    out = BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        wav.writeframes(pcm)
    return out.getvalue()


def clean_task(text):
    if not isinstance(text, str):
        raise ValueError("Invalid transcript.")
    text = " ".join(text.split())
    if (any(unicodedata.category(char) in {"Cc", "Cs"} or char in "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
            for char in text) or len(text.encode("utf-16-le")) > 16000):
        raise ValueError("Invalid transcript.")
    return text


def voice_turn(*, env=None, record=capture, recognize=transcribe, execute=run_desktop,
               ask=input, report=print, turn=None, read=None, destination=None):
    env = os.environ if env is None else env
    provider = env.get("SPEECH_PROVIDER", "gemini")
    if provider not in ("gemini", "windows"):
        raise ValueError("Set SPEECH_PROVIDER to gemini or windows.")
    report("Audio destination: " + ("Google Gemini" if provider == "gemini" else "Windows local recognizer"))
    report("Reviewed text goes to " + (destination or "the " + env.get("PROVIDER", "gemini") + " desktop planner") + ".")
    if turn:
        turn.state("Listening")
    audio = capture(turn=turn, report=report) if turn and record is capture else record()
    if turn:
        turn.check()
    if not audio:
        report("Cancelled or no audible input.")
        return
    started = time.monotonic()
    try:
        if turn:
            turn.state("Transcribing")
        text = clean_task(read(recognize, audio, env) if read else recognize(audio, env))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        if turn:
            turn.check()
        report(f"Transcription unavailable: {error}")
        text = clean_task(ask("Type your command, or press Enter to cancel: "))
    finally:
        del audio
    if not text:
        report("No command submitted.")
        return
    report(f"Ready for review after {time.monotonic() - started:.1f}s.")
    while True:
        if turn:
            turn.check()
        report("Transcript: " + text)
        choice = ask("[R]un, [E]dit, or Enter to cancel: ").strip().lower()
        if choice == "r":
            if turn:
                turn.check()
            started = time.monotonic()
            execute(text)
            report(f"Desktop task finished in {time.monotonic() - started:.1f}s.")
            return
        if choice != "e":
            return
        text = clean_task(ask("Replacement command (Enter cancels): "))
        if not text:
            return
