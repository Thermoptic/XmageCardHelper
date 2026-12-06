# Implementation plan — XMage Image Helper

## Guiding principle
Make Phase 1 reliable first. Do not implement Batch Download or Deck Scanner during the initial build.

## Phase 0 — Verify XMage
- Identify target XMage version if possible.
- Inspect source for image source selection and local path generation.
- Verify folder structure when ZIP storage is disabled.
- Verify standard/various-art naming, sanitization, multi-face behavior and image validity rules.
- Record findings and source references.
- Add tests from observed behavior. Do not guess.

## Phase 1 — Core services
Implement and test:
- Scryfall URL parser.
- Scryfall API client.
- Single card-name resolver.
- Printing retrieval with pagination.
- Card/printing model.
- XMage directory detector/validator.
- XMage filename/path generator based on verified source.
- Image downloader and validator.
- Persistent settings store.

## Phase 2 — Setup and settings
- Auto-detect candidate `%APPDATA%\\Mage\\images`.
- Validate existence, directory type, read/write access.
- Use a unique temporary test file and clean it up.
- Browse fallback.
- Save full path.
- Revalidate at startup.
- Recovery screen if invalid.
- Settings page to browse/change/test directory.
- Empty image directory may be valid.

## Phase 3 — Main window
One window containing:
- Combined URL/name input and Find Card.
- Card metadata.
- Large preview on the right.
- Printing/artwork dropdown.
- Previous/next arrows.
- Artwork position indicator.
- Destination path preview.
- Download Selected Artwork.
- Progress/status.
- Directory status and Settings access.

Keyboard left/right navigation must not interfere with typing in text fields.

## Phase 4 — End-to-end Single Card workflow
1. Read input.
2. URL: resolve exact printing. Name: resolve through Scryfall and handle ambiguity.
3. Retrieve relevant printings.
4. Select initial printing per product spec.
5. Show preview and metadata.
6. Let user navigate printings.
7. Generate exact XMage output path(s).
8. Check existing files.
9. Show planned output.
10. Download after user confirmation.
11. Validate temporary file(s).
12. Move to final destination.
13. Report exact success/failure.

## Phase 5 — QA and packaging
Test example URL `https://scryfall.com/card/blb/49/eluge-the-shoreless-sea`, a name search, a card with many printings (e.g. Swords to Plowshares), special filename characters, a supported double-faced card, missing images, existing valid/invalid files, missing/read-only directories and offline/API failure. Confirm no ZIP files are created or modified.

Package as a Windows executable only after the Python app works reliably.

## Future phases — do not implement now

### Phase 2: Batch Download
Paste multiple card names; resolve via Scryfall; handle ambiguous matches; let user select printings; review list; download selected images; summarize success/already-existing/skipped/failed.

### Phase 3: Deck Scanner
Load an XMage `.dck` file; parse card names and quantities; generate expected image paths using verified XMage rules; compare with configured image directory; list missing files; distinguish missing files from unknown/ambiguous cards and unsupported layouts; let user choose artwork and download.

## First milestone
User can auto-detect or select XMage image directory, search one URL or one card name, preview the card, browse printings with dropdown/arrows/keyboard, see exact output path and safely download selected image(s).
