# XMage Image Helper — Claude Code instructions

Read `PRODUCT_SPEC.md`, `TECHNICAL_SPEC.md`, and `IMPLEMENTATION_PLAN.md` before coding.

## Mission
Build a small Windows desktop utility that adds individual Magic: The Gathering card images to XMage's normal folder-based image cache. The user wants to avoid downloading a whole set for one missing image.

**Use ordinary folders only. Never create, read, or modify XMage ZIP image archives.**

## Scope
1. **Phase 1 — Single Card (now):** one Scryfall card URL or one card name per search. Show preview, allow printing/artwork selection, then download the required image(s).
2. **Phase 2 — Batch Download (future):** paste a list of card names.
3. **Phase 3 — Deck Scanner (future):** open an XMage `.dck` deck file and list missing card image files.

Do not implement phases 2 or 3 now. Keep the services reusable for them.

## Critical rules
- Verify XMage's actual filename/path rules in the XMage source version being targeted. Never guess.
- First try `%APPDATA%\\Mage\\images` as the Windows default candidate, but do not assume it exists or is correct.
- Let the user Browse for the actual `images` directory. Validate existence, directory type, read access and write access.
- Write validation must create and delete only a uniquely named temporary test file. Never touch existing files.
- Persist the full resolved path and revalidate at every startup. Let the user change it in Settings.
- One combined input accepts either a Scryfall card URL or one card name.
- URL input selects the exact printing in that URL. Name input searches Scryfall and handles ambiguous matches visibly.
- Show a preview, printing dropdown, previous/next arrows, and an index such as “Artwork 4 of 27”. Left/right keyboard arrows navigate only when focus is not in a text-entry control.
- Show card name, set, set code, collector number, artist, release date where available, and exact planned output path.
- Never silently overwrite a valid image. Download to a temporary file, validate it, then move it into place.
- Use Scryfall API, not HTML scraping. Use a descriptive User-Agent and respect its rate guidance.
- Keep network work off the UI thread.
- No account, API key, cloud backend, telemetry or paid service.

## Suggested technology and structure
Use Python + PySide6 unless there is a compelling reason otherwise. Separate UI, settings, directory validation, Scryfall access, printing resolution, XMage naming and downloading.

Suggested modules:
- `config/settings_store.py`
- `services/xmage_directory.py`
- `services/scryfall_client.py`
- `services/printing_resolver.py`
- `services/xmage_naming.py`
- `services/image_downloader.py`
- `services/image_validator.py`
- `ui/main_window.py`
- `ui/first_run_setup.py`
- `ui/settings_dialog.py`

## Definition of done for Phase 1
The user can choose/auto-detect the image directory, paste one Scryfall URL or enter one card name, preview the card, browse printings using dropdown/arrows/keyboard, see the exact output path, and safely download only the selected image(s).
