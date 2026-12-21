# claude-notebook-theme

Turns Claude Code into a page of a school exercise book: grid or ruled paper, blue ink and a handwriting font.
It is for anyone who spends the day reading a terminal and would like it to look friendlier.

![grid paper](docs/preview.png)

![ruled paper](docs/preview-ruled.png)

It is a Claude Code plugin (a "mod") for **iTerm2 on macOS**. One command switches the window on, one switches it back.

## Requirements

- macOS and [iTerm2](https://iterm2.com)
- Claude Code with plugin mods (tested with 2.1.353)
- [uv](https://docs.astral.sh/uv/) and `python3`

## Install

```sh
claude plugin marketplace add RomanKhripunov/claude-notebook-theme
claude plugin install notebook-theme@claude-notebook-theme
```

Then restart Claude Code (or run `/reload-plugins`).

## Use

| Command | Result |
| --- | --- |
| `/notebook` | grid paper |
| `/notebook ruled` | ruled paper |
| `/notebook ruled 24` | text size, 10 to 40 pt (default 20) |
| `/notebook off` | back to how it was |

Without a size, `/notebook` keeps the size you have, including a change made with Cmd +/-.
Exiting Claude Code also restores the window's profile, even if it is killed: a small background shell waits for it to end and switches the profile back.

## What it changes on your machine

- On the first run, `uv` creates a Python environment in the plugin's folder and downloads `fonttools`
  (and Python, if needed).
- Installs the font to `~/Library/Fonts/NotebookMono-Regular.ttf`.
- Adds iTerm2 dynamic profiles (`DynamicProfiles/claude-notebook.json`); your own profiles are not edited.
- Keeps paper images in `~/Library/Application Support/claude-notebook/`.
- Switches the running session to the `light` theme. Claude Code has no per-session theme,
  so the previous value is written back to `~/.claude/settings.json` right away.
- To find your window and fit the lines, it reads the list of running processes with their environment
  (only terminal variables are used), the iTerm2 preferences and the height of its window. Nothing is sent anywhere.

## Limitations

- iTerm2 on macOS only. Other terminals are left untouched; tmux is not supported.
- Text may not sit exactly on the lines. The paper is fitted again a few seconds after you resize the
  window or change the font size with Cmd +/-.
  Split panes, a tab bar or unusual margins can still leave the lines shifted.
- Letters are stretched to one width, so the handwriting does not join everywhere.
- Claude Code draws some rows itself (slash command and `!` command echoes), so they keep a pale stripe.
- In a background session, the iTerm2 window you typed in last is switched.

### Using it with your own changes

Other plugins or a custom iTerm2 setup may overlap with this one, so check them together and adjust if needed.
If another plugin already draws your messages, its look is kept. Plugins that change the theme,
the iTerm2 profile or the same symbols may conflict.

## Uninstall

Run `/notebook off` in every window where it is on, then:

```sh
claude plugin uninstall notebook-theme@claude-notebook-theme
claude plugin marketplace remove claude-notebook-theme
rm ~/Library/Fonts/NotebookMono-Regular.ttf
rm "$HOME/Library/Application Support/iTerm2/DynamicProfiles/claude-notebook.json"
rm -r "$HOME/Library/Application Support/claude-notebook"
```

## Development

```sh
uv run pytest           # font, paper, profiles, line arithmetic
claude plugin test .    # the plugin's commands and hooks
```

The tests do not cover how iTerm2 renders the result; check that by eye.

- `hooks/register.tsx`: the `/notebook` command and drawing of your messages
- `notebook/`: builds the font and paper, writes the profiles, aligns the lines

## License

Code: [MIT](LICENSE). The font is built from [Bad Script](https://github.com/alexeiva/badscript),
licensed under the [SIL Open Font License](vendor/OFL.txt).
