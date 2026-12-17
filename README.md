# Everforest for Signal Desktop

An [Everforest](https://github.com/sainnhe/everforest) theme for Signal Desktop on Linux, with optional frosted glass on KDE Plasma.

- **Everforest Dark and Light** throughout the app. It follows Signal's light/dark setting. Signal's blue becomes Everforest green.
- **Glass window**: the main window turns translucent with an Everforest tint, so a blur behind it shows through. On KDE Plasma 6 (Wayland), `kwin-blur` adds that blur.
- **Its own title bar**: the window is frameless, with rounded corners and round Everforest buttons for the app menu (File, Edit, View…), minimise, maximise and close. Drag the window by the strip along the top.

This is an unofficial modification, not affiliated with Signal. It patches the installed app, so an app update can break it until it's adjusted; the installer keeps the original and can put it back.

## Requirements

- Signal Desktop from the Arch package `signal-desktop` (it expects the app in `/usr/lib/signal-desktop`).
- `python3`.
- For the blur: KDE Plasma 6 on Wayland and the AUR package `kwin-effects-better-blur-dx`.

## Install

```bash
git clone https://github.com/astewartau/signal-desktop-everforest.git
cd signal-desktop-everforest
sudo ./signal-everforest install
```

Quit Signal completely (including from the system tray) and start it again.

The installer adds a pacman hook, so the theme is applied again after every `signal-desktop` upgrade, recoloured from the new version's own stylesheets.

### Frosted blur (KDE Plasma 6, Wayland)

```bash
yay -S kwin-effects-better-blur-dx
./kwin-blur on        # optional strength 1-15
```

`kwin-blur` turns off KWin's own blur effect, which conflicts with Better Blur DX, and adds Signal to the windows Better Blur DX blurs. Windows already on that list (such as Claude Desktop with [claude-desktop-everforest](https://github.com/astewartau/claude-desktop-everforest)) keep their blur, and other windows that ask for blur, like panels, still get it. `./kwin-blur off` takes Signal off the list, and switches back to KWin's own blur when nothing is left on it.

## Uninstall

```bash
sudo ./signal-everforest uninstall
./kwin-blur off
```

This restores the original app and removes the hook. Restart Signal afterwards.

## Customising

- **Colours**: `recolour.py`. `DARK_RAMP` and `LIGHT_RAMP` map Signal's greys to Everforest's, `ACCENTS` and `HUE_OVERRIDES` decide where its colours go. Edit it, then `sudo ./signal-everforest install` and restart Signal. To see the result on one stylesheet first: `python3 recolour.py in.css out.css`.
- **Glass**: `everforest-glass.css`, which the app reads at startup, so changes need only a restart: edit the copy in `/usr/local/share/signal-everforest` (or reinstall). To keep the theme without the glass and title bar (back to KDE's own frame), delete that file and restart.

## How it works

Signal writes most of its colours straight into its stylesheets rather than taking them from a palette, so the theme recolours the stylesheets themselves:

- `patch_asar.py` builds a new `app.asar` from the package's own one. It runs `recolour.py` over `manifest.css`, `tailwind.css` and `quill.css`, which maps every colour: greys by lightness to Everforest Dark Hard (rules under `.dark-theme`, and the dark half of `light-dark()`) or Everforest Light (the rest); colours keep their lightness and take the nearest Everforest accent's hue. It also adds a small loader and makes it the entry point. The rest of the archive is unchanged, and the original is kept as `/usr/local/share/signal-everforest/app.asar.orig`.
- The loader runs `everforest-main.js` from `/usr/local/share/signal-everforest`, then starts the app as usual. That script creates the main window transparent and frameless, adds `everforest-glass.css` to it, and adds the title bar buttons. The title bar uses the space Signal keeps above its headers for the macOS title bar (`--title-bar-drag-area-height`), switched on by the glass sheet.

A few colours Signal sets from JavaScript, such as avatar colours, keep Signal's own. Errors go to `~/.config/Signal/logs/everforest.log`.

## Licence

MIT. The Everforest palette is by [sainnhe](https://github.com/sainnhe/everforest), also MIT.
