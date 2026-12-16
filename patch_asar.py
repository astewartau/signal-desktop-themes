"""Build Signal Desktop's app.asar with the Everforest theme.

Reads the package's own archive and writes a patched copy:
- the stylesheets in STYLESHEETS are recoloured by recolour.py;
- a loader (bundles/everforest.js) is added and package.json's "main" points
  at it. The loader runs the theme's main-process code, then the app's real
  entry point.
Changed files are appended to the archive and the header points at them; the
rest is untouched.

Usage: python3 patch_asar.py <original app.asar> <output app.asar> <loader.js>
       python3 patch_asar.py --check <app.asar>   (exit 0 if patched)
"""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recolour import recolour_css  # noqa: E402

LOADER = "bundles/everforest.js"
STYLESHEETS = ["stylesheets/manifest.css", "stylesheets/tailwind.css", "stylesheets/quill.css"]
BLOCK = 4 * 1024 * 1024


def read(path):
    with open(path, "rb") as f:
        size_pickle = f.read(8)
        header_size = struct.unpack("<I", size_pickle[4:8])[0]
        header_pickle = f.read(header_size)
        json_len = struct.unpack("<i", header_pickle[4:8])[0]
        header = json.loads(header_pickle[8:8 + json_len])
        data = f.read()
    return header, data


def write(path, header, data):
    js = json.dumps(header, separators=(",", ":")).encode()
    pad = (4 - len(js) % 4) % 4
    header_pickle = struct.pack("<Ii", 4 + len(js) + pad, len(js)) + js + b"\0" * pad
    size_pickle = struct.pack("<II", 4, len(header_pickle))
    # A new file renamed over the old one: a running app keeps reading the
    # archive it opened.
    with open(path + ".tmp", "wb") as f:
        f.write(size_pickle + header_pickle + data)
    os.chmod(path + ".tmp", 0o644)
    os.replace(path + ".tmp", path)


def entry(content, offset):
    return {
        "size": len(content),
        "offset": str(offset),
        "integrity": {
            "algorithm": "SHA256",
            "hash": hashlib.sha256(content).hexdigest(),
            "blockSize": BLOCK,
            "blocks": [hashlib.sha256(content[i:i + BLOCK]).hexdigest()
                       for i in range(0, max(len(content), 1), BLOCK)],
        },
    }


def node(header, path):
    n = header
    for part in path.split("/"):
        n = n["files"][part]
    return n


def file_bytes(data, e):
    off = int(e["offset"])
    return data[off:off + e["size"]]


def is_patched(header, data):
    pkg = json.loads(file_bytes(data, node(header, "package.json")))
    return pkg["main"] == LOADER


def main():
    if sys.argv[1] == "--check":
        header, data = read(sys.argv[2])
        sys.exit(0 if is_patched(header, data) else 1)

    original, output, loader_path = sys.argv[1:4]
    header, data = read(original)
    if is_patched(header, data):
        sys.exit(f"{original} is already patched; give the package's own archive")
    data = bytearray(data)

    def put(path, content):
        *dirs, name = path.split("/")
        parent = node(header, "/".join(dirs)) if dirs else header
        parent["files"][name] = entry(content, len(data))
        data.extend(content)

    for path in STYLESHEETS:
        try:
            css = file_bytes(data, node(header, path)).decode("utf-8")
        except KeyError:
            print(f"skipping {path}: not in the archive")
            continue
        put(path, recolour_css(css).encode("utf-8"))

    pkg = json.loads(file_bytes(data, node(header, "package.json")))
    real = pkg["main"]
    loader = open(loader_path, "rb").read().replace(
        b"__REAL_MAIN__", json.dumps("../" + real).encode())
    put(LOADER, loader)
    pkg["main"] = LOADER
    pkg["everforestRealMain"] = real
    put("package.json", json.dumps(pkg, indent=2).encode())

    write(output, header, bytes(data))
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
