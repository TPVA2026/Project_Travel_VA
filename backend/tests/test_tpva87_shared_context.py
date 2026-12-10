import copy
import json
from unittest.mock import Mock

from app.services.ai import itinerary_generator as generator
from test_ai import dataset, request, plan


def test_reuse_prepared_context(monkeypatch):
    data = copy.deepcopy(dataset)
    req = copy.deepcopy(request)

    context = generator.prepare_generation_context(req, data)

    build = Mock(
        wraps=generator.prepare_generation_context
    )

    monkeypatch.setattr(
        generator, "prepare_generation_context", build
    )

    ai = Mock(return_value=json.dumps(plan))
    monkeypatch.setattr(generator, "request_text", ai)

    for _ in range(3):
        result = generator.generate_candidate(
            req,
            data,
            prepared_context=context,
        )

        assert generator.validate_schema(result) == []

    assert build.call_count == 0
    assert ai.call_count == 3


def test_prepared_context_remains_unchanged(monkeypatch):
    data = copy.deepcopy(dataset)
    req = copy.deepcopy(request)

    context = generator.prepare_generation_context(req, data)
    original = copy.deepcopy(context)

    monkeypatch.setattr(
        generator,
        "request_text",
        Mock(return_value=json.dumps(plan)),
    )

    generator.generate_candidate(
        req,
        data,
        prepared_context=context,
    )

    assert context == original
