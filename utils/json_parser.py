"""Parse a JSON object without executing model-generated text."""
import json
import re
from typing import TypeVar
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class ModelOutputError(ValueError):
    """A model response could not be parsed or validated."""


def parse_model_json(text: str, schema: type[T]) -> T:
    if not isinstance(text, str) or len(text) > 100_000:
        raise ModelOutputError("Model response is missing or too large")
    cleaned = text.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.S | re.I)
    if fence:
        cleaned = fence.group(1)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # Accept a single valid object surrounded by brief model commentary.
        start = cleaned.find("{")
        try:
            if start < 0:
                raise ValueError("No JSON object")
            data, end = json.JSONDecoder().raw_decode(cleaned, start)
            if "{" in cleaned[end:]:
                raise ValueError("Multiple JSON objects")
        except ValueError as exc:
            raise ModelOutputError(f"Invalid {schema.__name__} response: malformed or incomplete JSON.") from exc
    try:
        return schema.model_validate(data)
    except ValidationError as exc:
        issues = [f"{'.'.join(map(str, e['loc'])) or 'root'} ({e['type']})"
                  for e in exc.errors(include_input=False, include_url=False)[:6]]
        raise ModelOutputError(f"Invalid {schema.__name__} fields: {', '.join(issues)}.") from exc
    except TypeError as exc:
        raise ModelOutputError(f"Invalid {schema.__name__} response type.") from exc
