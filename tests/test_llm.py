import os
import unittest
from unittest import mock

import support  # noqa: F401
from sourcerer import llm


def completion(text):
    choice = mock.Mock()
    choice.message.content = text
    return mock.Mock(choices=[choice])


class SummaryLanguageTest(unittest.TestCase):
    def lang(self, value):
        with mock.patch.dict(os.environ, {"SOURCERER_SUMMARY_LANG": value}):
            return llm.summary_language()

    def test_english_by_default(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("SOURCERER_SUMMARY_LANG", None)
            self.assertEqual(llm.summary_language(), "en")
        self.assertEqual(self.lang(""), "en")

    def test_german_override(self):
        self.assertEqual(self.lang("de"), "de")
        self.assertEqual(self.lang(" DE "), "de")

    def test_unknown_language_falls_back_to_english(self):
        with mock.patch("builtins.print"):
            self.assertEqual(self.lang("xx"), "en")

    def test_prompts(self):
        en = llm.build_prompt("  Some article text.  ", "en")
        de = llm.build_prompt("  Some article text.  ", "de")
        self.assertIn("in English", en)
        self.assertIn("auf Deutsch", de)
        for prompt in (en, de):
            self.assertIn("Some article text.\n", prompt)
        self.assertIn("in English", llm.system_prompt("en"))
        self.assertIn("auf Deutsch", llm.system_prompt("de"))


class SummarizeTest(unittest.TestCase):
    def summarize(self, lang):
        env = {"GROQ_API_KEY": "test-key", "SOURCERER_SUMMARY_LANG": lang}
        with mock.patch.dict(os.environ, env), mock.patch.object(llm, "Groq") as groq:
            groq.return_value.chat.completions.create.return_value = completion("A summary.")
            result = llm.summarize_text("Article")
        return result, groq

    def test_request(self):
        for lang in ("en", "de"):
            with self.subTest(lang):
                result, groq = self.summarize(lang)
                self.assertEqual(result, "A summary.")
                groq.assert_called_once_with(api_key="test-key")
                kwargs = groq.return_value.chat.completions.create.call_args.kwargs
                self.assertEqual(kwargs["model"], "llama-3.3-70b-versatile")
                self.assertEqual([m["role"] for m in kwargs["messages"]], ["system", "user"])
                self.assertEqual(kwargs["messages"][0]["content"], llm.system_prompt(lang))
                self.assertEqual(kwargs["messages"][1]["content"], llm.build_prompt("Article", lang))

    def test_disabled_without_key(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            self.assertFalse(llm.summaries_enabled())
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            self.assertTrue(llm.summaries_enabled())


if __name__ == "__main__":
    unittest.main()
