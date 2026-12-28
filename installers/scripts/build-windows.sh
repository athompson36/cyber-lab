#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/opt/llvm/bin:/opt/homebrew/bin:/usr/local/bin:$HOME/.cargo/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
export LC_ALL="en_US.UTF-8"
export LANG="en_US.UTF-8"

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${CYBER_LAB_VERSION:-1.0.0-beta.1}"
PY_EMBED_VER="3.12.8"
PY_EMBED_URL="https://www.python.org/ftp/python/${PY_EMBED_VER}/python-${PY_EMBED_VER}-embed-amd64.zip"
NODE_WIN_VER="22.14.0"
NODE_WIN_URL="https://nodejs.org/dist/v${NODE_WIN_VER}/win-x64/node.exe"

STAGE_DIR="$ROOT_DIR/installers/.stage-windows"
PAYLOAD_DIR="$STAGE_DIR/payload"
GEN_DIR="$ROOT_DIR/installers/.generated"
CACHE_DIR="$ROOT_DIR/installers/.cache"
WHEEL_CACHE="$CACHE_DIR/wheels-win-amd64-py312"
RELEASE_DIR="$ROOT_DIR/release"

PYTHON_HOST="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON_HOST" ]]; then
  PYTHON_HOST="$(command -v python3)"
fi

mkdir -p "$STAGE_DIR" "$GEN_DIR" "$CACHE_DIR" "$WHEEL_CACHE" "$RELEASE_DIR"

echo "=== [Windows x64] 1. Generate Concept 1 Windows ICO & NSIS bitmaps ==="
"$PYTHON_HOST" "$ROOT_DIR/installers/scripts/generate-windows-branding.py"

echo "=== [Windows x64] 2. Compile native Windows PE32+ host (CyberLab.exe) via cargo-xwin ==="
(
  cd "$ROOT_DIR/installers/windows/launcher-rs"
  cargo xwin build --release --target x86_64-pc-windows-msvc
)
NATIVE_EXE="$ROOT_DIR/installers/windows/launcher-rs/target/x86_64-pc-windows-msvc/release/CyberLab.exe"
if [[ ! -f "$NATIVE_EXE" ]]; then
  echo "ERROR: Native CyberLab.exe not produced at $NATIVE_EXE" >&2
  exit 1
fi
file "$NATIVE_EXE"

echo "=== [Windows x64] 3. Bundle MCP Server (single-file CJS via esbuild) ==="
(
  cd "$ROOT_DIR/mcp-server"
  npm run build
)
ESBUILD_BIN="$(command -v esbuild 2>/dev/null || true)"
if [[ -z "$ESBUILD_BIN" && -x "/Users/andrew/Documents/fs-tech/fs-tech-website/client/node_modules/.bin/esbuild" ]]; then
  ESBUILD_BIN="/Users/andrew/Documents/fs-tech/fs-tech-website/client/node_modules/.bin/esbuild"
fi
if [[ -z "$ESBUILD_BIN" ]]; then
  echo "ERROR: esbuild not found (install esbuild or set PATH)" >&2
  exit 1
fi
MCP_BUNDLE="$STAGE_DIR/cyber-lab-mcp.cjs"
"$ESBUILD_BIN" \
  "$ROOT_DIR/mcp-server/dist/index.js" \
  --bundle \
  --platform=node \
  --target=node22 \
  --format=cjs \
  --outfile="$MCP_BUNDLE"
ls -lh "$MCP_BUNDLE"

echo "=== [Windows x64] 4. Fetch & cache embedded Python ${PY_EMBED_VER} x64, Node.js x64 & Windows wheels ==="
PY_ZIP="$CACHE_DIR/python-${PY_EMBED_VER}-embed-amd64.zip"
if [[ ! -f "$PY_ZIP" ]]; then
  curl -fSL "$PY_EMBED_URL" -o "$PY_ZIP"
fi

NODE_EXE="$CACHE_DIR/node-win-x64.exe"
if [[ ! -f "$NODE_EXE" ]]; then
  if [[ -f "/Users/andrew/Documents/fs-tech/alice/alice-ambisonic-suite/installers/.cache/node-win-x64.exe" ]]; then
    cp "/Users/andrew/Documents/fs-tech/alice/alice-ambisonic-suite/installers/.cache/node-win-x64.exe" "$NODE_EXE"
  else
    curl -fSL "$NODE_WIN_URL" -o "$NODE_EXE"
  fi
fi

# Download Windows x64 binary wheels for Python 3.12 + build pure-Python esptool/reedsolo wheels
if [[ -z "$(ls -A "$WHEEL_CACHE"/*.whl 2>/dev/null || true)" ]]; then
  "$PYTHON_HOST" -m pip download \
    --dest "$WHEEL_CACHE" \
    --platform win_amd64 \
    --python-version 3.12 \
    --implementation cp \
    --abi cp312 \
    --only-binary=:all: \
    "flask>=3.0,<4" \
    "waitress>=3.0,<4" \
    "pyyaml>=6.0,<7" \
    "pyserial>=3.5,<4" \
    "pypdf>=4.0,<7" \
    "pillow>=10.0,<12" \
    "openai>=1.0,<3" \
    "redis>=5.0,<7" \
    "cryptography>=43.0" \
    "intelhex" \
    "rich-click<2" \
    "click<9" \
    "esp-pylib[cli,ide,serial]>=1.0.0" \
    "bitstring>=4.0" \
    "ecdsa>=0.18" \
    "argcomplete>=3.0"

  "$PYTHON_HOST" -m pip wheel --no-deps --wheel-dir "$WHEEL_CACHE" \
    "esptool>=4.8,<6" \
    "reedsolo>=1.5.3,<1.8"
fi
echo "Cached Windows x64 wheels: $(ls -1 "$WHEEL_CACHE"/*.whl | wc -l | tr -d ' ')"

echo "=== [Windows x64] 5. Assemble self-contained Windows x64 payload ==="
rm -rf "$PAYLOAD_DIR"
mkdir -p \
  "$PAYLOAD_DIR/runtime/python/Lib/site-packages" \
  "$PAYLOAD_DIR/runtime/node" \
  "$PAYLOAD_DIR/app/mcp-server"

# Native Win32 desktop executable & CLI wrappers
cp "$NATIVE_EXE" "$PAYLOAD_DIR/CyberLab.exe"
cp "$ROOT_DIR/installers/windows/launcher/cyber-lab-server.cmd" "$PAYLOAD_DIR/"
cp "$ROOT_DIR/installers/windows/launcher/cyber-lab-mcp.cmd" "$PAYLOAD_DIR/"
cp "$ROOT_DIR/installers/windows/LICENSE.txt" "$PAYLOAD_DIR/"
cp "$GEN_DIR/AppIcon.ico" "$PAYLOAD_DIR/AppIcon.ico"

# Embedded Python 3.12 x64 runtime + unpacked Windows wheels
unzip -qo "$PY_ZIP" -d "$PAYLOAD_DIR/runtime/python"
cat > "$PAYLOAD_DIR/runtime/python/python312._pth" <<'PTH'
python312.zip
.
Lib/site-packages
../../app
../../app/inventory/app
import site
PTH

"$PYTHON_HOST" - "$WHEEL_CACHE" "$PAYLOAD_DIR/runtime/python/Lib/site-packages" <<'PY'
import shutil, sys, zipfile
from pathlib import Path

wheel_dir = Path(sys.argv[1])
site_dir = Path(sys.argv[2])
site_dir.mkdir(parents=True, exist_ok=True)

for whl in sorted(wheel_dir.glob("*.whl")):
    with zipfile.ZipFile(whl, "r") as zf:
        for member in zf.infolist():
            name = member.filename
            # Skip wheel build headers/tests/pycache to keep installer fast and lean
            parts = Path(name).parts
            if any(p in {"__pycache__", "tests", "test", "testing"} for p in parts):
                continue
            if name.endswith((".pyc", ".pyo", ".c", ".h", ".pxd", ".pyx")):
                continue
            zf.extract(member, site_dir)

# Strip unused esptool stub tests / huge docs if any
for sub in list(site_dir.rglob("__pycache__")):
    shutil.rmtree(sub, ignore_errors=True)
PY

# Embedded Node.js x64 + single-file MCP bundle
cp "$NODE_EXE" "$PAYLOAD_DIR/runtime/node/node.exe"
cp "$MCP_BUNDLE" "$PAYLOAD_DIR/app/mcp-server/cyber-lab-mcp.cjs"

# Copy clean Cyber-Lab application assets & prebuilt SQLite database
"$PYTHON_HOST" - "$ROOT_DIR" "$PAYLOAD_DIR/app" <<'PY'
import os, shutil, sys
from pathlib import Path

src_root = Path(sys.argv[1])
dst_root = Path(sys.argv[2])

INCLUDE_DIRS = [
    "inventory/app",
    "inventory/items",
    "inventory/scripts",
    "modules/edu",
    "cyberdeck_cli",
    "devices",
    "registry",
    "design_context",
    "regions",
    "scripts/schema",
    "docs",
]
INCLUDE_FILES = [
    "README.md",
    "inventory/inventory.db",
]
SKIP_NAMES = {"__pycache__", ".DS_Store", "node_modules", ".git", "repo", "artifacts"}

for rel_dir in INCLUDE_DIRS:
    src = src_root / rel_dir
    if not src.is_dir():
        continue
    for root, dirs, files in os.walk(src):
        rel = Path(root).relative_to(src_root)
        # Do not bundle upstream firmware git submodules inside the desktop installer
        dirs[:] = sorted(d for d in dirs if d not in SKIP_NAMES and not d.startswith("."))
        for fname in sorted(files):
            if fname in SKIP_NAMES or fname.endswith((".pyc", ".pyo", ".db-wal", ".db-shm")):
                continue
            out_dir = dst_root / rel
            out_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(root) / fname, out_dir / fname)

for rel_file in INCLUDE_FILES:
    src = src_root / rel_file
    if src.is_file():
        dst = dst_root / rel_file
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
PY

# Ensure fresh inventory.db exists inside payload
if [[ ! -f "$PAYLOAD_DIR/app/inventory/inventory.db" ]]; then
  "$PYTHON_HOST" "$ROOT_DIR/inventory/scripts/build_db.py"
  cp "$ROOT_DIR/inventory/inventory.db" "$PAYLOAD_DIR/app/inventory/inventory.db"
fi

echo "Payload size: $(du -sh "$PAYLOAD_DIR" | awk '{print $1}')"

echo "=== [Windows x64] 6. Build NSIS Modern UI 2 Setup Executable (.exe) ==="
EXE_OUT="$RELEASE_DIR/Cyber-Lab-${VERSION}-Windows-x64-Setup.exe"
rm -f "$EXE_OUT"
makensis \
  -DOUT_FILE="$EXE_OUT" \
  -DSTAGE_DIR="$PAYLOAD_DIR" \
  -DICON_FILE="$GEN_DIR/AppIcon.ico" \
  -DWELCOME_BMP="$GEN_DIR/nsis-welcome.bmp" \
  -DHEADER_BMP="$GEN_DIR/nsis-header.bmp" \
  -DLICENSE_FILE="$ROOT_DIR/installers/windows/LICENSE.txt" \
  "$ROOT_DIR/installers/windows/installer.nsi"

echo "=== [Windows x64] 7. Generate WiX XML & compile Enterprise MSI (.msi) via wixl ==="
WXS_GEN="$STAGE_DIR/installer-generated.wxs"
MSI_OUT="$RELEASE_DIR/Cyber-Lab-${VERSION}-Windows-x64.msi"
rm -f "$MSI_OUT" "$WXS_GEN"

node - "$PAYLOAD_DIR" "$WXS_GEN" "$GEN_DIR/AppIcon.ico" "$VERSION" <<'NODE'
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const [payloadDir, outWxs, iconFile, version] = process.argv.slice(2);
let idCounter = 1;
const compIds = [];

function detGuid(seed) {
  const h = crypto.createHash('md5').update('fstech-cyber-lab:' + seed).digest('hex').toUpperCase();
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-A${h.slice(17, 20)}-${h.slice(20, 32)}`;
}

function esc(s) {
  return s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function walkDir(dir, relPrefix = '') {
  const entries = fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name));
  let xml = '';
  for (const ent of entries) {
    const full = path.join(dir, ent.name);
    const rel = relPrefix ? `${relPrefix}/${ent.name}` : ent.name;
    if (ent.isDirectory()) {
      const dirId = `DIR_${idCounter++}`;
      xml += `            <Directory Id="${dirId}" Name="${esc(ent.name)}">\n`;
      xml += walkDir(full, rel);
      xml += `            </Directory>\n`;
    } else if (ent.isFile()) {
      const compId = `CMP_${idCounter++}`;
      const fileId = `FIL_${idCounter++}`;
      compIds.push(compId);
      xml += `            <Component Id="${compId}" Guid="${detGuid(rel)}" Win64="yes">\n`;
      xml += `              <File Id="${fileId}" Name="${esc(ent.name)}" Source="${esc(full)}" KeyPath="yes" />\n`;
      xml += `            </Component>\n`;
    }
  }
  return xml;
}

const filesXml = walkDir(payloadDir);
const compRefs = compIds.map((id) => `      <ComponentRef Id="${id}" />`).join('\n');

const wxs = `<?xml version="1.0" encoding="utf-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product
    Id="*"
    Name="Cyber-Lab ${esc(version)}"
    Language="1033"
    Version="1.0.0.1"
    Manufacturer="Flyover Studio Tech (FS-Tech)"
    UpgradeCode="4C91E7A2-8B14-4F36-9D21-F57EC4C1AB01">

    <Package
      InstallerVersion="405"
      Compressed="yes"
      InstallScope="perMachine"
      Description="Cyber-Lab (Beta) — Local-First Hardware Lab, Firmware Forge, 2D PCB / 3D CAD, Vision Workbench &amp; EDU Grading" />

    <MajorUpgrade DowngradeErrorMessage="A newer version of Cyber-Lab is already installed." />
    <Media Id="1" Cabinet="cyber_lab.cab" EmbedCab="yes" />

    <Icon Id="CyberLabIcon.ico" SourceFile="${esc(iconFile)}" />
    <Property Id="ARPPRODUCTICON" Value="CyberLabIcon.ico" />
    <Property Id="ARPURLINFOABOUT" Value="https://fs-tech.io/cyber-lab" />

    <Directory Id="TARGETDIR" Name="SourceDir">
      <Directory Id="ProgramFiles64Folder">
        <Directory Id="CompanyFolder" Name="Flyover Studio Tech">
          <Directory Id="INSTALLFOLDER" Name="Cyber-Lab">
${filesXml}
          </Directory>
        </Directory>
      </Directory>
      <Directory Id="ProgramMenuFolder">
        <Directory Id="AppStartMenuFolder" Name="Cyber-Lab">
          <Component Id="CMP_StartMenu" Guid="4C91E7A2-8B14-4F36-9D21-F57EC4C1AB02" Win64="yes">
            <Shortcut
              Id="ShortcutApp"
              Name="Cyber-Lab"
              Description="Launch Cyber-Lab Native Hardware Lab"
              Target="[INSTALLFOLDER]CyberLab.exe"
              WorkingDirectory="INSTALLFOLDER"
              Icon="CyberLabIcon.ico" />
            <Shortcut
              Id="ShortcutServer"
              Name="Cyber-Lab Headless Server"
              Description="Launch Cyber-Lab Headless HTTP Server"
              Target="[INSTALLFOLDER]cyber-lab-server.cmd"
              WorkingDirectory="INSTALLFOLDER"
              Icon="CyberLabIcon.ico" />
            <Shortcut
              Id="ShortcutMcp"
              Name="Cyber-Lab MCP Server"
              Description="Launch Cyber-Lab AI Agent MCP Server"
              Target="[INSTALLFOLDER]cyber-lab-mcp.cmd"
              WorkingDirectory="INSTALLFOLDER"
              Icon="CyberLabIcon.ico" />
            <RemoveFolder Id="CleanStartMenu" On="uninstall" />
            <RegistryValue Root="HKCU" Key="Software\\FlyoverStudioTech\\CyberLab" Name="installed" Type="integer" Value="1" KeyPath="yes" />
          </Component>
        </Directory>
      </Directory>
    </Directory>

    <Feature Id="MainFeature" Title="Cyber-Lab" Level="1">
${compRefs}
      <ComponentRef Id="CMP_StartMenu" />
    </Feature>
  </Product>
</Wix>
`;

fs.writeFileSync(outWxs, wxs, 'utf8');
console.log('[Windows x64] Generated WiX manifest with', compIds.length, 'components');
NODE

wixl -a x64 -o "$MSI_OUT" "$WXS_GEN"

echo "=== [Windows x64] 8. Create Portable Windows x64 Archive (.zip) ==="
ZIP_OUT="$RELEASE_DIR/Cyber-Lab-${VERSION}-Windows-x64-Portable.zip"
rm -f "$ZIP_OUT"
(
  cd "$STAGE_DIR"
  PORT_DIR="Cyber-Lab-${VERSION}-Windows-x64"
  rm -rf "$PORT_DIR"
  cp -R payload "$PORT_DIR"
  # Enable portable data mode (.\data\ next to CyberLab.exe instead of %LOCALAPPDATA%)
  printf "Cyber-Lab Portable Data Mode — stores inventory.db, artifacts, backups and EDU data in .\\data\\\r\n" > "$PORT_DIR/portable.flag"
  zip -rq "$ZIP_OUT" "$PORT_DIR"
  rm -rf "$PORT_DIR"
)

echo "=== [Windows x64] 9. Verify outputs & write SHA256SUMS.txt ==="
(
  cd "$RELEASE_DIR"
  shasum -a 256 \
    "Cyber-Lab-${VERSION}-Windows-x64-Setup.exe" \
    "Cyber-Lab-${VERSION}-Windows-x64.msi" \
    "Cyber-Lab-${VERSION}-Windows-x64-Portable.zip" > SHA256SUMS.txt
)
msiinfo suminfo "$MSI_OUT" | head -n 12 || true
ls -lh "$EXE_OUT" "$MSI_OUT" "$ZIP_OUT"
cat "$RELEASE_DIR/SHA256SUMS.txt"
