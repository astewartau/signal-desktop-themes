# Signal Desktop themes

Themes for Signal Desktop on Linux, with an in-app theme picker and optional frosted glass on KDE Plasma. It comes with [Everforest](https://github.com/sainnhe/everforest) in two contrasts and [Gruvbox](https://github.com/morhetz/gruvbox); a new theme is one file of colours, the same file [claude-desktop-themes](https://github.com/astewartau/claude-desktop-themes) uses.

- **The whole app themed** in the theme's dark and light palettes. It follows Signal's light/dark setting.
- **A theme picker** in the title bar switches themes instantly.
- **Glass window**: the main window turns translucent with the theme's tint, so a blur behind it shows through. On KDE Plasma 6 (Wayland), `kwin-blur` adds that blur.
- **Its own title bar**: the glass window is frameless, with rounded corners and round buttons for the theme picker, the app menu (File, Edit, View…), minimise, maximise and close. Drag the window by the strip along the top.

This is an unofficial modification, not affiliated with Signal. It patches the installed app, so an app update can break it until it's adjusted; the installer keeps the original and can put it back.

## Requirements

- Signal Desktop from the Arch package `signal-desktop` (it expects the app in `/usr/lib/signal-desktop`).
- `python3`.
- For the blur: KDE Plasma 6 on Wayland and the AUR package `kwin-effects-better-blur-dx`.

## Install

```bash
git clone https://github.com/astewartau/signal-desktop-themes.git
cd signal-desktop-themes
sudo ./signal-themes install              # or: install everforest-hard
```

Quit Signal completely (including from the system tray) and start it again.

The installer adds a pacman hook, so after every `signal-desktop` upgrade the app is patched again and the themes are rebuilt from the new version's stylesheets.

### Frosted blur (KDE Plasma 6, Wayland)

```bash
yay -S kwin-effects-better-blur-dx
./kwin-blur on        # optional strength 1-15
```

`kwin-blur` turns off KWin's own blur effect, which conflicts with Better Blur DX, and adds Signal to the windows Better Blur DX blurs. Windows already on that list (such as Claude Desktop with claude-desktop-themes) keep their blur, and other windows that ask for blur, like panels, still get it. `./kwin-blur off` takes Signal off the list, and switches back to KWin's own blur when nothing is left on it.

## Using it

Pick a theme with the half-filled circle in the title bar. Or from a terminal:

```bash
signal-themes list                  # installed themes; * marks yours
signal-themes use everforest-hard   # takes effect when Signal restarts
sudo signal-themes glass off        # KDE's own frame and a solid window; restart Signal
```

## Uninstall

```bash
sudo signal-themes uninstall
./kwin-blur off
```

This restores the original app and removes the hook. Restart Signal afterwards.

## Adding a theme

A theme is one file in `themes/`, named for the theme (`themes/gruvbox.json` appears as `gruvbox`). It gives the theme's name and its palette by role, for `dark` and `light`. [`themes/everforest.json`](themes/everforest.json) is a complete example. The format is shared with claude-desktop-themes, so a theme written for one works in the other.

| Role | Meaning | Signal needs it in |
|---|---|---|
| `bg_dim` | the deepest background | dark |
| `bg0` | the main background | both |
| `bg1` … `bg5` | backgrounds stepping towards the text colour | both (`bg4` light only) |
| `grey0` | the dimmest text | dark |
| `grey1`, `grey2` | muted text | `grey1` light, `grey2` both |
| `fg` | the main text | both |
| `fg_bright` | the brightest text | dark |
| `red` `orange` `yellow` `green` `aqua` `blue` `purple` | accents | both |

Other roles in the shared format (`bg_raised`, `fg_dim`, `bg_red` …) are used by claude-desktop-themes and ignored here, so include them if you want the theme to work in both.

How a theme is applied: Signal's greys map by lightness onto the backgrounds and text roles, every other colour keeps its lightness and takes the nearest accent's hue, and the glass tint comes from `bg0`, `bg1` and `bg_dim`; `red` is the close button. Signal's own blue (buttons, links, your message bubbles) goes to `blue`, or to the accent named in an optional `"signal": {"accent": "green"}`.

To try a theme without a pull request:

```bash
sudo signal-themes add path/to/mytheme.json
```

It shows up in the picker after Signal restarts. To share it, see [CONTRIBUTING.md](CONTRIBUTING.md).

## How it works

Signal writes most of its colours straight into its stylesheets rather than taking them from a palette, so a theme is applied by recolouring the stylesheets themselves:

- `engine/patch_asar.py` adds a small loader to the app's `app.asar` and makes it the entry point. The rest of the archive is unchanged, and the original is kept as `/usr/local/share/signal-themes/app.asar.orig`.
- `engine/gen.py` builds each theme file into recoloured copies of Signal's `manifest.css`, `tailwind.css` and `quill.css`, plus the theme's glass, in `/usr/local/share/signal-themes/built/<theme>/`. It maps every colour: greys by lightness to the theme's dark palette (rules under `.dark-theme`, and the dark half of `light-dark()`) or its light palette (the rest); colours keep their lightness and take the nearest accent's hue.
- The loader runs `engine/main.js` from `/usr/local/share/signal-themes`, then starts the app as usual. That script:
  - wraps Signal's own `file://` handler, so the three stylesheets come from the chosen theme and every other file still goes through Signal's checks;
  - creates the main window transparent and frameless, and adds the theme's glass and `engine/window.css` (corners, title bar, buttons) to it. The title bar uses the space Signal keeps above its headers for the macOS title bar (`--title-bar-drag-area-height`);
  - draws the theme picker, and switches themes in place by having each window load its stylesheets again.

Adding or switching a theme never touches the app again. Your choice is kept in `~/.config/Signal/signal-themes.json`. Avatars and chat bubbles get their colours from preset tables in Signal's JavaScript, as inline variables; `gen.py` reads those tables from the app and adds rules to the theme that replace each preset, so the default avatars and bubble colours follow the theme while chat colours you mixed yourself stay as they are. Errors go to `~/.config/Signal/logs/signal-themes.log`.

## Licence

MIT. The Everforest palette is by [sainnhe](https://github.com/sainnhe/everforest) and the Gruvbox palette by [morhetz](https://github.com/morhetz/gruvbox), both also MIT.
