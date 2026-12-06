# Product specification — XMage Image Helper

## 1. Overview
A small Windows desktop utility for adding individual Magic: The Gathering card images to XMage. It downloads only the selected card image(s), not an entire set. Scryfall provides card data and image URLs.

## 2. Principles
- One clear main window.
- Minimal clicks and no unnecessary navigation.
- Preview before download.
- User chooses the desired printing/artwork.
- No silent guesses when several printings are possible.
- Folder-based image storage only; no ZIP archives.
- No account, API key, cloud backend, subscription or telemetry.

## 3. Phase 1 — Single Card (current scope)

### Input
One combined field accepts either:
- A Scryfall card URL, e.g. `https://scryfall.com/card/blb/49/eluge-the-shoreless-sea`
- One card name, e.g. `Swords to Plowshares`

For a URL, resolve and initially select the exact printing in that URL. The user may browse other printings of the same card.

For a name, search Scryfall. Prefer Scryfall's named-card/default result as the initial selection when available. If ambiguous, show choices. If a fallback such as newest printing is used, label it clearly; do not pretend it is Scryfall's default.

### Main window
One compact main window:
- Header: app name and XMage directory status.
- Combined URL/name field and Find Card button.
- Card metadata and destination details on the left.
- Large card preview on the right.
- Printing/artwork dropdown below the preview.
- Previous/next arrows.
- Position indicator, e.g. “Artwork 4 of 27”.
- Download Selected Artwork button.
- Progress/status area and Settings access.

### Card information
Show when available:
- Card name
- Set name and set code
- Collector number
- Artist
- Release date
- Layout
- Exact destination folder and filename(s)

Changing the selected printing must immediately update preview, metadata and destination path.

### Artwork/printing selector
A card may have many printings and artworks (e.g. Swords to Plowshares). Provide:
1. Dropdown of available printings.
2. Previous and next arrow buttons.
3. Keyboard left/right navigation.

Keyboard arrows must not hijack typing in the search field or other text controls. Choose consistent end behavior (disable at ends or wrap) and make it clear.

The dropdown should distinguish printings using set code/name, collector number, artist and optionally release date.

Initial selection:
- URL: exact printing from URL.
- Name: Scryfall named-card/default result when available; otherwise a clearly labelled fallback.

### Download
Download only the selected printing's required image(s). Show the exact destination path before download. Report progress and the full saved path. If a valid file already exists, report that and avoid redundant download. Ask before replacing an invalid file. Never silently overwrite.

### Layout support
Initial target: ordinary single-face cards and double-faced cards only if XMage's expected per-face naming can be implemented correctly. For unusual layouts (split, flip, adventure, aftermath, meld, reversible, etc.), inspect XMage behavior. If uncertain, stop and explain rather than saving guessed filenames. Tokens are out of scope unless their storage rules are verified.

## 4. XMage directory setup

### First launch
Try `%APPDATA%\\Mage\\images` as a candidate. It is not guaranteed to exist.

If found and validated:
- Show a green checkmark and “XMage folder found”.
- Display the full path.
- Let the user continue.

If missing/invalid:
- Explain that automatic detection failed.
- Offer Browse to select the actual `images` directory.
- Validate before continuing.

### Validation
Check that the path exists, is a directory, readable and writable. Test write access by creating a uniquely named temporary file and deleting only that file. An empty directory may be valid; do not require set subfolders. If empty, optionally show a gentle warning. Do not select the parent `Mage` directory by mistake.

### Persistent settings
Save the full resolved path in local settings. Revalidate at every startup. If it is valid, show a small green status indicator. If moved, missing or no longer writable, show a recovery screen with Browse. Never silently write elsewhere.

### Settings
Allow the user to view the current path, Browse for another, Test Directory, see validation status, and choose image quality (Large/Normal). Changing the path must not move or delete files.

## 5. Phase 2 — Batch Download (future only)
Paste multiple card names, e.g.:

```text
Swords to Plowshares
Sol Ring
Lightning Bolt
Counterspell
Dark Ritual
```

Search each name, show matches, handle ambiguity, let the user choose printings, provide a review list, download selected images, and summarize successful/already-existing/skipped/failed items. Reuse Phase 1 services. Do not implement now.

## 6. Phase 3 — Deck Scanner (future only)
Feature name: **Deck Scanner**.

User loads an XMage `.dck` file. The app:
1. Parses card names and quantities.
2. Determines expected image file paths using verified XMage rules.
3. Compares expected files with the configured image directory.
4. Lists missing image files.
5. Resolves missing cards through Scryfall.
6. Lets the user choose printings/artworks.
7. Downloads selected missing images.

A `.dck` file does not itself tell the app whether an image exists on disk. Distinguish missing image files from unknown card data, ambiguous matches and unsupported layouts. Do not implement now.

## 7. Out of scope for initial release
Batch lists, Deck Scanner, full-set downloads, ZIP handling, deck editing, collection management, automatic XMage config modification, and token management unless separately specified.
