<p align="center">
  <img src="docs/logo.png" alt="SoT Map Analyzer logo" width="112">
</p>

<h1 align="center">SoT Map Analyzer</h1>

<p align="center">
  Hold up a treasure map in <b>Sea of Thieves</b>, press <kbd>F9</kbd>, and a small overlay next to the
  game names the island, its grid square and its region.
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/badge/Download-Windows%2010%20%26%2011-2ff3e0?style=for-the-badge&labelColor=0b1c22" alt="Download for Windows 10 and 11"></a>
</p>

<p align="center">
  <b>76 islands · 24 languages · 8 skins · works offline</b><br>
  <sub>Recognized the right island in 608 of 608 simulated test scans, from 720p to 4K (<a href="#how-well-it-recognizes">how we tested</a>)</sub>
</p>

<p align="center">
  <img src="docs/demo.webp" alt="A treasure map is held up in Sea of Thieves and the overlay names Crook's Hollow at M-16, followed by the menu, the history page with its route, a quick run through the skins and the same result in the Cipher skin." width="720">
  <br>
  <sub><i>Real in-game footage.</i></sub>
</p>

<p align="center">
  <img src="docs/overlay.png" alt="Overlay in the default Sonar skin showing Plunder Valley, grid G-16, Ancient Isles, with a marker on the world map" width="560">
  <br>
  <sub>Rendered from the program's overlay code for a recognized map. Not an in-game screenshot; the font may differ from Windows.</sub>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#download-and-install">Download</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#is-it-safe">Is it safe?</a> ·
  <a href="#faq">FAQ</a>
</p>

The tool runs in the background on Windows. When you press <kbd>F9</kbd>, it takes a screenshot of the
monitor the game is on, compares the map with all 76 island maps and shows the result in a small overlay:
island name, grid coordinate, region, a marker on the world map and a reference image of the island so you
can check the match yourself.

<a id="features"></a>

## ✨ Features

- 🎯 **One key.** Hold up the map, press <kbd>F9</kbd>, read the island and its grid coordinate. Most scans
  take about a fifth of a second.
- 🗺️ **All 76 islands**, including the small ones that look alike. If the tool is not sure, it says so instead
  of guessing.
- 📜 **The menu on F10.** History, skin, screen, position and sounds, operated with <kbd>Shift</kbd> and the
  arrow keys. The history collects up to 10 islands and sorts them oldest first, newest first or as the
  fastest route, with the line drawn on the world map.
- 🎨 **Eight skins.** Press <kbd>Ctrl</kbd>+<kbd>F10</kbd>, see them all at once and pick the overlay style you
  like with one key or one click, from the classic scanner to a parchment sea chart. Sounds are optional.
- 📌 **Put it where you want.** Move the overlay anywhere on a screen; the tool remembers the spot for each
  screen.
- 👻 **Stays out of the way.** No window, no focus stealing, clicks go through the overlay. It sits in the
  notification area until you need it.
- 🔄 **Installs, updates and uninstalls itself.** Nothing to configure.
- 🌍 **24 languages**, picked from your Windows display language.

<p align="center">
  <img src="docs/history.png" alt="The history page in the Sonar skin: eight islands with numbers, grid squares and times, sorted as the fastest route, and their line on the world map" width="560">
  <br>
  <sub>The history in the Sonar skin, sorted as the fastest route. Rendered from the program's drawing code; not an in-game screenshot.</sub>
</p>

<a id="requirements"></a>

## 💻 Requirements

- Windows 10 or 11, 64-bit
- Sea of Thieves running on the same PC. The tool captures the whole monitor the game is on, so the map has
  to be visible on screen when you press <kbd>F9</kbd>.
- An internet connection for updates. Recognition works offline.

That is all. You do not need Python or anything else installed.

<a id="download-and-install"></a>

## ⬇️ Download and install

1. Get `SoT-Map-Analyzer-Setup.exe` from the [latest release](../../releases/latest). It is the only file there.
2. Double-click it and follow the two steps.

<p align="center">
  <img src="docs/setup-1.png" alt="First page of the setup wizard" width="380">
  <img src="docs/setup-2.png" alt="Last page of the setup wizard with the option to start the tool" width="380">
</p>

The setup needs no administrator rights. It adds a shortcut to the Start menu and, unless you untick it,
one to the desktop, and starts the tool. Updates install on their own, so you only have to download it once.

> [!NOTE]
> The setup is not code-signed, so Windows SmartScreen may warn you when you run it.
> Click **More info**, then **Run anyway**. [Is it safe?](#is-it-safe) explains why and how to check the file.

<a id="usage"></a>

## 🎮 Usage

| Key | Action |
|---|---|
| <kbd>F9</kbd> | Analyze the treasure map you are holding up |
| <kbd>Ctrl</kbd>+<kbd>F9</kbd> | Switch between your last result and the menu |
| <kbd>F10</kbd> | Show the menu: history, skin, screen, position, sounds, all keys. Closes the menu or the result that is open; while you move the overlay it means done |
| <kbd>Shift</kbd>+<kbd>F10</kbd> | Change the display screen |
| <kbd>Ctrl</kbd>+<kbd>F10</kbd> | Choose a skin: shows all skins, then <kbd>Ctrl</kbd>+<kbd>F1</kbd> to <kbd>Ctrl</kbd>+<kbd>F8</kbd> or a click picks one |
| <kbd>Shift</kbd>+<kbd>↑</kbd> / <kbd>Shift</kbd>+<kbd>↓</kbd> | Select the item above or below (only while the menu is open) |
| <kbd>Shift</kbd>+<kbd>→</kbd> | Open or switch the selected item (only while the menu is open) |
| <kbd>Shift</kbd>+<kbd>←</kbd> | Go back; in the menu itself, close it (only while the menu is open) |

"The menu" includes its pages and the skin picker. The tool takes no key away from the game.
To quit, right-click the [icon in the notification area](#the-icon-in-the-notification-area) and choose **Quit**.

Only <kbd>F9</kbd> takes a screenshot. All other keys just show, hide, switch or move the overlay.

After a short intro the tool has no window. The overlay appears in the top corner of the monitor to the
left of the game, or on the game monitor if there is no monitor to the left. It does not take focus from
the game and clicks go through it. A result stays until you close it with <kbd>F10</kbd>,
switch to the menu or scan again;
messages disappear after a short time.

> [!TIP]
> Hold the map so that it fills a good part of the screen. If the first capture is not conclusive, the
> tool takes up to two more and adds up the results.

If the match is still not clear after that, the overlay says so and does not show the island as certain.

### The icon in the notification area

While the tool runs, its icon sits in the notification area of the taskbar (on Windows 11 it may be under
"Show hidden icons"). Right-click it for your last result, the menu, the display screen, the skin, sounds,
notifications, collecting screenshots, Uninstall and Quit. A left click shows or hides the menu.

<p align="center">
  <img src="docs/tray.png" alt="Right-click menu of the icon: last result, menu, change display screen, skin, sounds, notifications, collect screenshots, uninstall, quit" width="263">
  &nbsp;&nbsp;
  <img src="docs/notification.png" alt="Windows notification: SoT Map Analyzer is running in the background, F9 scans a map, F10 opens the menu" width="364">
</p>

Short, silent notifications tell you when the tool is ready, closed or updated. You can switch them off in
the same menu.

### The menu

Press <kbd>F10</kbd> to open the menu. It stays open until you press <kbd>F10</kbd> again, so you can keep it
on screen while you sail. <kbd>Shift</kbd>+<kbd>↑</kbd> and <kbd>Shift</kbd>+<kbd>↓</kbd> select one of its five
items, <kbd>Shift</kbd>+<kbd>→</kbd> opens or switches it and <kbd>Shift</kbd>+<kbd>←</kbd> goes back.

- **Show history** opens your collected islands.
- **Skin** opens the [skin picker](#skins). There <kbd>Shift</kbd>+<kbd>↑</kbd> and <kbd>Shift</kbd>+<kbd>↓</kbd>
  go through the skins.
- **Change display screen** steps to the next choice, see [Which screen](#which-screen).
- **Move overlay** lets you put the overlay somewhere else, see [Move the overlay](#move-the-overlay).
- **Sounds** switches them on or off.

<p align="center">
  <img src="docs/menu.png" alt="The F10 menu in the Sonar skin with its five items Show history, Skin, Change display screen, Move overlay and Sounds, each with its current value, and the keys" width="560">
  <br>
  <sub>The menu (<kbd>F10</kbd>) in the Sonar skin. Rendered from the program's drawing code; not an in-game screenshot.</sub>
</p>

A scan with <kbd>F9</kbd> replaces the menu with the result, which stays until you press <kbd>F10</kbd> or scan
again. <kbd>Ctrl</kbd>+<kbd>F9</kbd> switches between your last result and the menu, without a new screenshot.

### The history

Every island the tool is sure about goes into the history. Uncertain matches stay out, and an island you scan
twice is listed once. The history holds 10 islands. When it is full, the result says so and the island is not
added; clear the history to start over.

**Sort** switches between oldest first, newest first and fastest route, the shortest line through all
islands in it. The numbers and the line on the world map follow the order you picked, and the tool
remembers it. The tool does not know where your ship is, so the route starts at whichever of its two ends
you scanned first.

**Clear history** asks twice before it removes anything. The history survives a restart and an update.

### Which screen

The overlay appears on the screen next to the game, in the corner that faces it, so the game itself stays clear.
Press <kbd>Shift</kbd>+<kbd>F10</kbd> (or choose **Change display screen** in the menu or the tray menu) to step
through the choices: automatic, each of your screens from left to right, and the game screen itself. A short
message on the overlay names the screen you picked, and the tool remembers it for the next start. If the
overlay sits on the game screen, it hides while <kbd>F9</kbd> takes the screenshot.

<p align="center">
  <img src="docs/screens.png" alt="Diagram: the overlay on the second screen next to the game screen, in the corner facing the game" width="800">
  <br>
  <sub>Diagram of the screen choice, drawn for this page. The overlay in it is rendered from the program's drawing code.</sub>
</p>

### Move the overlay

Open the menu with <kbd>F10</kbd>, select **Move overlay** and press <kbd>Shift</kbd>+<kbd>→</kbd>. Now
<kbd>Shift</kbd> with <kbd>↑</kbd>, <kbd>↓</kbd>, <kbd>←</kbd> or <kbd>→</kbd> moves the overlay; hold the keys
and it goes faster. You can also drag it with the mouse if the game does not hold the pointer. On this page
<kbd>F10</kbd> means done: it ends the moving, and then <kbd>Shift</kbd>+<kbd>→</kbd> on **Save position** keeps
the new spot. **Cancel** puts the overlay back where it was, and so does leaving the page any other way.
**Reset position** returns it to its usual corner.

The spot is remembered for each screen, and the overlay always stays completely visible. It only takes clicks
while this page is open; the rest of the time they go through to the game.

### Skins

The overlay and the intro come in eight skins. Sonar is the default. Press <kbd>Ctrl</kbd>+<kbd>F10</kbd> and
a panel with all of them opens next to the overlay, in a grid of four by two. It stands a few pixels off the
overlay's edge, top edges level, and two bridges with clamps reach across the gap to hold on to it. Each tile
is a small result in its own skin's colours and fonts, with its key; the panel and the bridges take the colours
of the skin that is active. The panel moves with the overlay to another screen. If nothing was on screen, the
menu opens with it, so you see the skins on real content, and closes again with it. On screens too narrow for
the grid beside the overlay (below 1310 pixels) it turns into two columns of four. Pick
one with a single key, <kbd>Ctrl</kbd>+<kbd>F1</kbd> for the first up to <kbd>Ctrl</kbd>+<kbd>F8</kbd> for the
eighth, or click it. The new skin applies at once and the panel stays open, so you can try the next one;
<kbd>Ctrl</kbd>+<kbd>F10</kbd> again steps to the next skin. <kbd>F10</kbd> closes the panel, and it closes by
itself after 8 seconds without a key or click. If the menu or a result was on screen, it is there again in
the new skin. You can also right-click the tray icon and pick a skin under **Skin**. Your choice is
remembered; the intro uses it from the next start.

The panel never takes the focus from the game. It is the only window of the tool you can click; a click on
the bridges goes through to the game, and the <kbd>Ctrl</kbd>+<kbd>F1</kbd> to <kbd>Ctrl</kbd>+<kbd>F8</kbd>
keys do nothing while the panel is closed.

<p align="center">
  <img src="docs/look-picker.png" alt="The skin picker docked to the left of the F10 menu in the Sonar skin: eight tiles in two rows, each a small result in the colours and fonts of its skin with its key from Ctrl+F1 to Ctrl+F8, Sonar marked as active, and two cyan bridges across the gap to the menu" width="800">
  <br>
  <sub>The skin picker (<kbd>Ctrl</kbd>+<kbd>F10</kbd>) next to the menu, taken from a screenshot of the running program on Windows.</sub>
</p>

Classic is the original skin; it also steps in for the rest of a session if a skin ever
fails. Each skin except Classic has its own short sounds: they are off until you tick **Sounds** in
the same menu.

<p align="center">
  <img src="docs/looks.png" alt="The same result, Plunder Valley at G-16, in all eight skins: Classic, Sonar, Sea Chart, Spyglass, Cipher, Impact, Mono and Deep Sea" width="900">
  <br>
  <sub>The same scan in all eight skins. Rendered from each skin's drawing code on a test bench with substitute
  fonts; not in-game screenshots. On Windows the fonts look slightly different.</sub>
</p>

Each skin on its own, with the same result (click an image to see it full size):

<table>
  <tr>
    <td align="center"><img src="docs/look-classic.png" alt="Classic skin: result card for Plunder Valley, G-16" width="200"><br><b>Classic</b></td>
    <td align="center"><img src="docs/look-sonar.png" alt="Sonar skin: result card for Plunder Valley, G-16" width="200"><br><b>Sonar</b> (default)</td>
    <td align="center"><img src="docs/look-sea_chart.png" alt="Sea Chart skin: result card for Plunder Valley, G-16" width="200"><br><b>Sea Chart</b></td>
    <td align="center"><img src="docs/look-spyglass.png" alt="Spyglass skin: result card for Plunder Valley, G-16" width="200"><br><b>Spyglass</b></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/look-cipher.png" alt="Cipher skin: result card for Plunder Valley, G-16" width="200"><br><b>Cipher</b></td>
    <td align="center"><img src="docs/look-impact.png" alt="Impact skin: result card for Plunder Valley, G-16" width="200"><br><b>Impact</b></td>
    <td align="center"><img src="docs/look-mono.png" alt="Mono skin: result card for Plunder Valley, G-16" width="200"><br><b>Mono</b></td>
    <td align="center"><img src="docs/look-deep_sea.png" alt="Deep Sea skin: result card for Plunder Valley, G-16" width="200"><br><b>Deep Sea</b></td>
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

<a id="is-it-safe"></a>

## 🛡️ Is it safe?

To find the game monitor, the tool reads the position of the "Sea of Thieves" window. The recognition
itself only uses a screenshot of that monitor. The tool does not read or change game memory or game files,
and it does not send any input to the game. Screenshots stay on your PC; nothing is uploaded. The only
connection it makes is the update check with GitHub.

You can check what you download yourself:

- **The source code is in this repository.** The program inside the setup is built from it, so you can read
  what it does or scan it yourself.
- **VirusTotal:** if the release page has a VirusTotal line, it links the report for exactly that setup
  and the program it installs. You can also upload the file there yourself. A few engines occasionally
  flag unsigned programs built with PyInstaller by mistake.
- **Updates are checked before they run.** The tool only installs a new setup from this repository's
  releases after the download matches the checksum GitHub lists for it. It checks the file again right
  before it starts it. If anything does not match, nothing is installed.

If you want to compare checksums, each release page lists them under **Checksums** at the very bottom.
[Check that your download is genuine](#check-that-your-download-is-genuine) shows how.

Windows SmartScreen warns about programs that are not signed with a code-signing certificate. The setup
has no such certificate, so the warning appears even though the file is the one from the release.

<a id="for-the-curious"></a>

## 🔍 For the curious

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

<a id="how-well-it-recognizes"></a>

<details>
<summary>How well it recognizes</summary>

<br>

We placed each of the 76 island maps from the [Sea of Thieves Wiki](https://seaofthieves.wiki.gg) on a
simulated screen under eight conditions and let the program scan it once, without the extra screenshots it
takes when it is unsure. All 608 scans named the right island as a sure match, and none named a wrong one.

| Condition | Right and sure |
|---|---|
| 1080p, map 700 pixels high | 76 of 76 |
| 1080p, rotated 5°, darker | 76 of 76 |
| 1080p, rotated 5° the other way, brighter | 76 of 76 |
| 1080p, smaller map (480 pixels high) | 76 of 76 |
| 1080p, JPEG compression and blur | 76 of 76 |
| 720p | 76 of 76 |
| 1440p | 76 of 76 |
| 4K, rotated 3° | 76 of 76 |

These are test images made from the same wiki maps the island data comes from, not screenshots from the
game. In the game, light, weather, the angle you hold the map at and the paper itself add more variation.
If a scan is not clear, the overlay says so instead of guessing.

</details>

<a id="check-that-your-download-is-genuine"></a>

<details>
<summary>Check that your download is genuine</summary>

<br>

At the bottom of each release page, **Checksums** (click to open) lists the SHA256 of the setup and of the
program it installs. Open PowerShell in the folder you saved the setup to and compare the result with the
line for the setup:

```powershell
Get-FileHash .\SoT-Map-Analyzer-Setup.exe -Algorithm SHA256
```

After installing, you can check the program against its line:

```powershell
Get-FileHash "$env:LOCALAPPDATA\SoT-Map-Analyzer\SoT-Map-Analyzer.exe" -Algorithm SHA256
```

The built-in updater does the same check with the setup of a new version before it runs it.

</details>

<details>
<summary>Where it installs and what it stores</summary>

<br>

Everything lives in `%LOCALAPPDATA%\SoT-Map-Analyzer`: the program itself (`SoT-Map-Analyzer.exe` and the
`_internal` folder next to it), `log.txt`, your settings in
`settings.json` (including the saved position of the overlay on each screen), your history in `history.json`
(only island names and times; it stays until you clear the history), and the last uncertain screenshot in
`debug\screenshot.png`. Collected screenshots, if you switch collecting on, go to
`Pictures\SoT Map Analyzer` instead (see [Collecting screenshots](#collecting-screenshots)). On start it asks GitHub whether there is a newer release of this
repository. If there is, it downloads the new setup, checks it and runs it silently; the setup closes the tool,
replaces the program and starts it again. That is the only thing it uses the internet for.

</details>

<a id="faq"></a>

## ❓ FAQ

<details>
<summary>Is this allowed in Sea of Thieves?</summary>

<br>

The tool does not touch the game (see [Is it safe?](#is-it-safe)). Rare hasn't approved it, so use it at
your own risk. Whether third-party tools are allowed is up to Rare's terms.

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

<p align="center">
  <img src="docs/uncertain.png" alt="Overlay with an uncertain match: Plunder Valley with a question mark, G-16, in orange, with the second best island next to it" width="420">
  <br>
  <sub>An uncertain match in the Sonar skin. Rendered from the program's overlay code; not an in-game screenshot.</sub>
</p>

The tool shows its best guess in orange with a question mark and does not count it as sure. Hold the map
larger and steadier and press <kbd>F9</kbd> again. The last uncertain screenshot is kept as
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
<summary>Why does the fastest route start at that island?</summary>

<br>

The tool only reads screenshots and does not know where your ship is. It finds the shortest line through all
islands in the history and starts at the end you scanned first. If you are closer to the other end, sail it
backwards.

</details>

<details>
<summary>An update did not install.</summary>

<br>

The update is skipped without a message if there is no internet connection or the checksum does not
match. If the setup of a new version fails, the tool keeps running (or starts again) in the version you
have and tries that version again after 24 hours at the earliest. The reason is in `log.txt` and
`update-setup.log` in `%LOCALAPPDATA%\SoT-Map-Analyzer`. You can also quit the analyzer (right-click its icon
in the notification area and choose **Quit**), download the latest setup from the releases and run it. It replaces the
installed copy and keeps your settings.

</details>

<details>
<summary>How do I uninstall it?</summary>

<br>

Right-click the icon in the notification area and choose **Uninstall...**, or use **Installed apps** in the
Windows settings. Both remove the program, its settings, its history, its log and its shortcuts. Screenshots you chose
to collect stay in `Pictures\SoT Map Analyzer`; delete that folder yourself if you no longer want them.

</details>

<a id="credits-and-license"></a>

## 📜 Credits and license

The island data is made from the island maps of the [Sea of Thieves Wiki](https://seaofthieves.wiki.gg).

SoT Map Analyzer is free to use, and its source is open to read. It is the author's own work: you may not
change it or publish your own version. The details are in the [license](LICENSE). The program includes
third-party libraries under their own licenses; the license texts are in `THIRD-PARTY-NOTICES.txt`, which
is packed into the program and placed in the program folder when it starts.

<a id="contributing"></a>

## 🤝 Contributing

Ideas, bug reports and fixes are welcome. Open an issue, or fork the repository and send a pull request.
A change becomes part of the tool once the author has reviewed and accepted it.

---

<sub>This project is not affiliated with or endorsed by Rare or Microsoft. Sea of Thieves is a trademark of
the Microsoft group of companies.</sub>
