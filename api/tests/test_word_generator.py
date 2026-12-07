import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from ai.word_generator import WordGenerator


class FakeChatGroq:
    def __init__(self):
        self.tool = None
        self.tool_choice = None
        self.prompt = None

    def bind_tools(self, tools, tool_choice):
        self.tool = tools[0]
        self.tool_choice = tool_choice
        return self

    def invoke(self, prompt):
        self.prompt = prompt
        return SimpleNamespace(tool_calls=[{
            "name": self.tool.name,
            "args": {
                "category": "Food",
                "secret_word": "Biryani",
                "hint": "Dum",
            },
        }])


class WordGeneratorTests(unittest.TestCase):
    def test_groq_generation_uses_relevant_category_prompt_and_response(self):
        generator = WordGenerator()
        model = FakeChatGroq()
        with patch.dict(os.environ, {
            "AI_PROVIDER": "groq",
            "GROQ_API_KEY": "test-key",
        }, clear=True), patch("langchain_groq.ChatGroq", return_value=model) as chat_groq:
            result = generator.generate({
                "category": "Food",
                "difficulty": "Hard",
                "custom_words": "",
            })

        self.assertEqual(result["secret_word"], "Biryani")
        self.assertEqual(result["category"], "Food")
        self.assertEqual(result["hint"], "Dum")
        chat_groq.assert_called_once_with(
            model="qwen/qwen3.8-27b",
            temperature=0.6,
            max_tokens=2048,
            top_p=0.95,
        )
        self.assertEqual(model.tool_choice, "generate_word_and_hint")
        prompt = model.prompt
        self.assertIn("Call the generate_word_and_hint function exactly once", prompt)
        self.assertIn("exactly ONE English word", prompt)
        self.assertIn("Make it difficult and indirect", prompt)
        self.assertIn("clearly and specifically belong to the requested category", prompt)
        self.assertIn('Requested category: "Food"', prompt)

    def test_answer_check_does_not_reject_incidental_substrings(self):
        generator = WordGenerator()
        with patch.object(generator, "_generate_groq", return_value={
            "category": "Animals",
            "secret_word": "Art",
            "hint": "party",
        }):
            result = generator._generate_ai("groq", "Animals", "Hard", [])

        self.assertEqual(result["secret_word"], "Art")

    def test_multiword_ai_hint_is_rejected(self):
        generator = WordGenerator()
        with patch.object(generator, "_generate_groq", return_value={
            "category": "Food",
            "secret_word": "Biryani",
            "hint": "Dum cooking",
        }):
            with self.assertRaisesRegex(ValueError, "exactly one word"):
                generator._generate_ai("groq", "Food", "Hard", [])

    def test_random_fallback_uses_a_real_category_and_relevant_hint(self):
        generator = WordGenerator()
        with patch.dict(os.environ, {"AI_PROVIDER": "fallback"}, clear=True), \
                patch("ai.word_generator.random.choice", side_effect=lambda values: values[0]):
            result = generator.generate({"category": "Random"})

        self.assertEqual(result["category"], "Animals")
        self.assertIn(result["hint"], generator.fallback_hints["Animals"])
        self.assertRegex(result["hint"], r"^[A-Za-z]+$")


if __name__ == "__main__":
    unittest.main()
