# Interface fonts

Windows and Linux use the bundled Inter 4.1 and Source Han Sans CN 2.005 fonts.
They are registered privately with Qt and Matplotlib at startup; no system font
installation or network access is required. Regular, medium and bold weights are
included, with Inter semibold for headings.

macOS uses its installed San Francisco and PingFang SC fonts. Apple font files
are not included in this repository or the Windows package.

Both bundled families retain their unmodified upstream binaries and SIL Open
Font License 1.1. Copyright notices and licenses are in this directory. Source
URLs and SHA-256 hashes are recorded in `manifest.json`.

- Inter: https://github.com/rsms/inter/releases/tag/v4.1
- Source Han Sans: https://github.com/adobe-fonts/source-han-sans/releases/tag/2.005R

The startup log records the selected UI and graph families. If font files cannot
be loaded, it records their paths and the explicit installed fallback families.
