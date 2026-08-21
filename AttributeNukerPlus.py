#Author-Ed Johnson - Making With An EdJ
#Description-Search attributes, parse JSON, and selectively nuke keys or whole attributes.

import adsk.core, adsk.fusion, adsk.cam, traceback
import json

# Global list to store our custom "Row Objects" so we track what each table row represents
row_items = []
# Global list to keep handlers alive
_handlers = []

# State for the chained "edit one row at a time" dialog flow
edit_queue = []
edit_stats = {'deleted': 0, 'updated': 0, 'edited': 0}
current_edit_item = None
edits_in_progress = False
# True only while the main dialog's OK (execute) is being processed - tells the
# destroy handler whether to reopen the main dialog or let the script terminate.
main_dialog_executed = False
# A "not valid JSON" message queued up by EditCommandExecuteHandler, shown by
# launch_next_edit() once the failed dialog has fully destroyed itself.
pending_edit_error = None
# The edit dialog alternates between two command definition IDs. Reusing the same ID on
# every edit would mean launch_next_edit() (called from that command's own destroy
# handler) deletes the definition that is still in the middle of tearing itself down -
# which silently breaks the chain. Alternating IDs means the one being recreated is
# never the one currently destroying.
_EDIT_CMD_IDS = ('AttributeEditCmdA', 'AttributeEditCmdB')
_edit_cmd_toggle = 0

def wrap_tooltip_text(text, width=55):
    """Insert line breaks roughly every `width` characters, keeping whole words intact."""
    wrapped_lines = []
    for paragraph in text.split('\n'):
        words = paragraph.split(' ')
        current_line = ''
        for word in words:
            if not current_line:
                current_line = word
            elif len(current_line) + 1 + len(word) <= width:
                current_line += ' ' + word
            else:
                wrapped_lines.append(current_line)
                current_line = word
        wrapped_lines.append(current_line)
    return '\n'.join(wrapped_lines)

def to_edit_text(value):
    """Renders a parsed JSON value as text for display/editing. Dicts and lists are
    rendered as real (double-quoted) JSON so the text round-trips through json.loads -
    Python's str()/repr() would use single quotes, which is not valid JSON."""
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2, ensure_ascii=False)
    return str(value)

def parse_edit_text(original_value, new_text):
    """Parses edited text back for saving. If the original value was a dict/list, the
    edited text must still be valid JSON so the container structure isn't lost - raises
    if not, so the caller can reject the edit instead of silently corrupting it. Scalars
    are kept as plain strings so e.g. a note that happens to look like a number/bool
    isn't silently retyped."""
    if isinstance(original_value, (dict, list)):
        return json.loads(new_text)
    return new_text

def describe_json_error(text, error):
    """Builds a friendlier description of a JSON parse error, including a snippet of the
    offending text centered on where the parser gave up, so the user can spot the typo
    without having to hunt through the whole (possibly long) edited value."""
    pos = getattr(error, 'pos', None)
    if pos is None or pos > len(text):
        return str(error)

    radius = 40
    start = max(0, pos - radius)
    end = min(len(text), pos + radius)

    snippet = (text[start:pos] + ' <-- HERE> ' + text[pos:end]).replace('\n', ' ')
    prefix = '...' if start > 0 else ''
    suffix = '...' if end < len(text) else ''

    line = getattr(error, 'lineno', None)
    col = getattr(error, 'colno', None)
    location = f' (line {line}, column {col})' if line and col else ''

    return f"{getattr(error, 'msg', str(error))}{location}\n\nNear:\n{prefix}{snippet}{suffix}"

class RowItem:
    """Helper class to track what a specific table row points to."""
    def __init__(self, attr_id, attr, is_root=True, key_name=None, value_display=""):
        self.attr_id = attr_id      # Unique integer ID for the attribute (to use as dict key)
        self.attr = attr
        self.is_root = is_root      # True if this row deletes the WHOLE attribute
        self.key_name = key_name    # If not root, this is the specific JSON key (str) or index (int) to delete
        self.value_display = value_display

def show_main_dialog():
    """(Re)creates and shows the main Attribute Nuke Tool dialog."""
    global main_dialog_executed

    app = adsk.core.Application.get()
    ui = app.userInterface

    cmd_def = ui.commandDefinitions.itemById('AttributeNukerCmd')
    if cmd_def:
        cmd_def.deleteMe()

    cmd_def = ui.commandDefinitions.addButtonDefinition(
        'AttributeNukerCmd',
        'Attribute Nuke Tool',
        'Search and delete attributes/keys',
        ''
    )

    on_command_created = CommandCreatedHandler()
    cmd_def.commandCreated.add(on_command_created)
    _handlers.append(on_command_created)

    main_dialog_executed = False
    cmd_def.execute()

def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui  = app.userInterface
        design = app.activeProduct

        if not design:
            ui.messageBox('No active design found.')
            return

        adsk.autoTerminate(False)
        show_main_dialog()

    except:
        if ui:
            ui.messageBox('Failed:\n{}'.format(traceback.format_exc()))

class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self):
        super().__init__()
    
    def notify(self, args):
        try:
            cmd = args.command
            inputs = cmd.commandInputs
            app = adsk.core.Application.get()
            design = app.activeProduct

            on_execute = CommandExecuteHandler()
            cmd.execute.add(on_execute)
            _handlers.append(on_execute)

            on_input_changed = InputChangedHandler()
            cmd.inputChanged.add(on_input_changed)
            _handlers.append(on_input_changed)

            on_destroy = CommandDestroyHandler()
            cmd.destroy.add(on_destroy)
            _handlers.append(on_destroy)
            
            # 1. Search for ALL attributes
            raw_attributes = design.findAttributes('', '')

            global row_items
            row_items = []

            if len(raw_attributes) == 0:
                inputs.addTextBoxCommandInput('noAttrs', '', 'No attributes found.', 2, True)
                return

            # 2. Process Attributes into RowItems (Handling JSON parsing)
            # Enumerate to get a unique integer ID for each attribute
            for attr_id, attr in enumerate(raw_attributes):
                attr_val = str(attr.value)
                is_json_container = False
                json_data = None

                # Try parsing as JSON
                try:
                    parsed = json.loads(attr_val)
                    # Check for Dict OR List
                    if isinstance(parsed, (dict, list)):
                        is_json_container = True
                        json_data = parsed
                except:
                    pass

                # Add the "Root" item (The attribute itself)
                root_display = "{ JSON Container }" if is_json_container else attr_val
                row_items.append(RowItem(attr_id, attr, is_root=True, value_display=root_display))

                # If it was a container, add rows for keys/indices
                if is_json_container:
                    if isinstance(json_data, dict):
                        for key, val in json_data.items():
                            row_items.append(RowItem(attr_id, attr, is_root=False, key_name=key, value_display=to_edit_text(val)))
                    elif isinstance(json_data, list):
                        for i, val in enumerate(json_data):
                            row_items.append(RowItem(attr_id, attr, is_root=False, key_name=i, value_display=to_edit_text(val)))

            # 3. Create Table
            table = inputs.addTableCommandInput('attrTable', 'Attributes', 6, '1:1:2:4:5:2')
            table.maximumVisibleRows = 20
            table.minimumVisibleRows = 5
            table.columnSpacing = 1

            inputs.addTextBoxCommandInput('info', '', f'Found {len(raw_attributes)} attributes. Expanded JSON items are indented. A row may be Nuked or Edited, not both.', 2, True)

            # Header row (row 0)
            headers = ['Nuke', 'Edit', 'Group', 'Name', 'Value', 'Type']
            for col, header_text in enumerate(headers):
                header_input = table.commandInputs.addTextBoxCommandInput(f'header_{col}', '', header_text, 1, True)
                table.addCommandInput(header_input, 0, col)

            # 4. Populate Table from row_items
            for i, item in enumerate(row_items):
                row = i + 1  # offset by 1 for the header row

                # Nuke checkbox
                check_input = table.commandInputs.addBoolValueInput(f'check_{i}', '', True, '', False)
                table.addCommandInput(check_input, row, 0)

                # Edit checkbox
                edit_input = table.commandInputs.addBoolValueInput(f'check2_{i}', '', True, '', False)
                table.addCommandInput(edit_input, row, 1)

                # Group
                group_text = item.attr.groupName if item.is_root else ""
                group_input = table.commandInputs.addStringValueInput(f'group_{i}', '', group_text)
                group_input.isReadOnly = True
                table.addCommandInput(group_input, row, 2)

                # Name (Indented if key/item)
                if item.is_root:
                    name_text = item.attr.name
                else:
                    # Differentiate display for List Items vs Dict Keys
                    if isinstance(item.key_name, int):
                        name_text = f"   ↳ Item [{item.key_name}]"
                    else:
                        name_text = f"   ↳ Key: {item.key_name}"

                name_input = table.commandInputs.addStringValueInput(f'name_{i}', '', name_text)
                name_input.isReadOnly = True
                table.addCommandInput(name_input, row, 3)

                # Value (Cleaned for display)
                raw_val = item.value_display
                flat_val = raw_val.replace('\n', ' ').replace('\r', '')
                if len(flat_val) > 60:
                    flat_val = flat_val[:57] + "..."

                val_input = table.commandInputs.addStringValueInput(f'val_{i}', '', flat_val)
                val_input.isReadOnly = True
                val_input.tooltip = wrap_tooltip_text(raw_val)
                table.addCommandInput(val_input, row, 4)

                # Parent Type (Only show on root to reduce noise)
                parent_type = ""
                if item.is_root:
                    try:
                        if item.attr.parent:
                            parent_type = item.attr.parent.objectType.split('::')[-1]
                    except:
                        pass

                parent_input = table.commandInputs.addStringValueInput(f'parent_{i}', '', parent_type)
                parent_input.isReadOnly = True
                table.addCommandInput(parent_input, row, 5)

        except:
            if app.userInterface:
                app.userInterface.messageBox('Panel Create Failed:\n{}'.format(traceback.format_exc()))

class InputChangedHandler(adsk.core.InputChangedEventHandler):
    """Keeps the Nuke and Edit checkboxes mutually exclusive on each row."""
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            changed = args.input
            cmd_inputs = args.inputs

            if changed.id.startswith('check2_') and changed.value:
                idx = changed.id[len('check2_'):]
                counterpart = cmd_inputs.itemById(f'check_{idx}')
                if counterpart and counterpart.value:
                    counterpart.value = False
            elif changed.id.startswith('check_') and changed.value:
                idx = changed.id[len('check_'):]
                counterpart = cmd_inputs.itemById(f'check2_{idx}')
                if counterpart and counterpart.value:
                    counterpart.value = False
        except:
            pass

class CommandExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()
    
    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            ui = app.userInterface
            inputs = args.command.commandInputs

            global row_items, main_dialog_executed
            main_dialog_executed = True

            # Map attributes to the nuke actions we need to take
            # Use 'attr_id' (int) as the dictionary key since Attributes are not hashable
            nuke_operations = {}
            nuke_row_count = 0
            edit_targets = []

            for i, item in enumerate(row_items):
                check_input = inputs.itemById(f'check_{i}')
                edit_input = inputs.itemById(f'check2_{i}')
                if not check_input or not edit_input: continue

                if check_input.value:
                    nuke_row_count += 1
                    if item.attr_id not in nuke_operations:
                        nuke_operations[item.attr_id] = {'attr': item.attr, 'delete_root': False, 'keys_to_remove': []}
                    if item.is_root:
                        nuke_operations[item.attr_id]['delete_root'] = True
                    else:
                        nuke_operations[item.attr_id]['keys_to_remove'].append(item.key_name)
                elif edit_input.value:
                    edit_targets.append(item)

            deleted_count = 0
            updated_count = 0
            edited_count = 0

            # --- NUKE PHASE (confirm first) ---
            if nuke_row_count > 0:
                confirm = ui.messageBox(
                    f'Are you sure you want to delete {nuke_row_count} selected attribute(s)/key(s)?\nThis cannot be undone.',
                    'Confirm Nuke',
                    adsk.core.MessageBoxButtonTypes.YesNoButtonType,
                    adsk.core.MessageBoxIconTypes.WarningIconType
                )

                if confirm == adsk.core.DialogResults.DialogYes:
                    for op in nuke_operations.values():
                        attr = op['attr']
                        if not attr.isValid: continue

                        if op['delete_root']:
                            # Nuke the whole thing
                            attr.deleteMe()
                            deleted_count += 1
                        elif len(op['keys_to_remove']) > 0:
                            # Partial Nuke: Read, Remove Keys/Items, Save
                            try:
                                current_val = json.loads(attr.value)

                                if isinstance(current_val, dict):
                                    for k in op['keys_to_remove']:
                                        if k in current_val:
                                            del current_val[k]

                                elif isinstance(current_val, list):
                                    # CRITICAL: When deleting from a list by index, we must delete
                                    # from largest index to smallest, otherwise indices shift!
                                    # Filter for ints (just in case) and sort descending
                                    indices_to_pop = sorted([k for k in op['keys_to_remove'] if isinstance(k, int)], reverse=True)

                                    for idx in indices_to_pop:
                                        if 0 <= idx < len(current_val):
                                            current_val.pop(idx)

                                attr.value = json.dumps(current_val)
                                updated_count += 1
                            except Exception as e:
                                print(f"Failed to update attribute: {e}")

            # --- EDIT PHASE (chained dialogs, one row at a time, each with a multi-line text box) ---
            global edit_queue, edit_stats, edits_in_progress
            edit_queue = list(edit_targets)
            edit_stats['deleted'] = deleted_count
            edit_stats['updated'] = updated_count
            edit_stats['edited'] = 0

            if edit_queue:
                edits_in_progress = True
                launch_next_edit()
            else:
                ui.messageBox(f'Operation Complete:\nAttributes Deleted: {deleted_count}\nAttributes Updated (Items/Keys Removed): {updated_count}\nValues Edited: 0')

        except:
            if app.userInterface:
                app.userInterface.messageBox('Execute Failed:\n{}'.format(traceback.format_exc()))

class CommandDestroyHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            # If edit dialogs are queued up, they own the reopen/terminate decision once the chain finishes.
            if edits_in_progress:
                return
            if main_dialog_executed:
                # OK was clicked and processing finished with no edits queued - loop back to the main dialog.
                show_main_dialog()
            else:
                # Dialog was cancelled/closed without OK - end the script.
                adsk.terminate()
        except:
            pass

def launch_next_edit():
    """Pops the next row from edit_queue and shows a multi-line edit dialog for it.
    Chains itself via the edit command's destroy event until the queue is empty."""
    global edit_queue, current_edit_item, edits_in_progress, pending_edit_error, _edit_cmd_toggle

    app = adsk.core.Application.get()
    ui = app.userInterface

    # Show any "not valid JSON" message from the edit dialog that just closed now,
    # rather than from inside its own execute handler.
    if pending_edit_error:
        msg = pending_edit_error
        pending_edit_error = None
        ui.messageBox(msg)

    if not edit_queue:
        edits_in_progress = False
        ui.messageBox(
            f"Operation Complete:\nAttributes Deleted: {edit_stats['deleted']}\n"
            f"Attributes Updated (Items/Keys Removed): {edit_stats['updated']}\n"
            f"Values Edited: {edit_stats['edited']}"
        )
        show_main_dialog()
        return

    current_edit_item = edit_queue.pop(0)

    cmd_id = _EDIT_CMD_IDS[_edit_cmd_toggle % len(_EDIT_CMD_IDS)]
    _edit_cmd_toggle += 1

    cmd_def = ui.commandDefinitions.itemById(cmd_id)
    if cmd_def:
        cmd_def.deleteMe()

    cmd_def = ui.commandDefinitions.addButtonDefinition(
        cmd_id,
        'Edit Attribute Value',
        'Edit the selected value',
        ''
    )

    on_created = EditCommandCreatedHandler()
    cmd_def.commandCreated.add(on_created)
    _handlers.append(on_created)

    cmd_def.execute()

class EditCommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            cmd = args.command
            inputs = cmd.commandInputs

            on_execute = EditCommandExecuteHandler()
            cmd.execute.add(on_execute)
            _handlers.append(on_execute)

            on_destroy = EditCommandDestroyHandler()
            cmd.destroy.add(on_destroy)
            _handlers.append(on_destroy)

            item = current_edit_item
            attr = item.attr

            if item.is_root:
                current_text = str(attr.value) if attr.isValid else ''
                label = f"Editing attribute '{attr.name}' (Group: {attr.groupName})"
            else:
                try:
                    current_container = json.loads(attr.value)
                    if isinstance(item.key_name, int):
                        current_text = to_edit_text(current_container[item.key_name])
                    else:
                        current_text = to_edit_text(current_container.get(item.key_name, ''))
                except Exception:
                    current_text = item.value_display

                if isinstance(item.key_name, int):
                    label = f"Editing '{attr.name}' Item [{item.key_name}]"
                else:
                    label = f"Editing '{attr.name}' Key '{item.key_name}'"

            remaining = len(edit_queue)
            if remaining:
                label += f'  ({remaining} more after this one)'

            inputs.addTextBoxCommandInput('editInfo', '', label, 2, True)

            # isReadOnly=False makes this an editable, resizable multi-line text box.
            # Use the plain `.text` property (not `.formattedText`) so content round-trips
            # literally with no HTML escaping/interpretation.
            text_input = inputs.addTextBoxCommandInput('editText', '', '', 12, False)
            text_input.text = current_text
        except:
            app = adsk.core.Application.get()
            if app.userInterface:
                app.userInterface.messageBox('Edit Dialog Failed:\n{}'.format(traceback.format_exc()))

class EditCommandExecuteHandler(adsk.core.CommandEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            global current_edit_item, edit_stats, pending_edit_error

            inputs = args.command.commandInputs
            text_input = inputs.itemById('editText')
            new_text = text_input.text if text_input else ''

            item = current_edit_item
            attr = item.attr
            if not attr.isValid:
                return

            if item.is_root:
                # If the original value was a JSON container, require the edited text to
                # still be valid JSON - otherwise a typo would silently corrupt it for
                # anything downstream that expects to parse this attribute.
                was_json_container = False
                try:
                    was_json_container = isinstance(json.loads(str(attr.value)), (dict, list))
                except Exception:
                    was_json_container = False

                if was_json_container:
                    try:
                        json.loads(new_text)
                    except Exception as e:
                        # Deferred: shown by launch_next_edit() once this dialog has fully
                        # destroyed itself, rather than as a nested dialog from inside execute.
                        pending_edit_error = f"Not saved - edited value for '{attr.name}' is not valid JSON:\n\n{describe_json_error(new_text, e)}"
                        return

                attr.value = new_text
                edit_stats['edited'] += 1
            else:
                try:
                    current_container = json.loads(attr.value)

                    if isinstance(current_container, dict):
                        original_value = current_container.get(item.key_name)
                    elif isinstance(current_container, list) and 0 <= item.key_name < len(current_container):
                        original_value = current_container[item.key_name]
                    else:
                        original_value = None

                    try:
                        parsed_new = parse_edit_text(original_value, new_text)
                    except Exception as e:
                        pending_edit_error = f"Not saved - edited value for '{attr.name}' is not valid JSON:\n\n{describe_json_error(new_text, e)}"
                        return

                    if isinstance(current_container, dict):
                        current_container[item.key_name] = parsed_new
                    elif isinstance(current_container, list) and 0 <= item.key_name < len(current_container):
                        current_container[item.key_name] = parsed_new

                    attr.value = json.dumps(current_container)
                    edit_stats['edited'] += 1
                except Exception as e:
                    print(f"Failed to update attribute key: {e}")
        except:
            app = adsk.core.Application.get()
            if app.userInterface:
                app.userInterface.messageBox('Edit Execute Failed:\n{}'.format(traceback.format_exc()))

class EditCommandDestroyHandler(adsk.core.CommandEventHandler):
    """Fires whether the edit dialog was accepted (OK) or cancelled - either way, advance the queue."""
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            launch_next_edit()
        except:
            pass