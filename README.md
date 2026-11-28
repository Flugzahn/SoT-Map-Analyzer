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
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-source--available-ffb347?labelColor=0b1c22" alt="License: source-available"></a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#requirements">Requirements</a> ·
  <a href="#download-and-install">Download</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#is-it-safe">Is it safe?</a> ·
  <a href="#for-the-curious">For the curious</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <img src="docs/overlay.png" alt="Overlay in the default Sonar look showing Plunder Valley, grid G-16, Ancient Isles, with a marker on the world map" width="560">
  <br>
  <sub>Rendered from the program's overlay code for a recognized map. Not an in-game screenshot; the font may differ from Windows.</sub>
</p>

The tool runs in the background on Windows. When you press <kbd>F9</kbd>, it takes a screenshot of the
monitor the game is on, compares the map with all 76 island maps and shows the result in a small overlay:
island name, grid coordinate, region, a marker on the world map and a reference image of the island so you
can check the match yourself.

## Features

- **One key.** Hold up the map, press <kbd>F9</kbd>, read the island and its grid coordinate. Most scans
  take about a fifth of a second.
- **All 76 islands**, including the small ones that look alike. If the tool is not sure, it says so instead
  of guessing.
- **The menu on F10.** Your last five islands and their route on the world map, every key, and what is
  set right now. It stays open until you press <kbd>F10</kbd> again.
- **Eight looks.** Press <kbd>Ctrl</kbd>+<kbd>F10</kbd>, see them all at once and pick the overlay style you
  like with one key or one click, from the classic scanner to a parchment sea chart. Sounds are optional.
- **Stays out of the way.** No window, no focus stealing, clicks go through the overlay. It sits in the
  notification area until you need it.
- **Installs, updates and uninstalls itself.** Nothing to configure.
- **24 languages**, picked from your Windows display language.

<p align="center">
  <img src="docs/history.png" alt="The F10 menu in the Sonar look: five recent islands with grid coordinates and times, their route on the world map, a bar with all keys and a status line" width="560">
  <br>
  <sub>The menu (<kbd>F10</kbd>) in the Sonar look. Rendered from the program's drawing code; not an in-game screenshot.</sub>
</p>

## Requirements

- Windows 10 or 11, 64-bit
- Sea of Thieves running on the same PC. The tool captures the whole monitor the game is on, so the map has
  to be visible on screen when you press <kbd>F9</kbd>.
- An internet connection for updates. Recognition works offline.

That is all. You do not need Python or anything else installed.

## Download and install

1. Get `SoT-Map-Analyzer-Setup.exe` from the [latest release](../../releases/latest).
2. Double-click it and follow the two steps.

<p align="center">
  <img src="docs/setup-1.png" alt="First page of the setup wizard" width="380">
  <img src="docs/setup-2.png" alt="Last page of the setup wizard with the option to start the tool" width="380">
</p>

The setup needs no administrator rights. It adds a shortcut to the Start menu and, unless you untick it,
one to the desktop, and starts the tool. Updates install on their own, so you only have to download it once.

Prefer a single file? The release also has `SoT-Map-Analyzer.exe`. It is the same program without the
wizard: double-click it and it installs itself the same way.

> [!NOTE]
> The files are not code-signed, so Windows SmartScreen may warn you on first start.
> Click **More info**, then **Run anyway**.

## Usage

| Key | Action |
|---|---|
| <kbd>F9</kbd> | Analyze the treasure map you are holding up |
| <kbd>Ctrl</kbd>+<kbd>F9</kbd> | Show or hide your last result again |
| <kbd>F10</kbd> | Show or hide the menu: recent scans, all keys, current settings |
| <kbd>Shift</kbd>+<kbd>F10</kbd> | Move the overlay to the next screen |
| <kbd>Ctrl</kbd>+<kbd>F10</kbd> | Choose a look: shows all looks, then <kbd>Ctrl</kbd>+<kbd>F1</kbd> to <kbd>Ctrl</kbd>+<kbd>F8</kbd> or a click picks one |
| <kbd>Shift</kbd>+<kbd>F9</kbd> | Quit the analyzer |

Only <kbd>F9</kbd> takes a screenshot. All other keys just show, hide or move the overlay.

After a short intro the tool has no window. The overlay appears in the top corner of the monitor to the
left of the game, or on the game monitor if there is no monitor to the left. It does not take focus from
the game, clicks go through it, and it disappears after 20 seconds.

> [!TIP]
> Hold the map so that it fills a good part of the screen. If the first capture is not conclusive, the
> tool takes up to two more and adds up the results.

If the match is still not clear after that, the overlay says so and does not show the island as certain.

### The icon in the notification area

While the tool runs, its icon sits in the notification area of the taskbar (on Windows 11 it may be under
"Show hidden icons"). Right-click it for your last result, the menu, the overlay screen, the look, sounds,
notifications, collecting screenshots, Uninstall and Quit. A left click shows or hides the menu.

<p align="center">
  <img src="docs/tray.png" alt="Right-click menu of the icon: last result, menu, next screen, look, sounds, notifications, collect screenshots, uninstall, quit" width="288">
  &nbsp;&nbsp;
  <img src="docs/notification.png" alt="Windows notification: SoT Map Analyzer is running in the background, F9 scans a map, F10 opens the menu" width="364">
</p>

Short, silent notifications tell you when the tool is ready, closed or updated. You can switch them off in
the same menu.

### The menu

Press <kbd>F10</kbd> to see the program: your last five islands with their route on the world map, a bar
with every key, and a status line with the look, the overlay screen, sounds and the version. The menu stays
open until you press <kbd>F10</kbd> again, so you can keep it on screen while you sail. A scan with
<kbd>F9</kbd> shows its result as usual and then returns to the menu.

After your second scan, the result card also lists your last five islands. To see the result card of your
last scan again without taking a new screenshot, press <kbd>Ctrl</kbd>+<kbd>F9</kbd>.

### Which screen

The overlay appears on the screen next to the game, in the corner that faces it, so the game itself stays clear.
Press <kbd>Shift</kbd>+<kbd>F10</kbd> (or choose **Move overlay to next screen** in the tray menu) to step
through the choices: automatic, each of your screens from left to right, and the game screen itself. A short
message on the overlay names the screen you picked, and the tool remembers it for the next start. If the
overlay sits on the game screen, it hides while <kbd>F9</kbd> takes the screenshot.

<p align="center">
  <img src="docs/screens.png" alt="Diagram: the overlay on the second screen next to the game screen, in the corner facing the game" width="800">
  <br>
  <sub>Diagram of the screen choice, drawn for this page. The overlay in it is rendered from the program's drawing code.</sub>
</p>

### Looks

The overlay and the intro come in eight looks. Sonar is the default. Press <kbd>Ctrl</kbd>+<kbd>F10</kbd> and
a panel with all of them opens next to the overlay, in a grid of four by two. It stands a few pixels off the
overlay's edge, top edges level, and two bridges with clamps reach across the gap to hold on to it. Each tile
is a small result in its own look's colours and fonts, with its key; the panel and the bridges take the colours
of the look that is active. The panel moves with the overlay to another screen. If nothing was on screen, the
menu opens with it, so you see the looks on real content, and closes again with it. On screens too narrow for
the grid beside the overlay (below 1310 pixels) it turns into two columns of four. Pick
one with a single key, <kbd>Ctrl</kbd>+<kbd>F1</kbd> for the first up to <kbd>Ctrl</kbd>+<kbd>F8</kbd> for the
eighth, or click it. The new look applies at once and the panel stays open, so you can try the next one;
<kbd>Ctrl</kbd>+<kbd>F10</kbd> again steps to the next look. <kbd>F10</kbd> closes the panel, and it closes by
itself after 8 seconds without a key or click. If the menu or a result was on screen, it is there again in
the new look. You can also right-click the tray icon and pick a look under **Look**. Your choice is
remembered; the intro uses it from the next start.

The panel never takes the focus from the game. It is the only window of the tool you can click; a click on
the bridges goes through to the game, and the <kbd>Ctrl</kbd>+<kbd>F1</kbd> to <kbd>Ctrl</kbd>+<kbd>F8</kbd>
keys do nothing while the panel is closed.

<p align="center">
  <img src="docs/look-picker.png" alt="The look picker docked to the left of the F10 menu in the Sonar look: eight tiles in two rows, each a small result in the colours and fonts of its look with its key from Ctrl+F1 to Ctrl+F8, Sonar marked as active, and two cyan bridges across the gap to the menu" width="800">
  <br>
  <sub>The look picker (<kbd>Ctrl</kbd>+<kbd>F10</kbd>) next to the menu, taken from a screenshot of the running program on Windows; the desktop around the two windows is filled in.</sub>
</p>
 Classic is the original look; it also steps in for the rest of a session if a look ever
fails. Each look except Classic has its own short sounds: they are off until you tick **Sounds** in
the same menu.

<p align="center">
  <img src="docs/looks.png" alt="The same result, Plunder Valley at G-16, in all eight looks: Classic, Sonar, Sea Chart, Spyglass, Cipher, Impact, Mono and Deep Sea" width="900">
  <br>
  <sub>The same scan in all eight looks. Rendered from each look's drawing code on a test bench with substitute
  fonts; not in-game screenshots. On Windows the fonts look slightly different.</sub>
</p>

Each look on its own, with the same result (click an image to see it full size):

<table>
  <tr>
    <td align="center"><img src="docs/look-classic.png" alt="Classic look: result card for Plunder Valley, G-16" width="200"><br><b>Classic</b></td>
    <td align="center"><img src="docs/look-sonar.png" alt="Sonar look: result card for Plunder Valley, G-16" width="200"><br><b>Sonar</b> (default)</td>
    <td align="center"><img src="docs/look-sea_chart.png" alt="Sea Chart look: result card for Plunder Valley, G-16" width="200"><br><b>Sea Chart</b></td>
    <td align="center"><img src="docs/look-spyglass.png" alt="Spyglass look: result card for Plunder Valley, G-16" width="200"><br><b>Spyglass</b></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/look-cipher.png" alt="Cipher look: result card for Plunder Valley, G-16" width="200"><br><b>Cipher</b></td>
    <td align="center"><img src="docs/look-impact.png" alt="Impact look: result card for Plunder Valley, G-16" width="200"><br><b>Impact</b></td>
    <td align="center"><img src="docs/look-mono.png" alt="Mono look: result card for Plunder Valley, G-16" width="200"><br><b>Mono</b></td>
    <td align="center"><img src="docs/look-deep_sea.png" alt="Deep Sea look: result card for Plunder Valley, G-16" width="200"><br><b>Deep Sea</b></td>
  </tr>
</table>

The interface follows your Windows display language. All 24 official EU languages are included; any other
language falls back to English. Island and region names stay in English, as they are on the in-game map.

### Collecting screenshots

Off until you switch it on. If you tick **Collect screenshots** in the tray menu, every scan with
<kbd>F9</kbd> also keeps the screenshot it takes anyway: as a PNG in `Pictures\SoT Map Analyzer` in your
user folder, with one line per picture in `index.csv` (time, file, the island it recognized or nothing,
sure or not, resolution, language). Recognition and the overlay work exactly as before. **Open screenshot
folder** in the same menu opens the folder.

- A screenshot shows your whole game monitor, including anything on it such as chat messages or names.
- While collecting is on, the status line of the menu (<kbd>F10</kbd>) says so and counts the pictures, and
  the ready notification mentions it.
- It stops by itself after 300 pictures or 1 GB, or if the folder cannot be written, and tells you with a
  notification.
- Nothing is uploaded. The pictures stay in that folder until you delete them; uninstalling the tool does
  not delete them.

## Is it safe?

To find the game monitor, the tool reads the position of the "Sea of Thieves" window. The recognition
itself only uses a screenshot of that monitor. The tool does not read or change game memory or game files,
and it does not send any input to the game. Screenshots stay on your PC; nothing is uploaded.

If you like, you can check the downloaded file yourself on VirusTotal. A few engines occasionally flag
unsigned programs built with PyInstaller by mistake, even when they are harmless.

The source code of the program is in this repository, so you can read what it does or run your own scan.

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

The SHA256 of each file is listed in the download table of its release. To check that your download is the
file from the release, run this in PowerShell in your download folder and compare the result with the hash
in that table:

```powershell
Get-FileHash .\SoT-Map-Analyzer-Setup.exe -Algorithm SHA256
```

The built-in updater does the same check before it installs a new version.

</details>

<details>
<summary>Where it installs and what it stores</summary>

<br>

Everything lives in `%LOCALAPPDATA%\SoT-Map-Analyzer`: the program itself, `log.txt`, your settings in
`settings.json`, and the last uncertain screenshot in `debug\screenshot.png`. Your recent scans are only
kept while the tool is running. Collected screenshots, if you switch collecting on, go to
`Pictures\SoT Map Analyzer` instead (see [Collecting screenshots](#collecting-screenshots)). On start it asks GitHub whether there is a newer release of this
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
<summary>How do I know it is running?</summary>

<br>

Look for its icon in the notification area of the taskbar and hover over it to see the version and whether
it is ready. If you start the tool again while it is running, it tells you so and does not open a second copy.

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
analyzer with <kbd>Shift</kbd>+<kbd>F9</kbd>, download the latest setup from the releases and run it. It
replaces the installed copy and keeps your settings.

</details>

<details>
<summary>How do I uninstall it?</summary>

<br>

Right-click the icon in the notification area and choose **Uninstall...**, or use **Installed apps** in the
Windows settings. Both remove the program, its settings, its log and its shortcuts. Screenshots you chose
to collect stay in `Pictures\SoT Map Analyzer`; delete that folder yourself if you no longer want them.

</details>

## Credits and license

The island data is made from the island maps of the [Sea of Thieves Wiki](https://seaofthieves.wiki.gg).

SoT Map Analyzer is free to use, and its source is open to read. It is the author's own work: you may not
change it or publish your own version. The details are in the [license](LICENSE). The released program files include
third-party libraries under their own licenses; the license texts are in `THIRD-PARTY-NOTICES.txt`, which
is packed into the program and placed in the program folder when it starts.

## Contributing

Ideas, bug reports and fixes are welcome. Open an issue, or fork the repository and send a pull request.
A change becomes part of the tool once the author has reviewed and accepted it.

---

<sub>This project is not affiliated with or endorsed by Rare or Microsoft. Sea of Thieves is a trademark of
the Microsoft group of companies.</sub>
