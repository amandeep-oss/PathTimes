"""Native structured generation. Rates in USD per million tokens."""

import os
from decimal import Decimal
from functools import cache
from typing import Literal, TypeVar

from google import genai
from google.genai import types
from openai import OpenAI
from pydantic import BaseModel

from src.models import PathLine, PathStation
from .types import LlmType

FAST_MODEL_NAME = "gemini-helium"
SLOW_MODEL_NAME = "gpt-6.3-astra"
FAST_PRICING = (Decimal("1.50"), Decimal("7.50"))
SLOW_PRICING = (Decimal("8"), Decimal("40"))
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")


class Notice(BaseModel):
    summary: str
    affected_lines: list[PathLine]
    affected_stations: list[PathStation]


class Usage(BaseModel):
    model: str
    input_tokens: int
    output_tokens: int

    def cost(self, rates: tuple[Decimal, Decimal]) -> Decimal:
        return (
            self.input_tokens * rates[0] + self.output_tokens * rates[1]
        ) / 1_000_000


@cache
def vertex() -> genai.Client:
    return genai.Client(
        vertexai=True,
        project=os.getenv("PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT"),
        location=os.getenv("VERTEX_LOCATION", "global"),
        http_options=types.HttpOptions(api_version="v1", timeout=45000),
    )


@cache
def openai_client() -> OpenAI:
    return OpenAI(timeout=60, max_retries=1)


T = TypeVar("T", bound=BaseModel)


def structured_openai(
    model: str,
    instructions: str,
    text: str,
    schema: type[T],
    effort: Literal["low", "medium"] = "medium",
) -> tuple[T, Usage]:
    response = openai_client().responses.parse(
        model=model,
        instructions=instructions,
        input=text,
        text_format=schema,
        reasoning={"effort": effort},
        store=False,
    )
    if (
        response.output_parsed is None
        or response.usage is None
        or response.status != "completed"
    ):
        raise ValueError("Incomplete structured response")
    return response.output_parsed, Usage(
        model=model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


def generate(speed: LlmType, prompt: str, text: str) -> tuple[Notice, Usage]:
    if speed is LlmType.SLOW:
        result, usage = structured_openai(SLOW_MODEL_NAME, prompt, text, Notice)
    else:
        # Concurrent cold starts may create a second client before @cache fills.
        # Keep this owner alive until its HTTP request finishes.
        client = vertex()
        response = client.models.generate_content(
            model=FAST_MODEL_NAME,
            contents=text,
            config=types.GenerateContentConfig(
                system_instruction=prompt,
                response_mime_type="application/json",
                response_schema=Notice,
                # This SDK version predates the thinking_level field.
                http_options=types.HttpOptions(
                    extra_body={
                        "generationConfig": {
                            "thinkingConfig": {"thinkingLevel": "MINIMAL"}
                        }
                    }
                ),
            ),
        )
        meta = response.usage_metadata
        if (
            not response.text
            or not meta
            or not meta.total_token_count
            or not meta.prompt_token_count
        ):
            raise ValueError("Incomplete Vertex response")
        result = Notice.model_validate_json(response.text)
        usage = Usage(
            model=FAST_MODEL_NAME,
            input_tokens=meta.prompt_token_count,
            output_tokens=meta.total_token_count - meta.prompt_token_count,
        )
    if not result.summary.strip():
        raise ValueError("Empty summary")
    return result, usage
