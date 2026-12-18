"""Add the themes loader to Signal Desktop's app.asar.

Reads the package's own archive and writes a copy with two files appended
and the header pointing at them: the loader (bundles/signal-themes.js) and a
package.json whose "main" is the loader. The loader runs the engine's
main-process code, then the app's real entry point. The rest of the archive
is untouched; the themes' stylesheets are served by the engine at runtime.

Usage: python3 patch_asar.py ORIGINAL_APP.ASAR OUTPUT_APP.ASAR LOADER.JS
       python3 patch_asar.py --check APP.ASAR   (exit 0 if patched)
"""
import hashlib
import json
import os
import struct
import sys

LOADER = "bundles/signal-themes.js"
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
    return "signalThemesRealMain" in pkg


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

    pkg = json.loads(file_bytes(data, node(header, "package.json")))
    real = pkg["main"]
    loader = open(loader_path, "rb").read().replace(
        b"__REAL_MAIN__", json.dumps("../" + real).encode())
    put(LOADER, loader)
    pkg["main"] = LOADER
    pkg["signalThemesRealMain"] = real
    put("package.json", json.dumps(pkg, indent=2).encode())

    write(output, header, bytes(data))
    print(f"patched {output}")


if __name__ == "__main__":
    main()
