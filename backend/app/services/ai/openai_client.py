"""Stateless OpenAI Responses transport; M3 still validates every candidate."""

from copy import deepcopy
import json
import math
import os

import httpx

from app.services.ai.gemini_client import GeminiError
from app.services.ai.prompt_templates import SYSTEM_PROMPT

DEFAULT_MODEL = "gpt-6-luna"
ENDPOINT = "https://api.openai.com/v1/responses"
SAFE_ERROR_CODES = {"insufficient_quota", "rate_limit_exceeded", "invalid_api_key",
                    "model_not_found", "permission_denied", "invalid_json_schema"}


def _parse(body):
    if not isinstance(body, dict) or body.get("status") != "completed":
        raise GeminiError("MALFORMED", "OpenAI response was not completed")
    texts = []
    output = body.get("output")
    if not isinstance(output, list):
        raise GeminiError("MALFORMED", "OpenAI output was invalid")
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        contents = item.get("content")
        if not isinstance(contents, list) or any(not isinstance(c, dict) for c in contents):
            raise GeminiError("MALFORMED", "OpenAI message content was invalid")
        for content in contents:
            if content.get("type") == "refusal":
                raise GeminiError("MALFORMED", "OpenAI declined to generate this itinerary")
            if content.get("type") == "output_text" and isinstance(content.get("text"), str):
                texts.append(content["text"])
    if len(texts) != 1:
        raise GeminiError("MALFORMED", "OpenAI did not return exactly one itinerary")
    try:
        def reject_constant(_):
            raise ValueError
        value = json.loads(texts[0], parse_constant=reject_constant)
        if not isinstance(value, dict):
            raise ValueError
    except (ValueError, TypeError):
        raise GeminiError("MALFORMED", "OpenAI itinerary was not a valid JSON object") from None
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def request_text(prompt, schema, *, api_key=None, model=None, timeout_s=None,
                 max_retries=None, client=None, sleep=None):
    key = os.getenv("OPENAI_API_KEY") if api_key is None else api_key
    if not isinstance(key, str) or not key.strip():
        raise GeminiError("CONFIG", "OPENAI_API_KEY is not set on the server")
    model = model or os.getenv("OPENAI_MODEL") or DEFAULT_MODEL
    try:
        timeout = float(os.getenv("OPENAI_TIMEOUT_MS") or 120000) / 1000 if timeout_s is None else float(timeout_s)
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        raise GeminiError("CONFIG", "OpenAI timeout must be a positive number") from None
    parameters = deepcopy(schema)
    for name in ("$schema", "title", "description"):
        parameters.pop(name, None)
    payload = {"model": model, "instructions": SYSTEM_PROMPT, "input": prompt, "store": False,
               "text": {"format": {"type": "json_schema", "name": "candidate_plan",
                                    "strict": True, "schema": parameters}}}
    if model.startswith(("gpt-5", "gpt-6")):
        payload["reasoning"] = {"effort": "low"}
    owned = client is None
    client = httpx.Client() if owned else client
    try:
        # No automatic retries: timeouts/429 must not multiply inference calls.
        try:
            response = client.post(ENDPOINT, json=payload, timeout=timeout, follow_redirects=False,
                                   headers={"Authorization": "Bearer " + key.strip()})
        except httpx.TimeoutException:
            raise GeminiError("TIMEOUT", "OpenAI request timed out; it was not retried") from None
        except httpx.HTTPError:
            raise GeminiError("NETWORK", "OpenAI request failed; it was not retried") from None
        if not response.is_success:
            reason = None
            try:
                error = response.json().get("error", {})
                if isinstance(error, dict) and error.get("code") in SAFE_ERROR_CODES:
                    reason = error["code"]
            except (ValueError, AttributeError, TypeError):
                pass
            raise GeminiError("API_ERROR", f"OpenAI returned HTTP {response.status_code}",
                              response.status_code, {"provider": "openai", "reason": reason})
        try:
            body = response.json()
        except ValueError:
            raise GeminiError("MALFORMED", "OpenAI returned invalid JSON") from None
        return _parse(body)
    finally:
        if owned:
            client.close()
