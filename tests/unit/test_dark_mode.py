"""What the mail apps that change the colors by themselves do to the emails."""

import re

import pytest

from src.config.env import Config
from src.config.palette import VISIBLE, Palette, contrast, mix
from src.services.writer import write
from tests.unit.test_languages import PROJECT, request


@pytest.fixture
def html(monkeypatch):
    monkeypatch.setattr(Config.MAIL, "FROM", "no-reply@example.com")
    return write(PROJECT, request()).get_body(("html",)).get_content()


def styles(html):
    return re.findall(r"<style>(.*?)</style>", html, re.S)


def test_outlook_has_every_dark_color(html):
    media, outlook = styles(html)
    # Alone, as a mail app that doesn't know it leaves out the whole block
    assert "data-ogs" not in media and "@media" not in outlook
    rules = re.findall(
        r"\.(\w+) \{(.*?)\}", media.split("prefers-color-scheme")[1], re.S
    )
    assert len(rules) == 7
    for name, body in rules:
        for kind, color in re.findall(r"([\w-]*color): (#\w+)", body):
            mark = "data-ogsc" if kind == "color" else "data-ogsb"
            found = re.search(
                rf"\[{mark}\] \.{name}[^{{]*\{{\s*{kind}: {color} !important", outlook
            )
            assert found, (name, kind)


def test_what_is_only_seen_by_its_color_also_has_a_border(html):
    """Outlook changes the backgrounds, and leaves the borders as they are."""
    parts = re.findall(r'<(?:td|a)\s+class="accent"(.*?)>', html, re.S)
    filled = [part for part in parts if "border" in part and "solid" in part]
    # The logo, the bar and the button. The cell of the button is under it
    assert len(filled) == 3 and len(parts) == 4


@pytest.mark.parametrize("accent", ["#1f5fae", "#000000", "#0f3d2e", "#ffd400"])
def test_a_button_is_seen_in_the_dark(accent):
    dark = mix(Palette(accent=accent))["dark"]
    assert contrast(dark["accent"], dark["surface"]) >= VISIBLE
    assert contrast(dark["accent"], dark["on_accent"]) >= 4.5


def test_the_dark_accent_that_a_project_chose_stays():
    colors = mix(Palette(accent="#1f5fae", dark={"accent": "#223344"}))
    assert colors["dark"]["accent"] == "#223344"
