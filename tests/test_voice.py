from array import array
import base64
import io
import unittest
from unittest.mock import Mock, MagicMock
import wave

from assistant.provider import ProviderError
from assistant.speech import transcribe
from assistant.voice import BLOCK, RATE, capture, voice_turn


class CaptureTests(unittest.TestCase):
    def clip(self, sample, *, cancel=False, denied=False):
        stream = MagicMock()
        if denied:
            stream.side_effect = OSError("access denied")
        mic = stream.return_value.__enter__.return_value
        mic.read.return_value = (array("h", [sample] * BLOCK).tobytes(), False)

        def pressed(key):
            return mic.read.call_count < 15 if key == 0x77 else cancel

        return capture(pressed=pressed, stream=stream, report=Mock())

    def test_memory_wav(self):
        with wave.open(io.BytesIO(self.clip(1000))) as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (RATE, 1, 2))
            self.assertEqual(wav.getnframes(), 15 * BLOCK)

    def test_cancel_silence_denial(self):
        self.assertIsNone(self.clip(0))
        self.assertIsNone(self.clip(1000, cancel=True))
        with self.assertRaisesRegex(RuntimeError, "access denied"):
            self.clip(1000, denied=True)


class RecognitionTests(unittest.TestCase):
    def test_cloud_audio_and_independent_model(self):
        send = Mock(return_value={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "open Notepad"}]}}]})
        text = transcribe(b"wav", {"GEMINI_API_KEY": "fixture", "SPEECH_MODEL": "speech-test", "PROVIDER": "ollama"}, send=send)
        self.assertEqual(text, "open Notepad")
        _, url, headers, payload = send.call_args.args
        self.assertIn("speech-test:", url)
        self.assertEqual(headers, {"x-goog-api-key": "fixture"})
        part = payload["contents"][0]["parts"][0]["inlineData"]
        self.assertEqual((part["mimeType"], base64.b64decode(part["data"])), ("audio/wav", b"wav"))

    def test_local_and_quota_routing(self):
        local = Mock(return_value="local words")
        env = {"GEMINI_API_KEY": "fixture", "SPEECH_FALLBACK": "windows"}
        send = Mock(side_effect=ProviderError("Gemini", 429))
        self.assertEqual(transcribe(b"x", env, send=send, local=local), "local words")
        send.side_effect = ProviderError("Gemini", 403)
        with self.assertRaises(ProviderError):
            transcribe(b"x", env, send=send, local=local)
        local.assert_called_once_with(b"x")
        send.reset_mock()
        self.assertEqual(transcribe(b"x", {"SPEECH_PROVIDER": "windows"}, send=send, local=local), "local words")
        send.assert_not_called()


class TurnTests(unittest.TestCase):
    def turn(self, *, clip=b"wav", transcript="open calculator", answers=(), failure=None):
        run = Mock()
        voice_turn(env={}, record=lambda: clip, recognize=Mock(return_value=transcript, side_effect=failure),
                   execute=run, ask=Mock(side_effect=answers), report=Mock())
        return run

    def test_review_or_correct(self):
        self.turn(answers=["r"]).assert_called_once_with("open calculator")
        self.turn(answers=["e", "open Notepad", "r"]).assert_called_once_with("open Notepad")

    def test_empty_cancelled_or_declined_never_execute(self):
        for options in [{"clip": None}, {"transcript": ""}, {"answers": [""]},
                        {"answers": ["e", ""]}, {"failure": RuntimeError("quota"), "answers": [""]}]:
            with self.subTest(options=options):
                self.turn(**options).assert_not_called()

    def test_typed_fallback_requires_review(self):
        self.turn(failure=ProviderError("Gemini", 429), answers=["open Notepad", "r"]).assert_called_once_with("open Notepad")
