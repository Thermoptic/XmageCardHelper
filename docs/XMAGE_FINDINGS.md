# XMage image rules — verified findings

Source: magefree/mage `master` (fetched 2026-12) classes
`org.mage.plugins.card.utils.CardImageUtils`, `...images.CardDownloadData`,
`...images.DownloadPicturesService.prepareMissingCards`, `...dl.sources.ScryfallImageSource`,
`ScryfallApiCard`, `mage.cards.repository.CardInfo`, `mage.cards.CardGraphicInfo`, `PreferencesDialog`.
Cross-checked against an installed XMage client (jar 1.4.50, its `cards.h2` DB and image ZIPs):
43,838 of 44,341 expected file names matched entries in the real ZIPs (98.9%; misses are mostly
`*`-numbered promo printings never downloaded).

* Default image dir: `<mage-client>/plugins/images` (NOT `%APPDATA%\Mage\images`).
  Custom dir: Java prefs `HKCU\Software\JavaSoft\Prefs\mage\client`, `card/Images/Path`,
  `card/Images/Use/Default`, `card/Images/Save/To/Zip` (Java escaping: `//` = `/`, `/X` = `X`).
* ZIP mode on => `images/SET.zip/SET/…`; off => `images/SET/…`. No fallback between them, so loose
  files are ignored while "Save to zip files" is enabled.
* File: `SET/<name>.full.jpg`, or `SET/<name>.<collector>.full.jpg` when the XMage card has
  `usesVariousArt`. Name/number/flag come from XMage's card DB (hand-maintained in `Mage.Sets`),
  not from Scryfall -> the app reads XMage's DB (copy, via XMage's own Java + H2 jar).
* Name: `//`->`-`, then strip `\ / : * ? " < > |`. Number: `*`/`★` -> `star`; Scryfall `★ † Φ` -> `* + Ph`.
  Set folder upper-case; `CON` -> `COX`.
* Multi-face: transform DFC = 2 files (front/back names); modal DFC = 2 files, both using the front's
  collector number/flag; split/aftermath = 1 file `A - B`; adventure = 1 file (front name).
* XMage treats files < 6 KB as broken; 6-8 KB are decode-checked. Scryfall `large` is what XMage downloads.
* Not verified / blocked: flip, meld, reversible, tokens, other layouts.
* Scryfall rate limits: search & named 2/s, other API 10/s, `*.scryfall.io` unlimited, 429 => 30 s block.
