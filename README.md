<p align="center">
  <img src="docs/logo.png" alt="SoT Map Analyzer logo" width="112">
</p>

<h1 align="center">SoT Map Analyzer</h1>

<p align="center">
  Hold up a treasure map in <b>Sea of Thieves</b>, press <kbd>F9</kbd>, and see which island it is.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows-2ff3e0?labelColor=0b1c22" alt="Platform: Windows">
  <img src="https://img.shields.io/badge/languages-24-2ff3e0?labelColor=0b1c22" alt="24 languages">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-ffb347?labelColor=0b1c22" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="#requirements">Requirements</a> ·
  <a href="#download-and-install">Download</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#is-it-safe">Is it safe?</a> ·
  <a href="#for-the-curious">For the curious</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <img src="docs/overlay.png" alt="Overlay showing Plunder Valley, grid G-16, Ancient Isles, with a marker on the world map" width="560">
  <br>
  <sub>Rendered from the program's overlay code for a recognized map. Not an in-game screenshot; the font may differ from Windows.</sub>
</p>

The tool runs in the background on Windows. When you press <kbd>F9</kbd>, it takes a screenshot of the
monitor the game is on, compares the map with all 76 island maps and shows the result in a small overlay:
island name, grid coordinate, region, a marker on the world map and a reference image of the island so you
can check the match yourself.

## Requirements

- Windows 10 or 11, 64-bit
- Sea of Thieves running on the same PC. The tool captures the whole monitor the game is on, so the map has
  to be visible on screen when you press <kbd>F9</kbd>.
- An internet connection for updates. Recognition works offline.

That is all. You do not need Python or anything else installed.

## Download and install

1. Get `SoT-Map-Analyzer.exe` from the [latest release](../../releases/latest).
2. Double-click it.

It installs itself, adds shortcuts to the Start menu and the desktop, and starts. You can delete the
downloaded file afterwards. Updates install on their own, so you only have to download it once.

> [!NOTE]
> The EXE is not code-signed, so Windows SmartScreen may warn you on first start.
> Click **More info**, then **Run anyway**.

## Usage

| Key | Action |
|---|---|
| <kbd>F9</kbd> | Analyze the treasure map you are holding up |
| <kbd>F10</kbd> | Show or hide your recent scans |
| <kbd>Shift</kbd>+<kbd>F10</kbd> | Move the overlay to the next screen |
| <kbd>Shift</kbd>+<kbd>F9</kbd> | Quit the analyzer |

After a short intro the tool has no window. The overlay appears in the top corner of the monitor to the
left of the game, or on the game monitor if there is no monitor to the left. It does not take focus from
the game, clicks go through it, and it disappears after 20 seconds.

> [!TIP]
> Hold the map so that it fills a good part of the screen. If the first capture is not conclusive, the
> tool takes up to two more and adds up the results.

If the match is still not clear after that, the overlay says so and does not show the island as certain.

After your second scan, the overlay also lists your last five islands below the result. Press <kbd>F10</kbd>
at any time to see them again, with their positions on the world map; press it once more to close the view.
If the overlay shows up on a screen you don't want, press <kbd>Shift</kbd>+<kbd>F10</kbd> until it is on the
right one. The tool remembers your choice.

The interface follows your Windows display language. All 24 official EU languages are included; any other
language falls back to English. Island and region names stay in English, as they are on the in-game map.

## Is it safe?

To find the game monitor, the tool reads the position of the "Sea of Thieves" window. The recognition
itself only uses a screenshot of that monitor. The tool does not read or change game memory or game files,
and it does not send any input to the game. Screenshots stay on your PC; nothing is uploaded.

The source code of the program is in this repository, so you can read what it does or run your own virus
scan on it.

## For the curious

The technical details. You do not need any of this to use the tool.

<details>
<summary>How the recognition works</summary>

<br>

1. Image features (SIFT) of all 76 island maps are computed in advance and shipped with the program.
2. When you press <kbd>F9</kbd>, the game monitor is captured and the same kind of features are extracted
   from the screenshot.
3. The features are matched against all islands, and the best candidates go through a geometry check that
   rejects lookalikes.
4. A match only counts as sure if it is far ahead of the second-best island. Otherwise the tool takes up to
   two more screenshots and adds up the scores.

</details>

<details>
<summary>Check that your download is genuine</summary>

<br>

Every release has a `SoT-Map-Analyzer.exe.sha256` file next to the EXE. To check that your download is
the file from the release, run this in PowerShell in your download folder and compare the result with the
hash in the `.sha256` file:

```powershell
Get-FileHash .\SoT-Map-Analyzer.exe -Algorithm SHA256
```

The built-in updater does the same check before it installs a new version.

</details>

<details>
<summary>Where it installs and what it stores</summary>

<br>

Everything lives in `%LOCALAPPDATA%\SoT-Map-Analyzer`: the program itself, `log.txt`, your screen choice in
`settings.json`, and the last uncertain screenshot in `debug\screenshot.png`. Your recent scans are only
kept while the tool is running. On start it asks GitHub whether there is a newer release of this
repository and downloads it if there is. That is the only thing it uses the internet for.

</details>

## FAQ

<details>
<summary>Is this allowed in Sea of Thieves?</summary>

<br>

The tool does not touch the game (see [Is it safe?](#is-it-safe)). Whether third-party tools are allowed
is up to Rare's terms; use it at your own discretion.

</details>

<details>
<summary>The overlay says the match is uncertain.</summary>

<br>

Hold the map larger and steadier and press <kbd>F9</kbd> again. The last uncertain screenshot is kept as
`debug\screenshot.png` in `%LOCALAPPDATA%\SoT-Map-Analyzer`. Please attach it if you report a problem.

</details>

<details>
<summary>The overlay appears on the wrong monitor.</summary>

<br>

The tool looks for the window titled "Sea of Thieves" and uses the monitor it is on. If it cannot find the
window, it uses the primary monitor. The overlay goes to the monitor to the left of the game, or onto the
game monitor if there is none. Press <kbd>Shift</kbd>+<kbd>F10</kbd> to move it to another screen. The choice
is kept after a restart.

</details>

<details>
<summary>An update did not install.</summary>

<br>

The update is skipped without a message if there is no internet connection or the checksum does not
match. The reason is written to `log.txt` in `%LOCALAPPDATA%\SoT-Map-Analyzer`. You can also quit the
analyzer with <kbd>Shift</kbd>+<kbd>F9</kbd>, download the latest EXE from the releases and start it. It
replaces the installed copy.

</details>

<details>
<summary>How do I uninstall it?</summary>

<br>

Quit the analyzer with <kbd>Shift</kbd>+<kbd>F9</kbd>, delete the folder `%LOCALAPPDATA%\SoT-Map-Analyzer`
and remove the two shortcuts from the desktop and the Start menu.

</details>

## Credits and license

The island data is made from the island maps of the [Sea of Thieves Wiki](https://seaofthieves.wiki.gg).

Released under the [MIT License](LICENSE).

---

<sub>This project is not affiliated with or endorsed by Rare or Microsoft. Sea of Thieves is a trademark of
Rare Ltd. and Microsoft Corporation.</sub>
