#!/usr/bin/env python3
"""Zero-dependency VSIX builder & icon generator for `vscode-ligong`."""

from __future__ import annotations

import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path

EXT_DIR = Path(__file__).resolve().parent.parent


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def generate_icon_png(dest: Path, size: int = 128) -> None:
    """Render a crisp 128x128 RGBA PNG matching Ligong's Brain -> 3-Workers logo."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    rows = bytearray()
    scale = 96.0 / float(size)

    def dist_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            return ((px - x1) ** 2 + (py - y1) ** 2) ** 0.5
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        cx, cy = x1 + t * dx, y1 + t * dy
        return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5

    def in_rrect(px: float, py: float, x: float, y: float, w: float, h: float, r: float) -> bool:
        if px < x or px > x + w or py < y or py > y + h:
            return False
        cx = max(x + r, min(x + w - r, px))
        cy = max(y + r, min(y + h - r, py))
        return (px - cx) ** 2 + (py - cy) ** 2 <= r * r

    for iy in range(size):
        rows.append(0)  # filter type 0
        y = (iy + 0.5) * scale
        for ix in range(size):
            x = (ix + 0.5) * scale
            if not in_rrect(x, y, 4, 4, 88, 88, 22):
                rows.extend((0, 0, 0, 0))
                continue

            # Dark emerald-to-navy gradient background
            t = min(1.0, max(0.0, ((x - 8) + (y - 8)) / 160.0))
            r = int(6 * (1 - t) + 11 * t)
            g = int(40 * (1 - t) + 19 * t)
            b = int(36 * (1 - t) + 36 * t)

            # Subtle border
            if not in_rrect(x, y, 5.8, 5.8, 84.4, 84.4, 20.2):
                r, g, b = 16, 130, 96

            # Fan-out connectors from Brain (48, 33) to 3 workers
            d_mid = dist_seg(x, y, 48, 33, 48, 58)
            d_left = min(dist_seg(x, y, 48, 33, 34, 46), dist_seg(x, y, 34, 46, 26, 58))
            d_right = min(dist_seg(x, y, 48, 33, 62, 46), dist_seg(x, y, 62, 46, 70, 58))
            if min(d_mid, d_left, d_right) <= 2.1:
                r, g, b = 52, 211, 153

            # Brain node at (48, 25)
            db = ((x - 48) ** 2 + (y - 25) ** 2) ** 0.5
            if db <= 4.0:
                r, g, b = 236, 253, 245
            elif db <= 9.2:
                r, g, b = 16, 185, 129

            # 3 parallel isolated worker nodes
            if in_rrect(x, y, 18, 58, 16, 16, 4.5) or in_rrect(x, y, 62, 58, 16, 16, 4.5):
                r, g, b = 14, 165, 233
            elif in_rrect(x, y, 40, 58, 16, 16, 4.5):
                r, g, b = 16, 185, 129

            rows.extend((r, g, b, 255))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + _png_chunk(b"IEND", b"")
    )
    dest.write_bytes(png_bytes)


def build_vsix(out_path: Path | None = None) -> Path:
    pkg = json.loads((EXT_DIR / "package.json").read_text(encoding="utf-8"))
    publisher = pkg["publisher"]
    name = pkg["name"]
    version = pkg["version"]
    display_name = pkg["displayName"]
    description = pkg["description"]

    icon_path = EXT_DIR / "media" / "icon.png"
    if not icon_path.is_file():
        generate_icon_png(icon_path)

    target = out_path or (EXT_DIR / f"{name}-{version}.vsix")
    target.parent.mkdir(parents=True, exist_ok=True)

    content_types = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension=".json" ContentType="application/json"/>'
        '<Default Extension=".js" ContentType="application/javascript"/>'
        '<Default Extension=".md" ContentType="text/markdown"/>'
        '<Default Extension=".png" ContentType="image/png"/>'
        '<Default Extension=".svg" ContentType="image/svg+xml"/>'
        '<Default Extension=".txt" ContentType="text/plain"/>'
        '<Default Extension=".vsixmanifest" ContentType="text/xml"/>'
        "</Types>"
    )

    vsix_manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">
  <Metadata>
    <Identity Language="en-US" Id="{name}" Version="{version}" Publisher="{publisher}" />
    <DisplayName>{display_name}</DisplayName>
    <Description xml:space="preserve">{description}</Description>
    <Tags>ligong,qoder,codex,agent,statusbar</Tags>
    <Categories>AI,Other</Categories>
    <GalleryFlags>Public</GalleryFlags>
    <Properties>
      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="&gt;=1.85.0" />
      <Property Id="Microsoft.VisualStudio.Code.ExtensionDependencies" Value="" />
      <Property Id="Microsoft.VisualStudio.Code.ExtensionPack" Value="" />
      <Property Id="Microsoft.VisualStudio.Code.ExtensionKind" Value="ui,workspace" />
    </Properties>
    <License>extension/LICENSE.txt</License>
    <Icon>extension/media/icon.png</Icon>
  </Metadata>
  <Installation>
    <InstallationTarget Id="Microsoft.VisualStudio.Code"/>
  </Installation>
  <Dependencies/>
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true" />
    <Asset Type="Microsoft.VisualStudio.Services.Content.Details" Path="extension/README.md" Addressable="true" />
    <Asset Type="Microsoft.VisualStudio.Services.Content.License" Path="extension/LICENSE.txt" Addressable="true" />
    <Asset Type="Microsoft.VisualStudio.Services.Icons.Default" Path="extension/media/icon.png" Addressable="true" />
  </Assets>
</PackageManifest>
"""

    repo_license = EXT_DIR.parent / "LICENSE"
    license_text = repo_license.read_text(encoding="utf-8") if repo_license.is_file() else "MIT License\n"

    include_files = [
        EXT_DIR / "package.json",
        EXT_DIR / "README.md",
        EXT_DIR / "media" / "icon.png",
        EXT_DIR / "media" / "sidebar.svg",
        EXT_DIR / "src" / "extension.js",
        EXT_DIR / "src" / "state.js",
        EXT_DIR / "src" / "studioHtml.js",
    ]

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("extension.vsixmanifest", vsix_manifest)
        zf.writestr("extension/LICENSE.txt", license_text)
        for fp in include_files:
            rel = fp.relative_to(EXT_DIR).as_posix()
            zf.writestr(f"extension/{rel}", fp.read_bytes())

    return target


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    built = build_vsix(out)
    print(json.dumps({"ok": True, "vsix": str(built), "bytes": built.stat().st_size}))
