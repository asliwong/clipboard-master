# ClipboardMaster · 剪贴板助手 (Windows, Free & Open Source)

[中文](README.md) | [English](README.en.md)

**A free Windows clipboard manager: things you copied shouldn't take forever to find again.**

A small always-on-top window on Windows: every piece of text, image, and file you copy lines up in front of you, newest first. Click a row to put it back on the clipboard, then `Ctrl+V` wherever you need it — no digging back through that chat window, folder, or web page.

**Fully open source, fully free (MIT).** Built by one person plus an AI; all the code is here. No account, no server in between — your data stays on your own PC. (One exception: on startup it checks GitHub once for a newer version; turn off "Check for updates" in Settings and it never touches the network.)

> Current version: **v5.4.6**. See the [user guide (Chinese)](使用说明-v5.4.0.md) for detailed usage.

**What's new in v5.4.6 (bug fixes)**

- **No more silent "won't start":** if an older version is still running, opening a newer one used to exit silently and look like a crash. Now it tells you which version is running and to quit it first. The title bar shows the version too.
- **Startup failures speak up:** a real crash now pops up where the error log is, instead of vanishing.
- **Watcher resilience:** one bad clipboard payload no longer stalls recording.
- **Corrupt config/history recovery:** a broken config is backed up before defaults are used; a few bad history records no longer wipe the whole list.
- **LAN push hardening:** negative/oversized requests are rejected.
- **Autostart self-heal:** if the exe moved, the autostart path is fixed to the current one.
- **Pause really pauses, word-picking fidelity, image dedupe:** nothing copied while paused is recorded later; paths/code join back without stray spaces; the same image is stored once.

**What's new in v5.4.5**

- **Update check:** on startup it quietly checks GitHub for the latest release; if there's a newer version, a banner at the top of the window links to the download page. No network or check failure = no popups, no nagging. Turn it off with "Check for updates" in Settings (⋯) and it never goes online.
- **Punctuation preserved:** punctuation stays as its own word chips, so select-all copies back the exact original text.
- **Image OCR word picking:** right-click an image → "Recognize text & pick words"; the built-in Windows OCR runs offline and explodes the text into pickable chips, optionally saved to history.
- **Categories + search:** All / Text / Images / Files / Favorites tabs, plus a search box that filters history as you type.
- **Drag out:** drag a history entry straight into WeChat, a folder, or the desktop (toggle in Settings).
- **Pin (never delete):** right-click to pin an entry so clearing history and auto-cleanup can't remove it until you unpin.
- **Always-on-top fix:** always-on-top is now controlled only by its own switch; "pin to desktop" only keeps the window through `Win+D`. Turn always-on-top off and normal windows can cover it again.
- **Collapse bar follows theme:** the slim collapsed bar now matches the current theme and changes with it.

---

## Screenshots

<!-- Screenshots to be added: drop the images into docs/screenshots/ and uncomment the lines below.
<img src="docs/screenshots/history.png" width="330" alt="History list + category tabs + word-picker panel">
<img src="docs/screenshots/settings.png" width="330" alt="Settings panel">
<img src="docs/screenshots/phone-push.png" width="290" alt="Send-to-PC page in the phone browser">
-->

Placeholder: `docs/screenshots/` (`history.png` history list, `settings.png` settings panel, `phone-push.png` phone push page). Uncomment the block above once the images are in place.

---

## What it solves

- **That address you copied five times — copy it once.** History keeps it; one click brings it back.
- **Quotes, scripts, long canned replies:** a separate snippet library, preset with four groups (Address / Quotes / Models / Loans; groups can be added, renamed, deleted). Click to copy the whole block, paste straight to the customer.
- **You only want a few words out of a paragraph:** double-click a text row (or right-click → "Pick words") to expand it into word chips — click, drag, skip-select, double-click to split a chip further. **Punctuation is kept as its own chips**, so select-all copies back the original text faithfully.
- **Words inside an image:** right-click an image → "Recognize text & pick words". It uses the built-in Windows OCR, fully offline, no bundled model — recognized text explodes into chips you can pick from.
- **Getting things from your phone to your PC:** same Wi-Fi, scan the QR code, paste text or pick an image in the phone browser, hit send, and it appears on the PC instantly.
- **A staging area for images and files:** copied images paste back as the original image; copied files land in the target folder when pasted. Drag files in from Explorer to add them to history, and **drag entries out** to WeChat, a folder, or the desktop.

> Keywords: Windows clipboard history · clipboard manager · snippet library · Chinese word picking · image OCR word picking · phone LAN push · no account · free & open source

---

## Features

**History**

- Text, images, and files, newest first; copying the same thing again moves it to the top instead of piling up duplicates.
- **Category tabs:** All / Text / Images / Files / Favorites — one click to see only one kind.
- **Search history:** type in the search box at the top and history filters as you type.
- **Favorites:** right-click to favorite an entry; clearing history can keep favorites.
- **Pin (never delete):** right-click to pin an important entry — clearing history and automatic cleanup can't remove it until you unpin it.
- Drag files/images in; **drag entries out** to WeChat, folders, or the desktop.

**Word picking**

- Smart Chinese segmentation (jieba) or single-character mode; **punctuation is always kept** as its own selectable chips, while URLs, emails, phone numbers, dates, and decimals stay whole.
- Click, drag, skip-select, double-click to split a chip; **up to 1000 chips**, so long texts can be picked through completely.
- **Line breaks preserved** when picked words are joined back (toggle in Settings).
- OCR results pick the same way; **recognized text can be saved into history** (toggle in Settings) so you don't re-recognize the same image.

**Snippet library**

- Preset groups: Address / Quotes / Models / Loans; add, rename, or delete groups; add, edit, or delete entries.
- Click copies the whole snippet; right-click offers word picking. Snippet rows have no double-click action, so a stray double-click never throws you into the editor.

**Window & tray**

- Small resident window, optional always-on-top, adjustable opacity; four themes: Paper White / Ink Black / Mist Blue / Warm Sand.
- **Pin to desktop:** once pinned, `Win+D` (show desktop) doesn't sweep it away (toggle in Settings).
- **Collapse to a slim bar:** fold it into a thin strip at the desktop edge when idle; click to expand. No screen space, no trip to the tray.
- The × button minimizes to the tray instead of quitting; tray icon left-click summons the window, right-click offers always-on-top / pause recording / phone push / start on boot / quit.
- Single instance: double-clicking the exe again just brings the running window forward.

**Phone push**

- Turn on "Phone push" in Settings and the window shows a QR code. On the same Wi-Fi, scan it with your phone, paste text or pick an image in the browser, send — it lands in PC history immediately. LAN only, no server involved.

Each new behavior (drag-out, pin-to-desktop, collapse bar, preserve line breaks, save recognized text, …) has its own switch under Settings (⋯); see the user guide for where they live.

---

## How to use (what click / double-click / right-click do)

One rule first: **copy any text, image, or file and it enters the history list by itself, newest first; copying the same thing again just moves that entry to the top.** The "History / Snippets" tabs at the top switch views.

### History list

| Action | What it does |
|---|---|
| **Click a row** | Puts that content back on the clipboard; `Ctrl+V` at the target — text pastes as text, images as the original image, files land in the target folder |
| **Double-click a text row** | Opens the **word picker**: the text explodes into word chips; click, drag to select a run, or skip-select non-adjacent words — copied back in original order. **Double-click a chip** to split it smaller. Punctuation is its own chips, so select-all copies back the exact original |
| **Double-click an image row** | View full size |
| **Double-click a file row** | Open the file's folder |
| **Right-click a row** | Context menu (below) |
| **Drag files / images into the window** | They enter history directly, no copying first |
| **Drag a row out of the window** | Images/files drop straight into WeChat to send; files land in a folder/desktop; text drops into input boxes/documents (toggle "Allow drag-out" in Settings to prevent accidents) |
| **× (top right)** | Minimize to tray, not quit; left-click the tray icon to summon it back |

### Right-click menu (history rows; items depend on type)

| Item | What it does |
|---|---|
| Pick words (text rows) | Same as double-clicking a text row; bottom bar copies selected chips / select all / clear selection |
| Recognize text & pick words (image rows) | Built-in Windows OCR, fully offline, explodes image text into pickable chips; recognized text can be saved to history (Settings toggle) |
| Open containing folder (file rows) | Same as double-clicking a file row |
| Favorite / unfavorite | Favorites collect under the Favorites tab; clearing history can keep them |
| Pin / unpin | Anti-delete lock: clearing history and auto-cleanup can't remove it until you unpin; combines with favorites |
| Delete | Remove just this entry |
| Clear (keep favorites & pinned) / Clear all (pinned kept) | Bulk-clear history; pinned entries always survive |

### Category tabs & search

- Tabs above history: **All / Text / Images / Files / Favorites** — click one to see only that kind, "All" to reset.
- The **search box** filters as you type (text and file names); clear it to see everything. Search stacks with tabs, e.g. search "quote" inside the Text tab.

### Snippet library ("Snippets" tab)

Preset groups: **Address / Quotes / Models / Loans**; groups can be added, renamed, deleted; entries can be added, edited, deleted.

| Action | What it does |
|---|---|
| Click a snippet | Copies the whole block; `Ctrl+V` in WeChat etc. |
| Right-click → Copy this snippet | Same as above |
| Right-click → Pick words | Explode into chips and copy just a few words |
| Right-click → Edit / Delete | Change title / group / content, or remove it |
| ＋ New | Create a snippet (title, group, content) |

Snippet rows **deliberately have no double-click**, so a stray double-click never throws you into the editor; edit / pick / delete all go through right-click.

### Phone push (LAN)

1. Turn on "Phone push" in Settings (⋯); the window shows a QR code and LAN address.
2. Connect your phone to the **same Wi-Fi** and scan the code in the browser.
3. Paste text or pick an image on the phone, hit send — it lands in PC history immediately; click to copy.
4. Turn it off in Settings or the tray menu when done. Same-LAN only, no server; plain HTTP, so **never enable it on public Wi-Fi** and don't share the QR code.

### Window, tray & settings switches (⋯ top right)

| Setting | What it does |
|---|---|
| Theme / opacity | Paper White / Ink Black / Mist Blue / Warm Sand; slider adjusts window opacity |
| Always on top | On: window stays above all others. Off: normal windows can cover it (this switch alone decides) |
| Pin to desktop | On: stays on the desktop through Win+D; only prevents disappearing — being on top is the switch above |
| Collapse to bar | Folds into a slim strip at the desktop edge (color follows theme); click the bar to expand; also in the tray menu |
| Allow drag-out | Off: pressing a row only selects it, preventing accidental drags |
| Pause recording | On: nothing you copy enters history (turn on before copying passwords); also in the tray menu |
| Start on boot | On by default; toggle in Settings or tray menu |
| Check for updates | One background GitHub check on startup with a banner if newer; off = never touches the network |
| Segmentation: smart / single-char | Smart = jieba Chinese segmentation; single-char = one chip per character |
| Filter single characters (keep punctuation) | Filters lone Han characters/letters only; punctuation always stays |
| Preserve line breaks when picking | On: picked words join back with original line breaks; off: one paragraph |
| Save recognized text to history | On: OCR results are stored as a history entry for reuse |
| Phone push | Shows the QR code when on; see above |
| Clear history | First click arms it ("click again to confirm") to prevent accidents |
| Support | Author's payment QR code, voluntary, unrelated to features |

Tray icon: **left-click** summons the window; **right-click** menu has collapse/expand bar, pin to desktop, always on top, pause recording, phone push, start on boot, quit.

Full details and FAQ are in the [user guide (Chinese)](使用说明-v5.4.0.md).

---

## Download & install

### Option 1: Ready-made exe (recommended)

Download the latest exe from this repo's [Releases](../../releases) page (exact filename as shown there) and double-click to run. Start-on-boot is on by default.

Two common questions up front:

- **"Windows protected your PC" on first run:** not an error — the exe has no paid code-signing certificate, and Windows blocks unsigned downloads once. Click **More info → Run anyway**. If it keeps blocking, right-click the exe → Properties → tick "Unblock" → OK.
- **Double-clicking does nothing:** it's already running in the tray. Only one instance is allowed; double-clicking again summons the existing window (even from the tray) instead of opening a second one. Check the tray icon at bottom right.

### Option 2: Run from source

Windows + Python 3.10 or newer:

```
pip install -r requirements.txt
python app.py
```

Dependencies: `jieba` (Chinese segmentation), `pystray` (tray), `pillow` + `qrcode` (images and QR codes), plus a few small `winrt-*` packages that call the built-in Windows OCR (Windows only, no model bundled). The UI is hand-drawn tkinter — no Electron, no 100 MB runtime.

### Option 3: Build your own exe

```
pip install -r requirements.txt
pyinstaller ClipboardMaster.spec
```

Output: `dist/ClipboardMaster.exe`.

---

## Data & privacy

- **Offline by design:** no account, no uploads. It touches the network in exactly two places: (1) one read-only GitHub version check on startup, sending none of your data — disable "Check for updates" in Settings to stay fully offline; (2) phone LAN push, only while you have it switched on, within your own local network.
- **All data is local:** `%APPDATA%\ClipboardMaster\`
  - `history.json` (history), `snippets.json` (snippets), `config.json` (settings)
  - `media\` holds image files, auto-cleaned after 7 days (pinned/favorited items are kept)
  - Back up by copying the whole folder; reset by deleting it and restarting.
- **Plaintext warning 1 (history):** clipboard history is stored locally in plaintext — if you copy a password, it sits in history. Turn on "Pause recording" first for sensitive content, or delete the entry afterwards. This is not a password manager.
- **Plaintext warning 2 (phone push):** LAN push is plain HTTP and the access token rides in the QR-code link — anyone on the same Wi-Fi who gets the link can send things to your PC. Fine at home; **don't enable it on public Wi-Fi**, and turn it off when done.

---

## Honest limitations

1. **Windows only.** Clipboard monitoring, image/file write-back, tray, and OCR are all Win32 / Windows system APIs; a macOS port would be a rewrite.
2. **Large files are stored as paths only**, not copied into a library — don't treat it as cloud storage. Delete the original and the history entry goes stale.
3. **Phone push is same-LAN only.** No cross-network use, by design — data doesn't leave the house.
4. **OCR depends on Windows language packs:** recognizing Chinese needs the Chinese language pack installed in Windows. Without it, the app shows a hint instead of crashing.
5. The UI is hand-drawn tkinter: clean, but with essentially no animation.

---

## Thanks & donations (voluntary, unrelated to features)

Thanks to everyone who reported issues, filed bugs, and helped test. Segmentation uses [jieba](https://github.com/fxsjy/jieba); OCR uses the built-in Windows engine.

Free and open source, everything included: no entry limits, no membership, no ads, no data uploads. Settings has a "Support" entry with the author's payment QR code.

![Donation QR code](donate_qr.png)

**Donating or not changes nothing** — it is not a paywall. Scan it if you'd like to buy me a coffee; close it and use everything anyway if not.

---

## License

MIT. Use it, modify it, sell it — keep the copyright notice, and don't blame me if it breaks.

**Fully open source, fully free.**
