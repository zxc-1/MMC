"""Build only the native Windows launcher. No downloads or system installation."""
import argparse
import ast
import io
import os
import struct
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_mmc_version() -> str:
    version_file = HERE.parents[1] / "utilities" / "version.py"
    tree = ast.parse(version_file.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__version__":
                    return str(ast.literal_eval(node.value))
    raise ValueError(f"__version__ not found in {version_file}")


def record(kind, number, data, flags=0x1030):
    """A DWORD-aligned Win32 .res record with numeric type and ID."""
    header = struct.pack("<IIHHHHIHHII", len(data), 32, 0xFFFF, kind, 0xFFFF, number,
                         0, flags, 0, 0, 0)
    return header + data + bytes(-len(data) % 4)


def resources(icons):
    from PIL import Image
    # Empty record identifies the Win32 .res format. Use original MMC artwork at
    # each authored size. Windows 10/11 accepts PNG-compressed RT_ICON images.
    data = bytearray(record(0, 0, b"", 0))
    sizes = (16, 24, 32, 48, 256)
    group = bytearray(struct.pack("<HHH", 0, 1, len(sizes)))
    for number, size in enumerate(sizes, 1):
        payload = io.BytesIO()
        with Image.open(icons / f"MMCS_Icon_{size}.png") as source:
            if source.size != (size, size):
                raise ValueError(f"Incorrect MMC icon dimension at {size}px")
            source.convert("RGBA").save(payload, format="PNG")
        png = payload.getvalue()
        data += record(3, number, png, 0x1010)
        group += struct.pack("<BBBBHHIH", size % 256, size % 256, 0, 0, 1, 32, len(png), number)
    data += record(14, 1, group)
    data += record(24, 1, (HERE / "MMC.manifest").read_bytes())
    return data


def build(zig, icons, output):
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        root = Path(work)
        mmc_version = read_mmc_version().replace("\\", "\\\\").replace('"', '\\"')
        (root / "version_gen.h").write_text(f'#define MMC_VERSION "{mmc_version}"\n', encoding="utf-8")
        (root / "MMC.res").write_bytes(resources(icons))
        binary = root / "MMC.exe"
        subprocess.run(
            [zig, "cc", "-target", "x86_64-windows-gnu", "-Os", "-s", "-Wl,--subsystem,windows",
             "-Wall", "-Wextra", "-Werror", "-DHAVE_VERSION_GEN_H", "-I", str(root),
             str(HERE / "main.c"), str(root / "MMC.res"),
             "-luser32", "-o", str(binary)], check=True,
        )
        binary.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", default=os.environ.get("ZIG", "zig"))
    parser.add_argument("--icons", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.zig, args.icons, args.output)
