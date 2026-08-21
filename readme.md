# Attribute Nuker Plus

**Version:** 1.2.0  
**Author:** Ed Johnson (Making With An EdJ)

**A companion cleanup and debugging tool for Fusion add-ins that store their state in Attributes.**

<img src="AttributesNuker2.png" width="50%" alt="AttributeNuker Logo">

## Introduction: The "Why" and "What"

A handful of my own add-ins — **LiveConfig**, **Changelog Sidecar**, **LiveUtilities**, **FingerJointsLive**, and **GridfinityGeneratorPlus** — keep their persistent state as Fusion Document/Custom Attributes attached to the design, often as JSON blobs. Fusion has no native UI for viewing or managing those Attributes, so when I needed to clear out a stale saved config, remove one bad snapshot, or just see what an add-in had actually written into a file, there was no way to do it short of hand-editing the design's internals.

**Attribute Nuker Plus** is the tool I built to fix that. It scans the active design, lists every Attribute in a table, and lets you selectively delete them — including individual keys or list items *inside* a JSON attribute, without touching the rest of it. Editing came later, mainly so I could fix a typo or clarify a value in place instead of deleting an entry and losing it.

* **Total Transparency:** Scans the entire active design to find *every* attribute.
* **Surgical Precision:** View attributes in a table and select exactly which ones to delete.
* **JSON X-Ray:** Detects when an attribute's value is JSON (the storage format used by LiveConfig, Changelog Sidecar, and the rest) and lets you expand it to delete *individual keys* or *list items* without destroying the entire attribute.
* **In-Place Editing:** Don't need to delete a value — just fix it. Check **Edit** instead of **Nuke** to open a resizable, multi-line text box for that attribute (or a single JSON key/list item) and edit it directly. JSON edits are validated before they're saved, so a typo in the edit can't silently corrupt the attribute.
* **Developer Companion:** Built specifically for debugging and cleaning up the JSON-blob-heavy state used by *LiveConfig* and *Changelog Sidecar*, letting you reset one specific value without wiping out everything else those add-ins have saved.

## Installation

Unlike *LiveUtilities* (which is an Add-In), **Attribute Nuker Plus** is a **Script**. This means it only runs when you tell it to and doesn't run in the background.

### Manual Installation Options

This script requires a quick manual installation. You can choose to install it in Fusion's default directory or a custom folder of your choice.

#### Option 1: Install in the Default Fusion Directory
1. **Download:** Download the source code as a ZIP file and extract the `AttributeNukerPlus-main` folder. Rename the folder to `AttributeNukerPlus` (remove the `-main` suffix) — Fusion requires the folder name to match the script name exactly, so it won't run correctly if you skip this step.
Download the zip file using the green `Code` button above or simply click this link: [AttributeNukerPlus Main Branch](https://github.com/edjohnson100/AttributeNukerPlus/archive/refs/heads/main.zip)
*(Alternatively, grab the `AttributeNukerPlus-vX.Y.Z.zip` asset from the [latest Release](https://github.com/edjohnson100/AttributeNukerPlus/releases/latest) — its folder is already named `AttributeNukerPlus`, so you can skip the rename step.)*
2. **Move the Folder:** Move the entire `AttributeNukerPlus` folder into your native Fusion Scripts directory:
   * **Windows:** `%appdata%\Autodesk\Autodesk Fusion 360\API\Scripts`
     * *Note: This path is hidden by default in Windows. Copy and paste the entire path above into the File Explorer address bar to navigate there directly, bypassing the need to toggle hidden files/folders on.*
   * **Mac:** `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/Scripts`
     * *Note: `~/Library` is hidden by default on macOS as well. In Finder, press `Cmd+Shift+G` (Go to Folder), paste the path above, and press Enter to navigate there directly. (Unverified on an actual Mac as of this writing — please confirm and adjust this note if it's not accurate.)*
3. **Open Fusion:** Press `Shift + S` to open the **Scripts and Add-Ins** dialog.
4. **Run the Script:** Make sure the **Scripts** filter checkbox is checked. You should see **AttributeNukerPlus** in the list of scripts. Click the **Run** icon to execute the script.

#### Option 2: Install in a Custom Directory
1. **Download:** Download the source code as a ZIP file and extract the `AttributeNukerPlus-main` folder. Rename the folder to `AttributeNukerPlus` (remove the `-main` suffix) — Fusion requires the folder name to match the script name exactly, so it won't run correctly if you skip this step.
Download the zip file using the green `Code` button above or simply click this link: [AttributeNukerPlus Main Branch](https://github.com/edjohnson100/AttributeNukerPlus/archive/refs/heads/main.zip)
*(Alternatively, grab the `AttributeNukerPlus-vX.Y.Z.zip` asset from the [latest Release](https://github.com/edjohnson100/AttributeNukerPlus/releases/latest) — its folder is already named `AttributeNukerPlus`, so you can skip the rename step.)*
2. **Organize:** Create a dedicated folder on your computer for your Fusion tools (e.g., `Documents\Fusion_Tools`) and move the `AttributeNukerPlus` folder inside it.
3. **Open Fusion:** Press `Shift + S` to open the **Scripts and Add-Ins** dialog.
4. **Add the Script:** Click the grey **"+"** icon next to the search box at the top of the dialog and select **Script or add-in from device**.
5. **Locate:** Navigate to your custom folder, select the `AttributeNukerPlus` folder, and click **Select Folder**.
6. **Run the Script:** Make sure the **Scripts** filter checkbox is checked. You should see **AttributeNukerPlus** in the list of scripts. Click the **Run** icon to execute the script.

## Using Attribute Nuker Plus

### The Nuke Dashboard

When you run the script, a modal dialog appears listing every attribute found in the design.

* **The List:** Attributes are listed with their Group, Name, Value, and the Parent Object they are attached to.
* **Smart Truncation:** Long text values are shortened for readability, but hovering over any value reveals the full, word-wrapped text in a tooltip.
* **Nuke / Edit Columns:** Every row has two checkboxes — **Nuke** and **Edit** — and they're mutually exclusive; checking one automatically unchecks the other on that row.
* **The Dashboard Loops:** Clicking **OK** processes every row you checked, then automatically reopens the dashboard so you can keep working through your attribute list without re-running the script. It only exits for good when you close the dialog without clicking OK.

### JSON X-Ray (The "Killer" Feature)

If the script detects that an attribute contains a valid JSON string (Dictionary or List):

1. **Expansion:** It automatically creates "Child Rows" underneath the main attribute.
   * **Dictionaries:** Shows every Key/Value pair.
   * **Lists:** Shows every Item by index.
2. **Selective Nuking:**
   * **Nuke the Root:** Check the main "Container" row to delete the attribute entirely.
   * **Nuke a Key:** Check a specific child row (e.g., `timestamp` or `settings_backup`) to remove *just that piece of data* while keeping the rest of the attribute intact.

This is critical for tools like the **LiveUtilities Config tab**, where you might want to delete a single "Snapshot" from the JSON storage without wiping out all your other saved configurations.

### Edit Attributes In Place

Sometimes you don't want to delete a value — you just want to fix it. Check **Edit** instead of **Nuke** on any row (a root attribute, a JSON key, or a JSON list item) and click **OK**:

* A resizable, multi-line text box opens for that value — real multi-line editing, not a single-line prompt.
* If the original value was JSON (a dict or list), your edited text is validated as JSON before it's saved. An invalid edit is rejected with a message pointing at roughly where the parser choked, instead of silently corrupting the attribute.
* Marked multiple rows for editing? They're stepped through one at a time, each in its own dialog, until the queue is empty — then the dashboard reopens automatically.

## Tech Stack

For the fellow coders and makers out there, here is how Attribute Nuker Plus was built:

* **Language:** Python (Fusion API)
* **Interface:** Native Fusion Command Inputs (`TableCommandInput`, `TextBoxCommandInput`) — no HTML/JS palette.
* **Logic:** Recursive JSON parsing to handle both Dictionaries (`{}`) and Lists (`[]`) with safe index management (deleting from bottom-up to preserve indices).
* **Editing:** Multi-line `TextBoxCommandInput` dialogs, chained one after another for multi-row edits, with edited JSON values validated against `json.loads()` before they're written back.
* **Lifecycle:** Uses `adsk.autoTerminate(False)` to maintain a persistent, looping dialog window despite being a single-run script.

## Acknowledgements & Credits

* **Developer:** Ed Johnson ([Making With An EdJ](https://www.youtube.com/@makingwithanedj))
* **AI Assistance:** Co-authored with Google's Gemini 3.1 Pro model.
* **Lucy (The Cavachon Puppy):**
  ***Chief Wellness Officer & Director of Mandatory Breaks***
  * Still preventing Repetitive Strain Injury one fetch session at a time.
* **License:** Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License.

---

## Support the Maker (and Lucy!)

I develop these tools to improve my own parametric workflows and love sharing them with the community. If you find Attribute Nuker Plus useful and want to say thanks, feel free to **[buy Lucy a dog treat on Ko-fi](https://ko-fi.com/makingwithanedj)**! This is completely optional and supports my Chief Wellness Officer in maintaining mandatory play breaks. Your appreciation and feedback are more than enough.

***

*Happy Making!*
*— EdJ*