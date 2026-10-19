# GRT Miller Stability: source and build

`src/` holds the plugin source. The original source was lost, so it was
recovered from the 1.0.0 Windows executable (PyInstaller, CPython 3.14) and
checked against its compiled bytecode: every code object matched
(plugin_main 21/21, miller_calc 16/16, grt_ipc 18/18). The comments are
reconstructions; the bytecode does not keep them. The 1.0.0 recovery is the
first commit, for diffing.

| File | Role |
|---|---|
| `src/plugin_main.py` | Entry point and Tkinter UI (`MillerStabilityPy --ipcport <port>` or `--ipcfile <socket>`) |
| `src/miller_calc.py` | Miller stability formula, velocity/atmosphere corrections, required twist |
| `src/grt_ipc.py` | JSON link back to GRT (TCP on Windows/macOS, Unix socket on Linux) |

## Build (Windows)

1. Install Python 3.12+ (python.org, with the `py` launcher).
2. In the repo folder:
   ```
   py -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   .venv\Scripts\pyinstaller --noconfirm --clean --onedir --windowed --name MillerStabilityPy --paths src src\plugin_main.py
   copy com.grt.plugin.xml dist\MillerStabilityPy\
   copy CHANGELOG.txt dist\MillerStabilityPy\
   xcopy /E /I media dist\MillerStabilityPy\media
   ```
3. Close GRT. Replace `%USERPROFILE%\GordonsReloadingTool\plugins\MillerStabilityPy`
   with `dist\MillerStabilityPy`, then start GRT.

## Build (macOS and Linux)

The manifest has `launch-macos` and `launch-linux` entries for these builds.

- **macOS:** `uv python install cpython-3.12-macos-aarch64-none`, then
  `./build-mac.sh arm64`. Output: `dist/osx-arm64/MillerStabilityPy`. For
  Intel, install Rosetta and `uv python install cpython-3.12-macos-x86_64-none`,
  then `./build-mac.sh x86_64`. Output: `dist/osx-x64/MillerStabilityPy`.
  uv's portable Python runs on macOS 11 and newer; don't ship a Homebrew
  Python build.
- **Linux x64:** `./build-linux.sh` (needs Docker). It builds in Debian
  bullseye (glibc 2.31), so it runs on Ubuntu 20.04 and newer. Output:
  `dist/linux-x64/MillerStabilityPy`. On Linux the host passes
  `--ipcfile <socket>`.

Tests: `python3 -I -m unittest discover -s tests`.

GRTMultiPlatform bundles these from its `bundled-plugins/<rid>` folder.

The plugin only runs when GRT or GRTMultiPlatform launches it. Starting the
exe directly shows a "launch it from GRT" message.
