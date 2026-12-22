"""Locale loader, LCID mapping, and RTL flag tests."""

from __future__ import annotations

from solidsheets.locales import (
    available_tags,
    is_rtl,
    language_names,
    lcid_for,
    load_locale,
    tag_for_lcid,
)

REQUIRED_KEYS = {
    "new",
    "open",
    "save",
    "save_as",
    "clear_contents",
    "print_preview",
    "undo",
    "redo",
    "help",
    "about",
    "exit",
}


def test_all_locales_load() -> None:
    tags = available_tags()
    assert "en" in tags
    assert len(tags) == 15
    for tag in tags:
        table = load_locale(tag)
        assert table, f"{tag} is empty"


def test_required_keys_present_everywhere() -> None:
    for tag in available_tags():
        table = load_locale(tag)
        assert not (REQUIRED_KEYS - set(table)), f"Missing keys in {tag}"


def test_language_names_and_lcid_bidirectional() -> None:
    names = language_names()
    for tag in available_tags():
        assert tag in names
        assert tag_for_lcid(lcid_for(tag)) == tag
    assert tag_for_lcid("99999") == "en"


def test_rtl_locales() -> None:
    assert is_rtl("ar") is True
    assert is_rtl("he") is True
    assert is_rtl("en") is False
    assert is_rtl("tr") is False
