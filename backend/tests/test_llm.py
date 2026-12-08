import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services.llm import LLMService

CONTEXT = [{"filename": "guide.pdf", "chunk_index": 0, "text": "IELTS has four parts."}]


def fake_response(content, finish_reason="stop"):
    choice = SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)
    return SimpleNamespace(choices=[choice])


class LLMServiceTests(unittest.TestCase):
    def make_service(self, response=None, error=None):
        service = LLMService.__new__(LLMService)
        service.client = MagicMock()
        create = service.client.chat.completions.create
        create.side_effect = error
        create.return_value = response
        return service, create

    @patch("app.services.llm.settings")
    def test_gpt_oss_request_limits_reasoning(self, settings):
        settings.GROQ_MODEL = "openai/gpt-oss-20b"
        service, create = self.make_service(fake_response("Four parts [1]."))
        self.assertEqual(service.generate_answer("parts?", CONTEXT), "Four parts [1].")
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["reasoning_effort"], "low")
        self.assertFalse(kwargs["include_reasoning"])

    @patch("app.services.llm.settings")
    def test_non_reasoning_model_gets_no_reasoning_params(self, settings):
        settings.GROQ_MODEL = "llama-3.3-70b-versatile"
        service, create = self.make_service(fake_response("ok"))
        service.generate_answer("q", CONTEXT)
        self.assertNotIn("reasoning_effort", create.call_args.kwargs)

    @patch("app.services.llm.settings")
    def test_empty_answer_returns_fallback(self, settings):
        settings.GROQ_MODEL = "openai/gpt-oss-20b"
        service, _ = self.make_service(fake_response(None, finish_reason="length"))
        self.assertIn("could not generate", service.generate_answer("q", CONTEXT))

    @patch("app.services.llm.settings")
    def test_api_error_returns_fallback(self, settings):
        settings.GROQ_MODEL = "openai/gpt-oss-20b"
        service, _ = self.make_service(error=RuntimeError("model_decommissioned"))
        self.assertIn("could not generate", service.generate_answer("q", CONTEXT))


if __name__ == "__main__":
    unittest.main()
