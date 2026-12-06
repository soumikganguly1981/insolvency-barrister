"""Thin wrappers around the Anthropic and OpenAI APIs."""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field

import anthropic
import openai


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, i: int, o: int) -> None:
        self.input_tokens += i or 0
        self.output_tokens += o or 0


@dataclass
class LLM:
    anthropic_key: str
    openai_key: str
    claude_model: str = "claude-opus-5-5"
    gpt_model: str = "gpt-5"
    usage: dict = field(default_factory=lambda: {"claude": Usage(), "gpt": Usage()})

    def __post_init__(self):
        self._claude = anthropic.Anthropic(api_key=self.anthropic_key, timeout=600)
        self._gpt = openai.OpenAI(api_key=self.openai_key, timeout=600)

    def claude(self, system: str, user: str, max_tokens: int = 8000) -> str:
        resp = self._claude.messages.create(
            model=self.claude_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        self.usage["claude"].add(resp.usage.input_tokens, resp.usage.output_tokens)
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def read_pdf(self, data: bytes, name: str = "document.pdf") -> str:
        """Use Claude's PDF vision to transcribe a scanned/handwritten PDF, keeping paragraph numbers."""
        with self._claude.messages.stream(
            model=self.claude_model,
            max_tokens=32000,
            system="You are a precise legal transcriber. Output only the transcription.",
            messages=[{"role": "user", "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                "data": base64.b64encode(data).decode()}},
                {"type": "text", "text": (
                    "Transcribe this court document word for word. Keep the original paragraph numbering, "
                    "headings, dates, case numbers, and the judge's name. Mark each page as [Page N]. "
                    "Mark anything illegible as [illegible]. Do not summarise or correct anything.")},
            ]}],
        ) as stream:
            msg = stream.get_final_message()
        self.usage["claude"].add(msg.usage.input_tokens, msg.usage.output_tokens)
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")

    def gpt(self, system: str, user: str, max_tokens: int = 16000) -> str:
        resp = self._gpt.chat.completions.create(
            model=self.gpt_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_completion_tokens=max_tokens,
        )
        if resp.usage:
            self.usage["gpt"].add(resp.usage.prompt_tokens, resp.usage.completion_tokens)
        return resp.choices[0].message.content or ""

    def ask(self, who: str, system: str, user: str, max_tokens: int | None = None) -> str:
        fn = self.claude if who == "claude" else self.gpt
        return fn(system, user, max_tokens) if max_tokens else fn(system, user)


def parse_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
