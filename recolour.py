"""Recolour Signal Desktop's stylesheets to Everforest.

Signal writes most colours straight into its CSS, so every colour literal is
mapped rather than a palette redefined:

- Greys go through a lightness ramp, anchored at the greys Signal uses most,
  to Everforest Dark Hard (rules under .dark-theme, and the dark half of
  light-dark()) or Everforest Light (everything else).
- Colours keep their lightness and take the hue and (at most) the chroma of
  the nearest Everforest accent. Signal's blues and indigos become green,
  Everforest's main accent.

Alpha is kept. Colours inside var() fallbacks and gradients are mapped like
any other; the few colours Signal sets from JavaScript are not.

Usage: python3 recolour.py <in.css> <out.css>   (for trying it on one file)
"""
import math
import re
import sys

# Signal grey (sRGB hex) -> Everforest, per mode. Between anchors the colour
# is interpolated in OKLab by the grey's lightness.
DARK_RAMP = [
    ("#000000", "#1e2326"), ("#121212", "#1e2326"), ("#1b1b1b", "#272e33"),
    ("#2e2e2e", "#2e383c"), ("#3b3b3b", "#374145"), ("#4a4a4a", "#414b50"),
    ("#5e5e5e", "#4f5b58"), ("#848484", "#7a8478"), ("#b9b9b9", "#9da9a0"),
    ("#e9e9e9", "#d3c6aa"), ("#ffffff", "#e5dcc5"),
]
LIGHT_RAMP = [
    ("#000000", "#3a464c"), ("#1b1b1b", "#5c6a72"), ("#5e5e5e", "#829181"),
    ("#848484", "#939f91"), ("#b9b9b9", "#bdc3af"), ("#dedede", "#e0dcc7"),
    ("#e9e9e9", "#e6e2cc"), ("#f6f6f6", "#f4f0d9"), ("#ffffff", "#fdf6e3"),
]
# Everforest accents (dark, light). Hues between them go to the nearest one.
ACCENTS = {
    "red": ("#e67e80", "#f85552"),
    "orange": ("#e69875", "#f57d26"),
    "yellow": ("#dbbc7f", "#dfa000"),
    "green": ("#a7c080", "#8da101"),
    "aqua": ("#83c092", "#35a77c"),
    "purple": ("#d699b6", "#df69ba"),
}
# OKLab hue ranges (degrees) sent to an accent regardless of distance.
HUE_OVERRIDES = [((200, 300), "green")]   # Signal blue/indigo -> green
GREY_CHROMA = 0.025                        # below this a colour counts as grey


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


def oklab_to_rgb(lab):
    L, a, b = lab
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return [min(1.0, _gam(v)) for v in (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)]


def hex_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def lab_of(h):
    return rgb_to_oklab(hex_rgb(h))


def fits(lab):
    """Whether an OKLab colour is inside sRGB."""
    L, a, b = lab
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    lin = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
    return all(-1e-4 <= v <= 1 + 1e-4 for v in lin)


# --- the mapping ------------------------------------------------------------

RAMPS = {
    mode: [(lab_of(src)[0], lab_of(dst)) for src, dst in ramp]
    for mode, ramp in (("dark", DARK_RAMP), ("light", LIGHT_RAMP))
}
ACCENT_LAB = {name: (lab_of(d), lab_of(l)) for name, (d, l) in ACCENTS.items()}


def hue(lab):
    return math.degrees(math.atan2(lab[2], lab[1])) % 360


def grey(L, mode):
    ramp = RAMPS[mode]
    if L <= ramp[0][0]:
        return ramp[0][1]
    for (l0, c0), (l1, c1) in zip(ramp, ramp[1:]):
        if L <= l1:
            t = (L - l0) / (l1 - l0) if l1 > l0 else 0
            return tuple(a + (b - a) * t for a, b in zip(c0, c1))
    return ramp[-1][1]


def accent(lab, mode):
    h = hue(lab)
    for (lo, hi), name in HUE_OVERRIDES:
        if lo <= h < hi:
            break
    else:
        name = min(ACCENT_LAB, key=lambda n: abs((hue(ACCENT_LAB[n][0]) - h + 180) % 360 - 180))
    # (Nearest by the dark accents' hues, so both modes pick the same accent.)
    target = ACCENT_LAB[name][0 if mode == "dark" else 1]
    th = math.atan2(target[2], target[1])
    # Chroma is capped at the dark accent's in both modes: the light accents
    # are vivid, and a mid-lightness colour at that chroma turns muddy.
    dark = ACCENT_LAB[name][0]
    chroma = min(math.hypot(lab[1], lab[2]), math.hypot(dark[1], dark[2]))
    L = lab[0]
    # Keep the lightness; reduce chroma until the colour fits in sRGB.
    while True:
        out = (L, chroma * math.cos(th), chroma * math.sin(th))
        if fits(out) or chroma < 1e-3:
            return out
        chroma *= 0.95


def map_lab(lab, mode):
    if math.hypot(lab[1], lab[2]) < GREY_CHROMA:
        return grey(lab[0], mode)
    return accent(lab, mode)


def fmt(lab, alpha):
    rgb = oklab_to_rgb(lab)
    out = "#" + "".join(f"{round(c * 255):02x}" for c in rgb)
    if alpha is not None and alpha < 1:
        out += f"{round(alpha * 255):02x}"
    return out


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
        L = vals[0] if pct[0] else vals[0]
        return (L, vals[1], vals[2]), alpha
    return None


def recolour_value(text, mode):
    def sub(m):
        parsed = parse(m.group(0))
        if parsed is None:
            return m.group(0)
        lab, alpha = parsed
        return fmt(map_lab(lab, mode), alpha)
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


def recolour_decls(text, mode):
    """Recolour a declaration block, handling light-dark() pairs."""
    out, i = [], 0
    for m in LIGHT_DARK.finditer(text):
        if m.start() < i:
            continue
        found = split_light_dark(text, m.start())
        if not found:
            continue
        light, dark, end = found
        out.append(recolour_value(text[i:m.start()], mode))
        out.append(f"light-dark({recolour_value(light, 'light')},{recolour_value(dark, 'dark')})")
        i = end
    out.append(recolour_value(text[i:], mode))
    return "".join(out)


def recolour_css(css):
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
            out.append(recolour_decls(css[selector_start:i], stack[-1] if stack else "light") + "}")
            if stack:
                stack.pop()
            i += 1
            selector_start = i
            continue
        if c == ";" and stack:
            out.append(recolour_decls(css[selector_start:i + 1], stack[-1]))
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


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        css = f.read()
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(recolour_css(css))
