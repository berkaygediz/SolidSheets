# SolidSheets - Meshranium Bridge

Meshranium runs an optional background pipe listener (`\\.\pipe\meshranium.solidsheets` on Windows, `/tmp/solidsheets.sock` on Unix).

## Settings

Meshranium is off by default. Enable Meshranium or view transfer history in **Settings > Meshranium** (`meshraniumEnabled` in `QSettings`). Health probes return `demo: false`.

## Protocol (v1)

Frames carry a 4-byte little-endian `u32` length prefix followed by UTF-8 JSON (max 8 MiB):

| Action | Sender | Behavior |
| --- | --- | --- |
| `ping`, `hello`, `capabilities` | any | Check liveness and capabilities |
| `import_table` | uKick | Write headers and rows into the active sheet |
| `export_wordlists` | uSozluk | Write word lists into the active sheet |
| `import_moderation_log` | LocalModeration for Lemmy | Write moderation records in 6 columns |

Incoming tables apply as one undoable `SetCells` command, size columns between 90 and 320 px, and update the bottom status bar.

### `import_moderation_log` Columns

| Column | Content |
| --- | --- |
| Target | Post title or target user name |
| Action | Action label |
| Moderator | Moderator name |
| Reason | Reason text (empty if omitted) |
| Community | Community name |
| Timestamp | Local `YYYY-MM-DD HH:MM` converted from ISO 8601 |
