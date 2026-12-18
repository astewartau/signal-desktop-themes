# Contributing

Themes are the easiest thing to contribute: one JSON file in `themes/`. The roles each theme needs, and how they're used, are in the README under "Adding a theme".

## A new theme

1. Copy `themes/everforest.json` to `themes/<your-theme>.json` (lowercase, digits, `-` or `_`) and fill in your palette. Keep `name` (shown in the picker) and `about` (where the palette comes from, and its licence).
2. Try it: `sudo signal-themes add themes/<your-theme>.json`, restart Signal and pick it. Check dark and light mode, a conversation, the settings and a menu or dialog.
3. To check a theme builds without installing it:

   ```bash
   python3 engine/gen.py themes/<your-theme>.json /usr/local/share/signal-themes/app.asar.orig /tmp/<your-theme>
   ```

4. Open a pull request with the file and a screenshot of each mode. The palette must be under a licence that allows redistribution.

A theme that also has the roles claude-desktop-themes needs works there unchanged; the same file can go into both repositories.

## The engine

- `engine/gen.py`: how colours are mapped. `DARK_RAMP` and `LIGHT_RAMP` say which theme role each of Signal's greys becomes.
- `engine/main.js`: the main-process code (stylesheet serving, glass window, title bar, picker).
- `engine/window.css`: the glass window's frame, the same for every theme.
- `engine/patch_asar.py`: adds the loader to `app.asar`.
- `signal-themes`: the installer and command.

To try engine changes without touching your installed Signal, patch a copy of it and point the loader at the repository's engine:

```bash
cp -a /usr/lib/signal-desktop /tmp/signal-test
python3 engine/patch_asar.py /usr/local/share/signal-themes/app.asar.orig /tmp/signal-test/resources/app.asar engine/loader.js
mkdir -p /tmp/signal-share/built && cp engine/main.js engine/window.css /tmp/signal-share/
python3 engine/gen.py themes/everforest.json /usr/local/share/signal-themes/app.asar.orig /tmp/signal-share/built/everforest
SIGNAL_THEMES_DIR=/tmp/signal-share /tmp/signal-test/signal-desktop --user-data-dir=/tmp/signal-profile
```

The separate `--user-data-dir` gives an unlinked profile, so it shows Signal's linking screen; your own profile and messages are untouched.
