# Third-party notices

Compago uses the following third-party components. Each is licensed under its own terms,
not under Compago's license.

## Shipped with the app (requirements.txt, bundled into the Setup)

| Component | Version | License | Project |
|---|---|---|---|
| PySide6 / Qt for Python (incl. Qt 6 libraries) | 6.12.0 | LGPL-3.0 (also available under GPL / commercial) | https://www.qt.io/qt-for-python |
| psutil | 7.2.2 | BSD-3-Clause | https://github.com/giampaolo/psutil |
| anthropic (Claude Python SDK) and its dependencies (httpx, pydantic, anyio, …) | 2.17.0 | MIT (dependencies: MIT / BSD / Apache-2.0) | https://github.com/anthropics/anthropic-sdk-python |
| Python runtime (bundled by PyInstaller) | 3.12 | PSF License | https://www.python.org |
| keyring and its dependencies (SecretStorage, jeepney, cryptography, jaraco.*) – Linux AppImage only | 25.7.0 | MIT (cryptography: Apache-2.0 / BSD) | https://github.com/jaraco/keyring |
| Monocraft font (Regular, Bold – `compago/assets/fonts/`, licence text next to it) | 4.2.1 | SIL Open Font License 1.1 | https://github.com/IdreesInc/Monocraft |
| Geist font (variable – `compago/assets/fonts/`, licence text next to it) | Google Fonts build, 2024 | SIL Open Font License 1.1 | https://github.com/vercel/geist-font |
| Geist Mono font (variable – `compago/assets/fonts/GeistMono-Variable.ttf`, same licence text as Geist) | npm `geist` 1.10.0 | SIL Open Font License 1.1 | https://github.com/vercel/geist-font |
| Phosphor Icons (SVG – `compago/assets/symbols/`, licence text next to them) | 2.x (@phosphor-icons/core) | MIT | https://github.com/phosphor-icons/core |
| Unbounded font (variable – `compago/assets/fonts/`, licence text next to it) | Google Fonts build, 2022 | SIL Open Font License 1.1 | https://github.com/googlefonts/unbounded |

### Qt / PySide6 (LGPL-3.0)

The Setup ships the Qt and PySide6 libraries as separate, unmodified DLL/PYD files in the
installation folder (PyInstaller "one-folder" build), so users can replace them with their
own builds. The LGPL-3.0 text: https://www.gnu.org/licenses/lgpl-3.0.html. The Qt source
code is available at https://download.qt.io/official_releases/qt/ and the PySide6 source at
https://code.qt.io/cgit/pyside/pyside-setup.git/.

## Only used to build or test (not shipped as source)

| Component | License | Project |
|---|---|---|
| PyInstaller (bootloader is included in Compago.exe) | GPL-2.0 with bootloader exception – allows distributing the built app under any license | https://pyinstaller.org |
| Inno Setup (builds the Setup.exe) | Inno Setup License (free, also for commercial use) | https://jrsoftware.org/isinfo.php |
| appimagetool and the AppImage runtime (the runtime is part of the Linux AppImage) | MIT | https://github.com/AppImage/appimagetool |

## Services Compago can talk to (only when the user connects them)

YouTube Data API / Google OAuth, Anthropic API, Ollama (local), OBS Studio
(obs-websocket v5) and installed video editors. Compago ships no keys or client files for
these; every user enters their own. Names and trademarks belong to their owners.

## Own content

- **Quotes** (`compago/data/compago_quotes_multilingual.json`): 150 short sayings written
  for Compago (type `original`, no authors), see `docs/compago_quotes_validation.md`.
- **Greetings** (`compago/data/greetings.json`) and the **logo** (`compago/assets/brand/`)
  were made for Compago.
