"""Platform-aware keyboard shortcuts and shortcut reference map."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence


def strip_mnemonic(text: str) -> str:
    """Remove Qt menu `&` mnemonic markers while preserving escaped `&&`."""
    return text.replace("&&", "\x00").replace("&", "").replace("\x00", "&")


def seq(standard_or_str: QKeySequence.StandardKey | str) -> QKeySequence:
    """Resolve a Qt StandardKey or portable shortcut string into a QKeySequence."""
    if isinstance(standard_or_str, QKeySequence.StandardKey):
        return QKeySequence(standard_or_str)
    return QKeySequence(standard_or_str)


SHORTCUT_REFERENCE_GROUPS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "menu_file",
        (
            ("Ctrl+N", "new"),
            ("Ctrl+O", "open"),
            ("Ctrl+S", "save"),
            ("Ctrl+Shift+S", "save_as"),
            ("Ctrl+P", "print_preview"),
            ("Ctrl+Q", "exit"),
        ),
    ),
    (
        "menu_edit",
        (
            ("Ctrl+Z", "undo"),
            ("Ctrl+Y", "redo"),
            ("Ctrl+X", "cut"),
            ("Ctrl+C", "copy"),
            ("Ctrl+V", "paste"),
            ("Ctrl+Shift+V", "paste_values"),
            ("Ctrl+D", "fill_down"),
            ("Ctrl+R", "fill_right"),
            ("Ctrl+A", "select_all"),
            ("Ctrl+F", "find"),
            ("Ctrl+H", "replace"),
            ("Ctrl+G", "goto_cell"),
            ("Delete", "clear_contents"),
        ),
    ),
        (
            "menu_view",
            (
                ("Ctrl+Alt+D", "darklight"),
                ("Ctrl+=", "zoom_in"),
                ("Ctrl+-", "zoom_out"),
            ),
        ),
    (
        "menu_format",
        (
            ("Ctrl+B", "fmt_bold"),
            ("Ctrl+I", "fmt_italic"),
            ("Ctrl+U", "fmt_underline"),
        ),
    ),
        (
            "menu_insert",
            (
                ("Ctrl+Shift+I", "add_row"),
                ("Ctrl+Shift+Backspace", "delete_row"),
            ),
        ),
    (
        "menu_tools",
        (
            ("Ctrl+Shift+P", "command_palette"),
            ("Ctrl+Alt+S", "stats_action"),
            ("Ctrl+,", "settings_title"),
            ("F9", "recalculate_now"),
            ("F2", "edit_cell"),
            ("F4", "toggle_abs_ref"),
            ("Alt+Enter", "insert_newline"),
            ("Ctrl+Home", "nav_first_cell"),
            ("Ctrl+End", "nav_used_end"),
            ("F1", "shortcut_reference"),
            ("Shift+F1", "help"),
        ),
    ),
)
