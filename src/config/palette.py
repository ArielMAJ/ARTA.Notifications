"""The colors of the emails: what a project or a request chose, over good defaults."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]

READABLE = 4.5
"""Smallest contrast between a text and what is behind it (WCAG AA)"""
VISIBLE = 3
"""Smallest contrast between a button and what is behind it (WCAG AA)"""


class Shades(BaseModel):
    """All of them are optional. What is missing comes from the defaults."""

    model_config = ConfigDict(extra="forbid")

    accent: Color | None = None
    """Of the button and the details. The text on it is white or black by itself"""
    background: Color | None = None
    """Behind the card"""
    surface: Color | None = None
    """Of the card"""
    text: Color | None = None
    muted: Color | None = None
    """Of the small text"""


class Palette(Shades):
    dark: Shades | None = None
    """For who uses dark mode. Without it, the default dark colors with the accent"""


DEFAULT_ACCENT = "#1f5fae"
LIGHT = {
    "background": "#eef1f6",
    "surface": "#ffffff",
    "text": "#1b2433",
    "muted": "#576275",
}
DARK = {
    "background": "#10151d",
    "surface": "#1a212c",
    "text": "#e8ecf2",
    "muted": "#a3aebd",
}


def mix(*palettes: Palette | None) -> dict[str, dict[str, str]]:
    """
    The colors of an email in light and dark mode. Later palettes win, one color at a
    time. Fails when a text would be hard to read.
    """
    light, dark = dict(LIGHT), dict(DARK)
    accent, dark_accent = DEFAULT_ACCENT, None
    for palette in filter(None, palettes):
        chosen = palette.model_dump(exclude_none=True)
        chosen_dark = chosen.pop("dark", {})
        accent = chosen.pop("accent", accent)
        dark_accent = chosen_dark.pop("accent", dark_accent)
        light |= chosen
        dark |= chosen_dark
    return {
        "light": _finish(light, accent, "light"),
        "dark": _finish(dark, dark_accent or _lit(accent, dark["surface"]), "dark"),
    }


def _lit(accent: str, surface: str) -> str:
    """The same color, only as much lighter as a button needs to be seen in the dark."""
    lit, step = accent, 0
    while contrast(lit, surface) < VISIBLE and step < 20:
        step += 1
        parts = (int(accent[i : i + 2], 16) for i in (1, 3, 5))
        lit = "#" + "".join(f"{p + (255 - p) * step // 20:02x}" for p in parts)
    return lit


def _finish(shades: dict[str, str], accent: str, mode: str) -> dict[str, str]:
    for front, behind in (
        ("text", "surface"),
        ("text", "background"),
        ("muted", "surface"),
        ("muted", "background"),
    ):
        if contrast(shades[front], shades[behind]) < READABLE:
            raise ValueError(
                f"In {mode} mode, {front} is hard to read over {behind}. "
                f"Their contrast has to be {READABLE} or more"
            )
    on_accent = "#ffffff" if contrast("#ffffff", accent) >= READABLE else "#000000"
    return {**shades, "accent": accent, "on_accent": on_accent}


def contrast(one: str, other: str) -> float:
    """From 1, the same color, to 21, black and white."""
    darker, lighter = sorted((_luminance(one), _luminance(other)))
    return (lighter + 0.05) / (darker + 0.05)


def _luminance(color: str) -> float:
    red, green, blue = (
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue
