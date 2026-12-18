"""Build a theme file into the stylesheets Signal Desktop loads.

Signal writes most colours straight into its CSS, so every colour literal in
its stylesheets is mapped rather than a palette redefined:

- Greys go through a lightness ramp, anchored at the greys Signal uses most,
  to the theme's dark palette (rules under .dark-theme, and the dark half of
  light-dark()) or its light palette (everything else).
- Colours keep their lightness and take the hue and (at most) the chroma of
  the nearest theme accent. Signal's blues and indigos go to the accent the
  theme names in "signal": {"accent": ...} (blue if it names none).

Alpha is kept. The few colours Signal sets from JavaScript are not mapped.

Writes into OUTDIR: manifest.css, tailwind.css and quill.css (Signal's own,
recoloured from the given app.asar), glass.css (the translucent main window),
and theme.json (the theme's name, for the picker).

Usage: python3 gen.py THEME.json APP.ASAR OUTDIR
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_asar  # noqa: E402

STYLESHEETS = ["manifest.css", "tailwind.css", "quill.css"]

# Signal grey (sRGB hex) -> theme role, per mode. Between anchors the colour
# is interpolated in OKLab by the grey's lightness. A role in parentheses is
# derived: "fg-" is the text colour taken a step darker.
DARK_RAMP = [
    ("#000000", "bg_dim"), ("#121212", "bg_dim"), ("#1b1b1b", "bg0"),
    ("#2e2e2e", "bg1"), ("#3b3b3b", "bg2"), ("#4a4a4a", "bg3"),
    ("#5e5e5e", "bg5"), ("#848484", "grey0"), ("#b9b9b9", "grey2"),
    ("#e9e9e9", "fg"), ("#ffffff", "fg_bright"),
]
LIGHT_RAMP = [
    ("#000000", "fg-"), ("#1b1b1b", "fg"), ("#5e5e5e", "grey2"),
    ("#848484", "grey1"), ("#b9b9b9", "bg5"), ("#dedede", "bg4"),
    ("#e9e9e9", "bg3"), ("#f6f6f6", "bg1"), ("#ffffff", "bg0"),
]
ACCENTS = ["red", "orange", "yellow", "green", "aqua", "blue", "purple"]
BRAND_HUES = (200, 300)   # OKLab hues of Signal's blues and indigos
GREY_CHROMA = 0.025       # below this a colour counts as grey

NEEDS = {
    "dark": {"bg_dim", "bg0", "bg1", "bg2", "bg3", "bg5", "grey0", "grey2", "fg", "fg_bright", *ACCENTS},
    "light": {"bg0", "bg1", "bg3", "bg4", "bg5", "grey1", "grey2", "fg", *ACCENTS},
}


# --- colour maths (sRGB <-> OKLab) ------------------------------------------

def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = max(0.0, c)
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def rgb_to_oklab(rgb):
    r, g, b = (_lin(c) for c in rgb)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _linear_rgb(lab):
    L, a, b = lab
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def oklab_to_rgb(lab):
    return [min(1.0, _gam(v)) for v in _linear_rgb(lab)]


def fits(lab):
    """Whether an OKLab colour is inside sRGB."""
    return all(-1e-4 <= v <= 1 + 1e-4 for v in _linear_rgb(lab))


def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def lab_of(h):
    return rgb_to_oklab(hex_rgb(h))


def hue(lab):
    return math.degrees(math.atan2(lab[2], lab[1])) % 360


def fmt(lab, alpha=None):
    out = "#" + "".join(f"{round(c * 255):02x}" for c in oklab_to_rgb(lab))
    if alpha is not None and alpha < 1:
        out += f"{round(alpha * 255):02x}"
    return out


# --- the mapping ------------------------------------------------------------

class Palette:
    """A theme's two palettes, as ramps and accents to map colours to."""

    def __init__(self, theme):
        missing = [f"{mode}.{r}" for mode, need in NEEDS.items() for r in sorted(need)
                   if r not in theme.get(mode, {})]
        if missing:
            raise ValueError("theme is missing " + ", ".join(missing))
        self.theme = theme
        self.brand = theme.get("signal", {}).get("accent", "blue")
        if self.brand not in ACCENTS:
            raise ValueError(f'signal.accent must be one of {", ".join(ACCENTS)}')
        self.ramps = {
            mode: [(lab_of(src)[0], self.role(mode, role)) for src, role in ramp]
            for mode, ramp in (("dark", DARK_RAMP), ("light", LIGHT_RAMP))
        }
        self.accents = {name: (self.role("dark", name), self.role("light", name)) for name in ACCENTS}

    def role(self, mode, role):
        if role == "fg-":
            L, a, b = lab_of(self.theme[mode]["fg"])
            return (L * 0.8, a, b)
        return lab_of(self.theme[mode][role])

    def grey(self, L, mode):
        ramp = self.ramps[mode]
        if L <= ramp[0][0]:
            return ramp[0][1]
        for (l0, c0), (l1, c1) in zip(ramp, ramp[1:]):
            if L <= l1:
                t = (L - l0) / (l1 - l0) if l1 > l0 else 0
                return tuple(a + (b - a) * t for a, b in zip(c0, c1))
        return ramp[-1][1]

    def accent(self, lab, mode):
        h = hue(lab)
        if BRAND_HUES[0] <= h < BRAND_HUES[1]:
            name = self.brand
        else:
            # Nearest by the dark accents' hues, so both modes pick the same accent.
            name = min(self.accents, key=lambda n: abs((hue(self.accents[n][0]) - h + 180) % 360 - 180))
        target = self.accents[name][0 if mode == "dark" else 1]
        th = math.atan2(target[2], target[1])
        # Chroma is capped at the dark accent's in both modes: light accents
        # are often vivid, and a mid-lightness colour at that chroma turns muddy.
        dark = self.accents[name][0]
        chroma = min(math.hypot(lab[1], lab[2]), math.hypot(dark[1], dark[2]))
        # Keep the lightness; reduce chroma until the colour fits in sRGB.
        while True:
            out = (lab[0], chroma * math.cos(th), chroma * math.sin(th))
            if fits(out) or chroma < 1e-3:
                return out
            chroma *= 0.95

    def map(self, lab, mode):
        if math.hypot(lab[1], lab[2]) < GREY_CHROMA:
            return self.grey(lab[0], mode)
        return self.accent(lab, mode)


# --- parsing colour literals ------------------------------------------------

NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?"
COLOUR = re.compile(
    r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b"
    rf"|\b(?:rgba?|hsla?|oklab)\((?:\s*(?:{NUM}%?|none)\s*[,/]?){{3,4}}\s*\)",
    re.IGNORECASE)


def parse(text):
    """A colour literal -> (OKLab, alpha or None), or None if not understood."""
    t = text.lower()
    if t.startswith("#"):
        h = t[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        alpha = int(h[6:8], 16) / 255 if len(h) == 8 else None
        return rgb_to_oklab(hex_rgb(h[:6])), alpha
    fn, args = t.split("(", 1)
    parts = re.findall(rf"{NUM}%?|none", args)
    vals = [0.0 if p == "none" else (float(p[:-1]) / 100 if p.endswith("%") else float(p)) for p in parts]
    pct = [p.endswith("%") for p in parts]
    alpha = vals[3] if len(vals) > 3 else None
    if fn.startswith("rgb"):
        rgb = [v if p else v / 255 for v, p in zip(vals[:3], pct)]
        return rgb_to_oklab([min(1, max(0, c)) for c in rgb]), alpha
    if fn.startswith("hsl"):
        h, s, l = vals[0], vals[1], vals[2]
        if not pct[1]:
            s /= 100
        if not pct[2]:
            l /= 100
        k = lambda n: (n + h / 30) % 12
        a = s * min(l, 1 - l)
        rgb = [l - a * max(-1, min(k(n) - 3, 9 - k(n), 1)) for n in (0, 8, 4)]
        return rgb_to_oklab(rgb), alpha
    if fn == "oklab":
        return (vals[0], vals[1], vals[2]), alpha
    return None


def recolour_value(text, mode, pal):
    def sub(m):
        parsed = parse(m.group(0))
        if parsed is None:
            return m.group(0)
        lab, alpha = parsed
        return fmt(pal.map(lab, mode), alpha)
    return COLOUR.sub(sub, text)


LIGHT_DARK = re.compile(r"light-dark\(")


def split_light_dark(text, start):
    """Find light-dark( at start: return (light, dark, end) or None."""
    i = start + len("light-dark(")
    depth, args, cur = 0, [], i
    while i < len(text):
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            if depth == 0:
                args.append(text[cur:i])
                return (args[0], args[1], i + 1) if len(args) == 2 else None
            depth -= 1
        elif c == "," and depth == 0:
            args.append(text[cur:i])
            cur = i + 1
        i += 1
    return None


def recolour_decls(text, mode, pal):
    """Recolour a declaration block, handling light-dark() pairs."""
    out, i = [], 0
    for m in LIGHT_DARK.finditer(text):
        if m.start() < i:
            continue
        found = split_light_dark(text, m.start())
        if not found:
            continue
        light, dark, end = found
        out.append(recolour_value(text[i:m.start()], mode, pal))
        out.append(f"light-dark({recolour_value(light, 'light', pal)},{recolour_value(dark, 'dark', pal)})")
        i = end
    out.append(recolour_value(text[i:], mode, pal))
    return "".join(out)


def recolour_css(css, pal):
    """Walk the stylesheet rule by rule; the selector decides the mode."""
    out, stack, i = [], [], 0
    selector_start = 0
    while i < len(css):
        c = css[i]
        if css.startswith("/*", i):
            j = css.find("*/", i + 2)
            j = len(css) if j < 0 else j + 2
            out.append(css[i:j])
            i = j
            selector_start = i
            continue
        if c == "{":
            selector = css[selector_start:i]
            out.append(selector + "{")
            parent = stack[-1] if stack else "light"
            stack.append("dark" if ".dark-theme" in selector else parent)
            i += 1
            selector_start = i
            continue
        if c == "}":
            out.append(recolour_decls(css[selector_start:i], stack[-1] if stack else "light", pal) + "}")
            if stack:
                stack.pop()
            i += 1
            selector_start = i
            continue
        if c == ";" and stack:
            out.append(recolour_decls(css[selector_start:i + 1], stack[-1], pal))
            i += 1
            selector_start = i
            continue
        if c in "\"'":
            j = i + 1
            while j < len(css) and css[j] != c:
                j += 2 if css[j] == "\\" else 1
            i = j + 1
            continue
        i += 1
    out.append(css[selector_start:])
    return "".join(out)


# --- colours Signal sets from JavaScript --------------------------------------

# Avatars and chat bubbles get their colours as inline CSS variables, from
# preset tables in one of Signal's bundles. Each preset's own hex value ends
# up in the element's style attribute, so a rule matching it can replace the
# variable; colours a user mixed themselves are left alone.
HEX = r"#[0-9a-fA-F]{6}"
AVATAR = re.compile(rf"(A\d{{3}}):\{{bg:t\(`({HEX})`\),fg:t\(`({HEX})`\)\}}")
GRADIENT = re.compile(rf"(\w+):\{{deg:(\d+),start:t\(`({HEX})`\),end:t\(`({HEX})`\)\}}")
SOLID = re.compile(rf"(\w+):t\(`({HEX})`\)")


def preset_bundle(header, data):
    """The bundle holding the avatar and chat bubble presets, or None."""
    try:
        chunks = patch_asar.node(header, "bundles/chunks")["files"]
    except KeyError:
        return None
    for name, e in chunks.items():
        if not name.endswith(".js") or "offset" not in e:
            continue
        js = patch_asar.file_bytes(data, e).decode("utf-8", "replace")
        if "Missing solid preset" in js and "Missing chat gradrient" in js:
            return js
    return None


def preset_css(js, pal):
    def c(h, mode):
        return fmt(pal.map(lab_of(h), mode))

    rules = []
    for _, bg, fg in AVATAR.findall(js):
        rules.append(f'[style*="--module-Avatar__contents-bg"][style*="{bg}" i]'
                     f"{{--module-Avatar__contents-bg:{c(bg, 'light')} !important;"
                     f"--module-Avatar__contents-fg:{c(fg, 'light')} !important}}")
    bubble = '[style*="--module-message__container-bg"][style*="{}" i]{{--module-message__container-bg:{} !important}}'
    for _, deg, start, end in GRADIENT.findall(js):
        rules.append(bubble.format(start, f"linear-gradient({deg}deg, {c(start, 'dark')}, {c(end, 'dark')})"))
    # The solid presets: the table just before the solid-preset lookup.
    at = js.find("Missing solid preset")
    table_start = js.rfind("let n={", 0, at)
    table = js[table_start:js.find("}", table_start)]
    for _, solid in SOLID.findall(table):
        rules.append(bubble.format(solid, c(solid, "dark")))
    return "\n/* Avatar and chat bubble presets, set by Signal from JavaScript. */\n" + "\n".join(rules) + "\n"


# --- glass ------------------------------------------------------------------

def rgba(hex_colour, alpha):
    return hex_colour + f"{round(alpha * 255):02x}"


def glass_css(theme):
    """The translucent main window: a tinted page, surfaces cleared or lightly
    tinted so it shows through. Menus, dialogs and bubbles keep their colours."""
    d, l = theme["dark"], theme["light"]
    return f"""/* Glass for {theme['name']}. Generated by engine/gen.py from the theme file. */
:root {{
  --axo-color-surface-primary: transparent;
  --axo-color-surface-secondary: light-dark({rgba(l['bg3'], 0.25)}, {rgba(d['bg_dim'], 0.25)});
  --axo-color-surface-tertiary: light-dark({rgba(l['bg4'], 0.4)}, {rgba(d['bg1'], 0.4)});
  --st-close: {d['red']};
  --st-close-icon: {d['bg0']};
  --st-edge: light-dark({rgba(l['fg'], 0.15)}, {rgba(d['fg'], 0.12)});
}}
body {{
  background: linear-gradient(160deg, {rgba(l['bg0'], 0.77)}, {rgba(l['bg1'], 0.72)}) !important;
}}
body.dark-theme {{
  background: linear-gradient(160deg, {rgba(d['bg0'], 0.74)}, {rgba(d['bg_dim'], 0.77)}) !important;
}}
"""


def main():
    theme_file, asar, outdir = sys.argv[1:4]
    with open(theme_file, encoding="utf-8") as f:
        theme = json.load(f)
    pal = Palette(theme)
    header, data = patch_asar.read(asar)
    os.makedirs(outdir, exist_ok=True)
    presets = preset_bundle(header, data)
    if presets is None:
        print(f"no avatar and bubble presets found in {asar}; they keep Signal's colours")
    for name in STYLESHEETS:
        try:
            css = patch_asar.file_bytes(data, patch_asar.node(header, "stylesheets/" + name)).decode("utf-8")
        except KeyError:
            print(f"skipping {name}: not in {asar}")
            continue
        css = recolour_css(css, pal)
        if name == "manifest.css" and presets is not None:
            css += preset_css(presets, pal)
        with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
            f.write(css)
    with open(os.path.join(outdir, "glass.css"), "w", encoding="utf-8") as f:
        f.write(glass_css(theme))
    with open(os.path.join(outdir, "theme.json"), "w", encoding="utf-8") as f:
        json.dump({"name": theme.get("name", os.path.basename(outdir))}, f)


if __name__ == "__main__":
    main()
