# ClipboardMaster · 剪贴板助手 (Windows, Free & Open Source)

[中文](README.md) | [English](README.en.md)

**A free Windows clipboard manager: things you copied shouldn't take forever to find again.**

A small always-on-top window on Windows: every piece of text, image, and file you copy lines up in front of you, newest first. Click a row to put it back on the clipboard, then `Ctrl+V` wherever you need it — no digging back through that chat window, folder, or web page.

**Fully open source, fully free (MIT).** Built by one person plus an AI; all the code is here. No account, no server in between — your data stays on your own PC. (One exception: on startup it checks GitHub once for a newer version; turn off "Check for updates" in Settings and it never touches the network.)

> Current version: **v5.4.5**. See the [user guide (Chinese)](使用说明-v5.4.0.md) for detailed usage.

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

## Usage in three lines

1. Copy something → it enters the list by itself.
2. **Click a row** = that content goes back on the clipboard; `Ctrl+V` at the target.
3. **Double-click** depends on type: text = pick words; image = view full size; file = open its folder. **Right-click** = favorite / pin / delete etc. **× (top right)** = minimize to tray, not quit.

Full details (every right-click menu item, snippet library, phone push, drag in/out, where each setting lives, FAQ) are in the [user guide (Chinese)](使用说明-v5.4.0.md).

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
