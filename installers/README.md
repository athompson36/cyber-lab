# Cyber-Lab Native Windows x64 Packaging

Builds a self-contained **Windows 10/11 x64** distribution of Cyber-Lab with zero external Python or Node.js requirements:

- **`CyberLab.exe`** — Native Windows x64 PE32+ GUI host compiled in Rust (`x86_64-pc-windows-msvc`) with embedded Concept 1 multi-resolution `.ico`, PE VersionInfo, Win32 Job Object (`KILL_ON_JOB_CLOSE`), `CREATE_NO_WINDOW` child management, writable `%LOCALAPPDATA%\FS-Tech\Cyber-Lab\` data seeding (or `.\data\` in Portable mode), and Microsoft Edge/Chrome frameless desktop window mode.
- **Embedded Python 3.12 x64 Runtime** — Official Python 3.12.8 Windows embeddable distribution preloaded with Windows x64 wheels (`flask`, `waitress`, `pyyaml`, `pyserial`, `esptool`, `pypdf`, `pillow`, `openai`, `redis`).
- **Bundled Node.js x64 + MCP Server** — `cyber-lab-mcp.cmd` runs a single-file esbuild bundle of `mcp-server` with zero external Node installation.
- **Three Release Artifacts (`release/`):**
  1. `Cyber-Lab-1.0.0-beta.1-Windows-x64-Setup.exe` — NSIS Modern UI 2 Guided Setup Wizard
  2. `Cyber-Lab-1.0.0-beta.1-Windows-x64.msi` — Enterprise MSI Installer (`wixl -a x64`, `msiexec /qn` ready)
  3. `Cyber-Lab-1.0.0-beta.1-Windows-x64-Portable.zip` — Zero-install Portable Archive (`portable.flag` enabled)

## Build Prerequisites (macOS Cross-Build)

```bash
brew install nsis msitools llvm
rustup target add x86_64-pc-windows-msvc
cargo install cargo-xwin
```

## Build Command

```bash
chmod +x installers/scripts/build-windows.sh
bash installers/scripts/build-windows.sh
```
