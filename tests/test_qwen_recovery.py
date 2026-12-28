import json
from contextlib import nullcontext
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from config import Settings
from inspection.schemas import Analysis
from models.qwen_inspector import QwenInspector
from utils.json_parser import ModelOutputError, parse_model_json


def test_wrapped_json_is_validated():
    value = parse_model_json('Result follows:\n{"complete":true,"defects":[],"notes":[]}\nDone.', Analysis)
    assert value.complete
    with pytest.raises(ModelOutputError):
        parse_model_json('{"complete":true,"defects":[],"notes":[]} {"complete":false}', Analysis)
    with pytest.raises(ModelOutputError, match="malformed or incomplete JSON"):
        parse_model_json('{"complete":true,', Analysis)
    with pytest.raises(ModelOutputError, match="notes"):
        parse_model_json('{"complete":true,"defects":[]}', Analysis)


def test_generation_retries_invalid_response(monkeypatch):
    monkeypatch.setitem(__import__('sys').modules, 'torch', SimpleNamespace(inference_mode=nullcontext))
    responses = iter(['{"complete":true,', '{"complete":true,"defects":[],"notes":[]}'])
    prompts = []

    class Inputs(dict):
        @property
        def input_ids(self):
            return self['input_ids']

        def to(self, _device):
            return self

    class Processor:
        def apply_chat_template(self, messages, **_kwargs):
            prompts.append(messages[0]['content'][-1]['text'])
            return 'template'

        def __call__(self, **_kwargs):
            return Inputs(input_ids=np.array([[1]]))

        def batch_decode(self, *_args, **_kwargs):
            return [next(responses)]

    model = SimpleNamespace(generate=lambda **_kwargs: np.array([[1, 2]]))
    inspector = QwenInspector(Settings())
    inspector._loaded = SimpleNamespace(model=model, processor=Processor(), input_device='cpu')
    result = inspector._generate([Image.new('RGB', (64, 64))], 'Inspect visible areas.', Analysis)
    assert result.complete
    assert len(prompts) == 2
    assert 'failed validation' in prompts[1]
