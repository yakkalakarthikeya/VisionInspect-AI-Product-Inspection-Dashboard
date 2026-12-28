import pytest
from inspection.schemas import Analysis, Box, Recognition
from utils.json_parser import ModelOutputError, parse_model_json


def test_fenced_json():
    result = parse_model_json(
        '```json\n{"product_name":"Shoe","category":"Footwear","visible_components":["Sole"],"uncertainty":"One view"}\n```',
        Recognition)
    assert result.product_name == "Shoe"


@pytest.mark.parametrize("text", ["not json", "{}", '{"complete":true,"defects":[]}', "[]"])
def test_invalid_json_or_schema(text):
    with pytest.raises(ModelOutputError):
        parse_model_json(text, Analysis)


def test_empty_findings_and_box_validation():
    assert parse_model_json('{"complete":true,"defects":[],"notes":[]}', Analysis).defects == []
    with pytest.raises(ValueError):
        Box(x1=900, y1=10, x2=100, y2=500)
    with pytest.raises(ValueError):
        Box(x1=0, y1=0, x2=1001, y2=500)
