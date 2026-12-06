# Technical specification — XMage Image Helper

## 1. Architecture
Use Python + PySide6 unless there is a compelling reason otherwise. Separate:
- UI
- Settings persistence
- XMage directory detection/validation
- Scryfall URL parsing/API client
- Card and printing resolution
- XMage filename/path generation
- Image download and validation

Suggested modules:
`config/settings_store.py`, `services/xmage_directory.py`, `services/scryfall_client.py`, `services/printing_resolver.py`, `services/xmage_naming.py`, `services/image_downloader.py`, `services/image_validator.py`, `ui/main_window.py`, `ui/first_run_setup.py`, `ui/settings_dialog.py`.

Design these services so future batch and deck workflows can reuse them without building those workflows now.

## 2. Scryfall URL parsing
Support `https://scryfall.com/card/{set_code}/{collector_number}/{optional-slug}`.
Example: `https://scryfall.com/card/blb/49/eluge-the-shoreless-sea`.

Accept optional slug, trailing slash and query string. Validate the host and path. Do not use slug as authoritative card name. URL-encode collector numbers correctly. Resolve exact printing via documented endpoint:
`https://api.scryfall.com/cards/{set_code}/{collector_number}`

## 3. Name search and printings
Use Scryfall's documented named-card/search endpoints. Prefer exact name match; use fuzzy matching only as a labelled fallback. Show choices if ambiguous.

Retrieve the card's printings through Scryfall API. Search supports print-specific results and release-date sorting (e.g. `unique=prints&order=released&dir=desc`); verify current API semantics. Handle pagination (`has_more`, `next_page`). Do not assume one lookup returns every printing.

Use the Scryfall named-card/default result as initial selection for name input when available. Otherwise use a clearly labelled fallback such as newest printing. URL input starts on the exact printing from the URL.

Use API-provided `image_uris` and `card_faces[].image_uris`; prefer `large`, fall back to `normal`. Do not construct image URLs if the API provides them.

Metadata fields to retain where present: `name`, `set`, `set_name`, `collector_number`, `artist`, `released_at`, `layout`, `image_status`, `image_uris`, `card_faces`, `scryfall_uri`.

Scryfall docs:
- https://scryfall.com/docs/api
- https://scryfall.com/docs/api/cards
- https://scryfall.com/docs/api/images

Use descriptive User-Agent, stay below Scryfall's API rate guidance, avoid unnecessary requests, and cache printing results during the session where appropriate. No API key.

## 4. Artwork navigation
Dropdown entries must distinguish printings. Previous/next buttons navigate the same list. Show “Artwork N of M”. Left/right keys work only when focus is not in a text-entry widget and the event is not otherwise consumed. Update preview, metadata and destination together. Load previews asynchronously.

## 5. XMage directory detection
Default candidate on Windows: `%APPDATA%\\Mage\\images`. Resolve `%APPDATA%` from the OS environment; never hard-code username/drive.

First launch:
1. Resolve candidate.
2. Check exists and is directory.
3. Check read access.
4. Test write access with a unique temporary file, then remove only that file.
5. If valid, show green verified status and continue.
6. If invalid, explain why and offer folder picker.
7. Require the actual `images` directory, not parent `Mage`.

Do not require existing set folders; an empty folder may be valid. Optionally warn if it appears empty.

On each startup, revalidate saved full path. If valid, show compact green status. If invalid/missing/read-only, show recovery/Browse. Never silently switch locations or write to an unverified path.

Settings: persist full resolved path in an app-specific user config location, provide Browse and Test Directory, revalidate after changes, and never move/delete XMage files.

## 6. XMage filename/path rules — mandatory verification
Before implementing the path generator:
1. Inspect XMage source corresponding to the target version.
2. Find code that resolves image sources and local paths.
3. Verify folder naming, filenames, extensions, special cases and behavior when ZIP storage is disabled.
4. Add tests and document the XMage version/source classes checked.

References:
- XMage source: https://github.com/magefree/mage
- Third-party reference: https://github.com/woodscode/xmage-cardgrab

Do not treat third-party conventions as definitive.

Expected general shape is `<images_directory>/<SET_CODE>/<XMage-generated-filename>.full.jpg`, but verify exact rules. Investigate:
- Standard vs various-art naming and collector-number suffix.
- Windows-invalid filename characters.
- `//` in split card names.
- `*` and `★` in collector numbers.
- Double-faced/per-face naming.
- Split, flip, adventure, aftermath, meld and reversible layouts.
- Set-code folder exceptions.
- XMage's image validity/minimum-size logic.

Never assume every file is simply `<Card Name>.full.jpg`. If mapping is uncertain, do not write a guessed path; explain unsupported behavior.

## 7. Download safety
- Download only selected image(s), never a whole set.
- Default quality Large; optional Normal.
- Use exact API-provided image URL.
- Download to temporary file, validate HTTP status, non-empty body, image signature/decodability and reasonable size.
- Reject HTML pages saved as JPG.
- Ensure extension matches actual content; do not blindly label non-JPEG data `.jpg`.
- Move to final path only after validation.
- Create set folders as needed.
- Existing valid file: report already exists; don't redownload unnecessarily.
- Existing invalid file: ask before replacement.
- Never silently overwrite valid files.
- Handle Unicode, permissions, locked files, long paths and disk errors.

## 8. Multi-face and unusual layouts
Inspect XMage to learn whether each face requires a separate file and exact naming. If supported, show all output files and download all required faces. If not confidently supported, stop and explain.

## 9. Responsiveness and errors
Network calls and image decoding must not freeze UI. Use Qt worker threads/async patterns. Show progress and clear errors for timeouts, offline/API errors, rate limits, missing images, malformed responses, invalid paths, permissions and disk-full conditions. Keep local logs useful but avoid unnecessary personal data.

## 10. Tests
Test URL parsing (with/without slug, query string, invalid host), exact printing lookup, name search and ambiguity, printing pagination, dropdown/preview/path synchronization, keyboard focus behavior, verified XMage naming, directory detection/validation/manual selection persistence, image validation, existing-file behavior, failed-download cleanup, and that no ZIP files are created or modified.

## 11. Future extension points (not now)
Phase 2 reuses name search, printing selection, path generation, file checks and downloader.
Phase 3 adds `.dck` parsing and reuses path generation/file checks/Scryfall resolution.
Do not implement either future workflow in Phase 1.
