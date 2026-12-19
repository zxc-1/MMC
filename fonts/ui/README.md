# Interface fonts

All platforms (Windows, macOS, and Linux) load and render with the bundled
Frex Sans GB 1.100, Inter 4.1, and DejaVu Sans Mono 2.35 typefaces so UI text,
readouts, slashed-zero identifiers, and Matplotlib charts match the V4 design
specification identically without depending on OS default dialog fonts.

They are registered privately with Qt and Matplotlib at startup; no system font
installation or network access is required.

All bundled families retain their unmodified upstream binaries and open-source
licenses (`FrexSansGB-LICENSE.txt` and `Inter-LICENSE.txt` under SIL Open Font
License 1.1; `DejaVu-LICENSE.txt` under Bitstream Vera / Public Domain). Source
URLs and SHA-256 hashes are recorded in `manifest.json`.

- Frex Sans GB: https://gitee.com/NightFurySL2001/flex-sc
- Inter: https://github.com/rsms/inter/releases/tag/v4.1
- DejaVu Sans Mono: https://dejavu-fonts.github.io/

The startup log records the selected UI and graph families. If font files cannot
be loaded, it records their paths and the explicit installed fallback families.
