"""Execute actual provider functions with fake network; no credentials needed."""
import ast
import contextvars
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import Mock, patch

from persistence.model_registry import GROQ_FALLBACK_MODELS


class ChatProviderBudgetTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path("nexus.py").read_text(encoding="utf-8"))
        names = {"_chat_timeout", "get_groq_fallback", "get_mistral_fallback",
                 "_pick_gemini_keys", "_mark_key_failed", "_chat_try_gemini"}
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.scope = dict(time=time, _CHAT_DEADLINE=contextvars.ContextVar("test_deadline", default=None),
            _failed_keys_until={}, get_gemini_keys=lambda: ["synthetic"],
            _pick_groq_keys=lambda: ["synthetic", "second"],
            _get_hive_specialist_hint=lambda m: "", AKIRA_CAPABILITIES_MANIFEST="",
            AKIRA_CAPABILITIES_MANIFEST_VOICE="", CHAT_ACTION_INTEGRITY_RULE="",
            GROQ_FALLBACK_MODELS=GROQ_FALLBACK_MODELS,
            validate_model_before_call=lambda m,c: (m,None),
            enforce_akira_identity_global=lambda a: a,
            PRIMARY_CHAT_MODEL="gemini-3.8-flash", GEMINI_CHAT_FALLBACK_VARIANT="gemini-3.5-flash-lite",
            _log_gemini_error=lambda *args: 429, membrana=types.SimpleNamespace(count=lambda: 0))
        exec(compile(ast.Module(body=functions, type_ignores=[]), "nexus.py", "exec"), self.scope)

    def test_gemini_cooldown_uses_same_namespace_as_writer(self):
        self.scope["_mark_key_failed"]("synthetic", seconds=120)
        self.assertEqual(self.scope["_pick_gemini_keys"](), [])

    def test_budget_expiration_prevents_network_calls(self):
        self.scope["_CHAT_DEADLINE"].set(time.monotonic() - 1)
        network = Mock()
        with patch.dict(sys.modules, {"requests": network}):
            self.assertIsNone(self.scope["get_groq_fallback"]("Hola"))
        network.post.assert_not_called()

    def test_groq_quota_failure_does_not_walk_all_keys(self):
        network = Mock()
        network.post.return_value.status_code = 429
        with patch.dict(sys.modules, {"requests": network}):
            self.assertIsNone(self.scope["get_groq_fallback"]("Hola"))
        self.assertEqual(network.post.call_count, 1)

    def test_groq_preserves_memory_and_conversation(self):
        network = Mock()
        network.post.return_value.status_code = 200
        network.post.return_value.json.return_value = {"choices": [{"message": {"content": "Respuesta real"}}]}
        with patch.dict(sys.modules, {"requests": network}):
            self.assertEqual(self.scope["get_groq_fallback"]("Hola", "previous message", "memory fact"), "Respuesta real")
        payload = network.post.call_args.kwargs["json"]
        self.assertIn("previous message", payload["messages"][1]["content"])
        self.assertIn("memory fact", payload["messages"][1]["content"])
        self.assertLessEqual(network.post.call_args.kwargs["timeout"], 8)

    def test_missing_groq_model_tries_only_one_alternative(self):
        network = Mock()
        network.post.return_value.status_code = 404
        with patch.dict(sys.modules, {"requests": network}):
            self.assertIsNone(self.scope["get_groq_fallback"]("Hola"))
        self.assertEqual(network.post.call_count, 2)

    def test_gemini_quota_failure_advances_provider_immediately(self):
        client = Mock()
        client.models.generate_content.side_effect = RuntimeError("quota")
        genai = types.SimpleNamespace(Client=Mock(return_value=client))
        with patch.dict(sys.modules, {"google": types.SimpleNamespace(genai=genai)}):
            self.assertIsNone(self.scope["_chat_try_gemini"](["synthetic", "second"], "gemini-3.8-flash", "Hola"))
        self.assertEqual(client.models.generate_content.call_count, 1)
        self.assertEqual(genai.Client.call_args.kwargs["http_options"]["retry_options"]["attempts"], 1)

    def test_mistral_does_not_make_paid_request(self):
        network = Mock()
        with patch.dict(sys.modules, {"requests": network}):
            self.assertIsNone(self.scope["get_mistral_fallback"]("Hola"))
        network.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
