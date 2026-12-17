import unittest
from unittest.mock import Mock

from assistant.provider import ProviderError, generate


class ProviderTests(unittest.TestCase):
    def test_gemini_request(self):
        send = Mock(return_value={"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"thought": True, "text": "hidden"}, {"text": "result"}]}}]})
        self.assertEqual(generate("task", env={"GEMINI_API_KEY": "fixture"}, send=send), ("gemini", "result"))
        _, url, headers, body = send.call_args.args
        self.assertTrue(url.startswith("https://generativelanguage.googleapis.com/"))
        self.assertEqual(headers, {"x-goog-api-key": "fixture"})
        self.assertEqual(body["contents"][0]["parts"][0]["text"], "task")

    def test_quota_switch(self):
        send = Mock(side_effect=[ProviderError("Gemini", 429), {"done": True, "response": "local"}])
        env = {"GEMINI_API_KEY": "fixture", "LOCAL_FALLBACK": "true"}
        self.assertEqual(generate("task", env=env, send=send), ("ollama", "local"))
        self.assertEqual(send.call_count, 2)
        _, url, headers, payload = send.call_args.args
        self.assertEqual(url, "http://127.0.0.1:11434/api/generate")
        self.assertEqual(headers, {})
        self.assertIs(payload["stream"], False)

    def test_other_failures_stop(self):
        for status, fallback in [(429, "false"), (403, "true"), (503, "true")]:
            with self.subTest(status=status):
                send = Mock(side_effect=ProviderError("Gemini", status))
                with self.assertRaises(ProviderError):
                    generate("task", env={"GEMINI_API_KEY": "fixture", "LOCAL_FALLBACK": fallback}, send=send)
                send.assert_called_once()

    def test_configuration_and_incomplete_results(self):
        for env in [{}, {"PROVIDER": "ollama", "OLLAMA_PORT": "0"}, {"GEMINI_API_KEY": "fixture"}]:
            with self.subTest(env=env), self.assertRaises(ValueError):
                generate("task", env=env, send=Mock(return_value={"candidates": []}))
