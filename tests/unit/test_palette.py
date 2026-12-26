import pytest
from pydantic import ValidationError

from src.config.palette import DARK, LIGHT, READABLE, Palette, contrast, mix


def test_the_defaults_are_readable():
    colors = mix()
    assert colors["light"].items() >= LIGHT.items()
    assert colors["dark"].items() >= DARK.items()


def test_later_palettes_win_one_color_at_a_time():
    colors = mix(
        Palette(accent="#aa0000", text="#111111", dark={"muted": "#cccccc"}),
        Palette(accent="#0000aa", dark={"surface": "#000000"}),
    )
    assert colors["light"]["accent"] == "#0000aa"
    # Lighter, or nobody would see it over the black
    assert colors["dark"]["accent"] == "#4c4cc3"
    assert colors["light"]["text"] == "#111111"
    assert (colors["dark"]["muted"], colors["dark"]["surface"]) == (
        "#cccccc",
        "#000000",
    )


def test_dark_mode_can_have_its_own_accent():
    colors = mix(Palette(accent="#0f766e", dark={"accent": "#5eead4"}))
    assert colors["light"]["accent"] == "#0f766e"
    assert colors["dark"]["accent"] == "#5eead4"


@pytest.mark.parametrize("accent", ["#000000", "#ffffff", "#ffd400", "#777777"])
def test_the_text_of_the_button_is_always_readable(accent):
    light = mix(Palette(accent=accent))["light"]
    assert contrast(light["on_accent"], accent) >= READABLE


@pytest.mark.parametrize(
    "palette",
    [
        {"text": "#eeeeee"},
        {"background": "#000000"},
        {"surface": "#777777"},
        {"dark": {"text": "#222222"}},
    ],
)
def test_hidden_text_is_refused(palette):
    with pytest.raises(ValueError, match="hard to read"):
        mix(Palette(**palette))


@pytest.mark.parametrize(
    "palette",
    [
        {"accent": "red"},
        {"accent": "#fff"},
        {"accent": "#ffffff; background: url(x)"},
        {"accent": "#ffffff\n"},
        {"dark": {"accent": "}</style>"}},
        {"dark": {"dark": {}}},
        {"font": "Arial"},
    ],
)
def test_only_colors_are_accepted(palette):
    with pytest.raises(ValidationError):
        Palette(**palette)
