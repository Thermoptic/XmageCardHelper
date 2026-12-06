# XMage Image Helper

A small Windows desktop utility for adding individual Magic: The Gathering card images to XMage.

Paste one Scryfall card URL or enter one card name. Preview the card, choose the desired printing/artwork, and download only the required image(s) into XMage's folder-based image directory.

## Current scope — Phase 1: Single Card
- One URL or one card name per search.
- Card preview and metadata.
- Printing/artwork dropdown, previous/next arrows and keyboard navigation.
- XMage image-directory auto-detection with manual Browse fallback.
- Safe single-card download.

## Future roadmap
- **Phase 2 — Batch Download:** paste multiple card names and resolve/download them together.
- **Phase 3 — Deck Scanner:** load an XMage `.dck` file and identify card images missing from the configured image directory.

Future phases are not part of the initial implementation.

## Important
- Uses ordinary folders and image files only; no ZIP archives.
- Tries `%APPDATA%\\Mage\\images` as a Windows default candidate but allows another directory.
- Uses Scryfall's public API.
- Verify XMage's actual naming rules against the target XMage source version before implementing.

Open this folder in Claude Code. Read `CLAUDE.md` first and follow `IMPLEMENTATION_PLAN.md`.
