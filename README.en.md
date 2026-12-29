# Input Gestures

[النسخة العربية](README.md)

One program for Ubuntu and Linux: it shows your installed applications, the system's shortcuts, Orca's shortcuts and system actions, and lets you change them all from one place. The interface is Arabic, right to left, and works with the Orca screen reader.

**Version 1.0.9** — tested on Ubuntu 26.04 (Orca 50 and 51).

## Sections of the program

| Number | Section | Contents |
| --- | --- | --- |
| 1 | Manually installed applications | Applications that have a `.desktop` file and are not part of the system core packages |
| 2 | System programs | Every installed system package (apt, snap and flatpak) |
| 3 | Manually defined shortcuts | Custom shortcuts, and every shortcut the user has changed |
| 4 | System shortcuts | Everything on the system that has a shortcut, including the default ones |
| 5 | System actions | System actions that have a shortcut: sound, screen lock, input language, terminal, windows, workspaces, screenshots, power |
| 6 | Orca shortcuts | Every Orca shortcut: the defaults from Orca's files and the changed ones from dconf (the changed one wins), with the state of each shortcut |
| 7 | Conflicts | Repeated key combinations, and which items share them |

Every section has a heading Orca can read and an "X of Y" counter. When the program opens, focus starts on the first section.

## Navigation

- **Tab / Shift+Tab**: between the sections, then the buttons, then the search box.
- **Arrow keys**: inside the section that has focus.
- **Typing letters**: type one or more letters inside a list to jump to the first item whose name starts with them, in Arabic or English. Consecutive text is collected within one second, diacritics are ignored, the letter forms أ إ آ are unified to ا, ة to ه and ى to ي, and a word is also matched without the definite article "ال".
- **1 2 3 4 5 6 7** (or the Arabic digits ١ ٢ ٣ ٤ ٥ ٦ ٧): jump directly to the matching section; each number opens a separate section.
- The digits do not affect the search box: while focus is inside the search box, the digit is typed into the search and no jump happens.

## Buttons

- **Add shortcut**: enabled only when the selected item has no shortcut.
- **Change shortcut** and **Remove shortcut**: act on the selected item after a confirmation.
- **Details**: all information about the item in a readable message window.
- **Undo**: restores the last operation as one unit, including an addition or a full removal.
- **Refresh**: re-reads the applications and the shortcuts.

## Recording a shortcut

- A "key recording box" appears, and the recorded combination is announced before saving.
- **Enter** saves, **Esc** cancels.
- If the combination is used by any source, the program refuses to save and shows: "The shortcut … is used in: … — choose another. A free suggestion: …", then returns to the recording box with the suggestion ready.

## Where it reads from and writes to

| Source | Schema or location |
| --- | --- |
| Windows and desktop | `org.gnome.desktop.wm.keybindings` |
| GNOME Shell | `org.gnome.shell.keybindings` |
| Media and system keys | `org.gnome.settings-daemon.plugins.media-keys` |
| Custom shortcuts | `…media-keys custom-keybindings` and `…custom-keybinding` |
| Window manager | `org.gnome.mutter.keybindings` and `org.gnome.mutter.wayland.keybindings` |
| GNOME Terminal | `org.gnome.Terminal.Legacy.Keybindings` |
| GNOME extensions | Any `org.gnome.shell.extensions.*` schema that contains shortcut keys |
| Orca — changed | `org.gnome.Orca.Keybindings` at the path `/org/gnome/orca/default/keybindings/` |
| Orca — default | Every Python file inside the installed Orca package (`/usr/lib/python3/dist-packages/orca` or any path in `sys.path`): in Orca 50 the commands are defined inside files such as `flat_review_presenter.py` and `command_manager.py`, and in Orca 51 inside `*_command_definitions.py` files. The masks are read from `keybindings.py` and the names from `cmdnames.py`, and dconf overrides the default |
| Orca extensions | `~/.local/share/orca/extensions/` (display only; the shortcut is defined inside the extension's code) |
| Application files | `~/.local/share/applications`, `/usr/share/applications`, `/usr/local/share/applications`, the `XDG_DATA_DIRS` folders, the user and system flatpak exports, `snapd/desktop/applications`, `/opt/*/share/applications`, and `~/Desktop` |

Changing, removing and adding all happen in the original source itself (gsettings or dconf), not in an internal copy.

## Export and import

- **Export** (Ctrl+S): opens a normal save window and produces a clear `.json` file containing `kind`, `file_version`, `app_version`, `exported_at` and `count`, then the list of shortcuts, each with its `source`, `schema`, `key`, `title` and `accel`, and for custom shortcuts also the name and the command.
- **Import** (Ctrl+O): opens a file picker, checks the file's format, fingerprint and version, then shows a summary: how many shortcuts it holds and how many conflict with your current shortcuts, and asks: **Merge**, **Replace all** or **Cancel**.
  - **Merge**: applies what is in the file and leaves the rest of your shortcuts as they are.
  - **Replace all**: applies the file and removes the editable shortcuts that are not in it.
  - A backup is taken automatically before the import, and the whole import is recorded as one operation, so the **Undo** button reverses it completely.
  - Any conflict the import produces appears in the "Conflicts" section.

## Backup and undo

- Before any change a full snapshot is saved in `~/.local/share/input-gestures/backups/`.
- Every change is recorded in `~/.local/share/input-gestures/journal.jsonl`.
- The **Undo** button restores the last operation as one unit.

## Installation

**The easiest way — one command, without administrator rights:**

```bash
mkdir -p ~/input-gestures && cd ~/input-gestures && curl -sLO https://github.com/khaledalsharqaawy/input-gestures/releases/latest/download/input-gestures.zip && unzip -q -o input-gestures.zip && bash input-gestures-1.0.9/install.sh
```

It installs the program into your own account under `~/.local`, and it appears in the application menu as **Input Gestures**.
You run it from the terminal with: `~/.local/bin/input-gestures`

**Or with the deb package, for all users:**

```bash
cd ~/Downloads && curl -sLO https://github.com/khaledalsharqaawy/input-gestures/releases/latest/download/input-gestures.deb && sudo apt install ./input-gestures.deb
```

Both the zip and the deb are on the release page: https://github.com/khaledalsharqaawy/input-gestures/releases/latest

The program installs no package while installing or running, runs no service, and needs no internet connection. It relies on `python3`, `python3-gi` and `gir1.2-gtk-3.0`, which are already in Ubuntu.

## Keyboard shortcuts inside the program

| Keys | Function |
| --- | --- |
| Tab / Shift+Tab | Move between the sections, then the buttons, then the search box |
| Arrow keys | Move inside the current section |
| 1 2 3 4 5 6 7 (or ١ ٢ ٣ ٤ ٥ ٦ ٧) | Jump directly to a section |
| Letters | Jump by typing inside the current section |
| Ctrl+E | Change the shortcut of the selected row; if the row has no shortcut, it opens "Add shortcut" for the same command |
| Ctrl+N | Add a shortcut for the selected item |
| Ctrl+D or Ctrl+Delete | Remove the shortcut of the selected row after a confirmation |
| Ctrl+I | Details |
| Ctrl+Z | Undo |
| Ctrl+F | Search |
| Ctrl+S | Export the shortcuts to a JSON file |
| Ctrl+O | Import shortcuts from a JSON file |
| Ctrl+R | Refresh |
| Ctrl+Q | Quit |

## Uninstalling

If you installed with the deb package:

```bash
sudo apt remove input-gestures
```

And if you installed with the first command, without administrator rights:

```bash
rm -rf ~/.local/lib/input-gestures ~/.local/bin/input-gestures ~/.local/share/applications/input-gestures.desktop ~/.local/share/icons/hicolor/scalable/apps/input-gestures.svg ~/.local/share/doc/input-gestures
```

## Notes

- The reading order of a row is the same in every section: the item's name first, then the shortcut or "no shortcut", then the source, type or category.
- The program's own keyboard shortcuts do not work while focus is in the search box, so they never interfere with typing.
- Key combinations are shown in English as GNOME shows them: `Ctrl+Alt+F4`, `Alt+F7`, `Super+Space`, `Orca+KP_Insert`.
- After changing an Orca shortcut, close Orca and open it again so it applies the new shortcut.
- The application list updates by itself when a `.desktop` file is added or removed or the package database changes, and you can refresh manually with the "Refresh" button.
- An application's name appears in Arabic if its `.desktop` file has `Name[ar]` or any Arabic `Name[xx]`.
- Shortcuts that are not in the naming dictionary appear with their English identifier, as Orca shows them.
- Orca commands that have no default shortcut appear in the sixth section as "no shortcut", and you can assign one with the "Change shortcut" button.
- To diagnose the sixth section on any machine: `input-gestures --orca-info` prints the Orca package paths that were checked, the number of Python files read, the number of default commands and how many have a shortcut, the number of dconf changes, and any parsing error.

## License

Free software: you may use it, modify it and distribute it. See the [LICENSE](LICENSE) file.

By Khaled Alsharqaawy.
