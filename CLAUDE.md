# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Attribute Nuker Plus** is a single-file Fusion Python **Script** (not an Add-In — no persistent background process, no palette) that scans the active design for every Fusion Document/Custom Attribute, shows them in a table, and lets the user delete ("Nuke") or edit individual attributes, JSON dict keys, or JSON list items. It's a developer/power-user cleanup tool, and the companion debugging tool for the LiveUtilities fleet of add-ins (most of which store their persistent state as JSON-blob Attributes).

There is no build step and no other source files — `AttributeNukerPlus.py` is the entire tool. Edit it directly and re-run the script from Fusion's Scripts and Add-Ins dialog (Shift+S → Scripts tab → Run) to pick up changes.

## Architecture

Everything lives in `AttributeNukerPlus.py`. It's built entirely out of Fusion's native `CommandInputs` dialogs (`TableCommandInput`, `BoolValueInput` checkboxes, editable `TextBoxCommandInput`) — no HTML/JS palette, unlike the rest of the LiveUtilities fleet.

### The main dialog (`show_main_dialog` / `CommandCreatedHandler`)
- Scans `design.findAttributes('', '')`, tries `json.loads()` on every attribute's value, and builds one `RowItem` per attribute (`is_root=True`) plus one child `RowItem` per JSON dict key / list item if the value parsed as a container.
- Renders as a `TableCommandInput` with a hand-built header row (row 0; the Fusion API has no native column-header support) and one data row per `RowItem` (offset by 1). Each row has two checkboxes — **Nuke** and **Edit** — kept mutually exclusive by `InputChangedHandler` (checking one unchecks the other on that row).
- Long values get a word-wrapped tooltip (`wrap_tooltip_text`, ~55 chars/line) since Fusion table cells truncate to one line.

### OK is clicked → `CommandExecuteHandler`
Splits checked rows into two buckets: `nuke_operations` (root-attribute deletes and JSON key/item deletes, keyed by `attr_id` since `Attribute` objects aren't hashable) and `edit_targets` (a plain list of `RowItem`s). Nukes run immediately after one Yes/No confirmation `messageBox`. Edits are handed to `launch_next_edit()`.

### The chained edit dialogs (`launch_next_edit` and the `Edit*Handler` classes)
Editing needs a **real multi-line text box**, which only exists on a `TextBoxCommandInput` inside its own command dialog — `ui.inputBox()` is single-line only. Since a Fusion command dialog is event-driven, not a blocking call, "loop through every checked row" is implemented as a chain: each edit dialog's `destroy` event (fires on both OK *and* Cancel) calls `launch_next_edit()` again, which pops the next `RowItem` off `edit_queue` and shows a fresh dialog, until the queue is empty — then it shows a summary and calls `show_main_dialog()` to loop back to the top-level dialog. The `main_dialog_executed` / `edits_in_progress` globals tell `CommandDestroyHandler` (the *main* dialog's destroy handler) whether to reopen the main dialog itself or let the script terminate (only when the main dialog was cancelled with nothing queued).

**Two gotchas that bit real usage — don't reintroduce them:**
- **Never delete+recreate a command definition from inside that same definition's own instance's `destroy` handler.** `launch_next_edit()` alternates between two command IDs (`_EDIT_CMD_IDS`, toggled by `_edit_cmd_toggle`) for exactly this reason — deleting `'AttributeEditCmd'` while its own instance was still tearing down silently broke the chain after the first edit (no exception, the next dialog just never appeared). `show_main_dialog()` doesn't need this trick since it always deletes/recreates a *different* definition (`'AttributeNukerCmd'`) than whichever edit command is currently destroying.
- **Don't show a `ui.messageBox()` synchronously from inside a command's `execute` handler.** The "not valid JSON" validation error is deferred into the `pending_edit_error` global and shown by `launch_next_edit()` after the dialog has fully destroyed itself — the same safe point where the "Operation Complete" summary is already shown — not from inside `EditCommandExecuteHandler` itself.

### JSON round-tripping (`to_edit_text` / `parse_edit_text` / `describe_json_error`)
A dict/list *value* (e.g. one list-item entry in a JSON array of objects) is rendered for editing via `json.dumps(value, indent=2)`, never Python's `str()`/repr — repr uses single quotes, which silently fails `json.loads()` on save and previously corrupted real data (see `Archive/!Dev_Notes.md`). `parse_edit_text()` requires the edited text to still parse as JSON when the *original* value was a dict/list, and raises rather than silently falling back to storing the edited text as a plain string — the caller (`EditCommandExecuteHandler`) catches that and rejects the save, showing `describe_json_error()`'s message (which locates a snippet of the input text around the parser's failure point) instead of writing corrupt data. Root-level (whole-attribute) edits get the same validate-before-save treatment when the original attribute value was JSON.

## Key Constraints

- This is a **Script**, not an Add-In — it has no `stop(context)`, installs to Fusion's `Scripts` folder (not `Addins`), and relies on `adsk.autoTerminate(False)` plus explicit `adsk.terminate()` calls to keep running across the dialog-reopen loop instead of exiting after a single `run()`.
- `attr.value` is always a plain string on Fusion's side — every read that expects JSON goes through `json.loads()` inside a `try/except`, since plenty of attributes (this tool's whole reason to exist) are arbitrary non-JSON text from other add-ins.
- List-index deletes in `CommandExecuteHandler` must pop from **largest index to smallest** or an earlier delete shifts later indices out from under a later delete — see the comment at the sort call.

## Distribution

Zip-based GitHub Releases (`git archive` a tagged commit into an `AttributeNukerPlus/` top-level folder — see `Archive/!Release_Notes.md` for the exact command and why `--prefix` matters).
