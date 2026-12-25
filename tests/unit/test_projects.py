import json

import pytest

from src.config.projects import read_projects

RIGHT = {
    "id": "app",
    "api_key": "s" * 32,
    "name": "App",
    "origins": ["https://App.example.com/"],
}


def test_reads_projects():
    [project] = read_projects(json.dumps([RIGHT]))
    assert project.origins == ["https://app.example.com"]
    assert read_projects("") == []


def test_the_palette_wins_over_the_color():
    palette = {"accent": "#0f766e"}
    text = json.dumps([{**RIGHT, "color": "#aa0000", "palette": palette}])
    [project] = read_projects(text)
    assert project.colors()["light"]["accent"] == "#0f766e"
    [project] = read_projects(json.dumps([{**RIGHT, "color": "#aa0000"}]))
    assert project.colors()["light"]["accent"] == "#aa0000"


@pytest.mark.parametrize(
    "text",
    [
        "s" * 32,
        json.dumps([RIGHT, RIGHT]),
        json.dumps([{**RIGHT, "api_key": "sss"}]),
        json.dumps([{**RIGHT, "origins": []}]),
        json.dumps([{**RIGHT, "origins": ["https://app.example.com/path"]}]),
        json.dumps([{**RIGHT, "color": "red; background: url(x)"}]),
        json.dumps([{**RIGHT, "palette": {"accent": "red"}}]),
        json.dumps([{**RIGHT, "palette": {"text": "#ffffff"}}]),
    ],
)
def test_wrong_projects_are_refused_without_showing_keys(text):
    with pytest.raises(ValueError) as error:
        read_projects(text)
    assert "sss" not in str(error.value)
