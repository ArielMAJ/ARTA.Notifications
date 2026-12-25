import json
from hashlib import sha256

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


def test_a_project_with_the_hash_of_its_key():
    more = {**RIGHT, "id": "more", "api_key_sha256": sha256(b"m" * 32).hexdigest()}
    del more["api_key"]
    app, other = read_projects(json.dumps([RIGHT]), json.dumps([more]))
    assert app.has_key("s" * 32) and other.has_key("m" * 32)
    for wrong in ("", "m" * 31, "s" * 32, more["api_key_sha256"], "é"):
        assert not other.has_key(wrong)
    same_key = {**more, "api_key_sha256": sha256(b"s" * 32).hexdigest()}
    for twice in ({**more, "id": "app"}, same_key):
        with pytest.raises(ValueError, match="same"):
            read_projects(json.dumps([RIGHT]), json.dumps([twice]))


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
        json.dumps([{**RIGHT, "api_key_sha256": "a" * 64}]),
        json.dumps([{**RIGHT, "api_key": None}]),
        json.dumps([{**RIGHT, "api_key": None, "api_key_sha256": "s" * 32}]),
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
