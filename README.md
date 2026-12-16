# XMage Image Helper

A Windows desktop tool that downloads missing Magic: The Gathering card images from Scryfall straight into XMage's image folder, using exactly the file names and folders XMage expects.

![XMage Image Helper](docs/screenshot.png)

## Introduction

I built this because XMage drove me up the wall.

Picture it: you are one card short. A single card from a single set has no artwork, and XMage's answer is to download the entire set as a ZIP file. Four hundred megabytes, for one card. Do that a few times and suddenly you are sitting on 7 GB of images when you actually needed about 400 MB of them. Your disk is full of cards you will never play.

So I made the tool I wanted. XMage Image Helper downloads exactly the images you need and nothing else. Paste your card list, or open a `.dck` file straight from XMage. Or, if you are only missing one card, just type its name. The program checks that your XMage folder is set up correctly, downloads the right images from Scryfall, saves them in the right folders and renames them in the exact format XMage expects. Then you start XMage, and the cards are simply there.

No giant ZIP files, no wasted gigabytes, no fiddling with file names. It just works.

## What it does

XMage shows card art from image files on disk. New sets, new printings and brand new cards are often missing, and XMage's own downloader can be slow, incomplete or out of date. XMage Image Helper fills those gaps in seconds:

- Open a deck, and see exactly which card images you are missing.
- Download only the missing ones, in the printing your deck actually uses.
- Pick any printing or artwork of a single card and add it to XMage.

It never touches ZIP archives and never overwrites an image that is already valid.

## Why you want it

- Decks with the newest cards show proper artwork instead of blank cards.
- You choose the artwork. Every printing of a card on Scryfall is available.
- No manual renaming or folder juggling. File names, set folders and collector numbers follow XMage's rules automatically.
- Safe by design: downloads go to a temporary file, are verified as a real JPEG, and only then move into place.

## Quick start

1. Download or build the program and start `XMage Image Helper.exe`.
2. Open **Settings** and choose your XMage folder (the one that contains `db` and `lib`). The images folder is detected automatically; you can change it.
3. Turn off ZIP mode if the program tells you to (see below).
4. Open the **Import** page, click **Import .dck file...**, and select your deck.
5. Click **Download missing**. That is all.

## Importing a deck

Importing is a single step.

- Click **Import .dck file...** and pick any XMage deck file. The deck is scanned immediately.
- Or paste a card list into the text box and click **Scan**. Lines like `4 Lightning Bolt` and `1 [M21:126] Village Rites` both work.

The deck list then shows every card with its quantity, printing, and one of these states:

- **Have it**: the image already exists and is valid.
- **Missing**: no image yet; it will be downloaded.
- **Broken file**: a file exists but is not a valid image; tick *Replace broken files* to fix it.
- **Not possible**: the card or printing cannot be downloaded (for example it is not on Scryfall).

Click **Download missing (n)** and the program fetches everything that is missing, with a progress bar. Cards that already exist are skipped.

## Features

**Import page**
- Open `.dck` files or paste a list. Cards with a set and collector number keep that exact printing.
- Status per card, with a summary of how many distinct cards, total cards and how many you already have.
- Double-click a card to show it in the preview on the right.
- Right-click a card for a menu: show it in the preview, copy the Scryfall URL, card name, deck line or image file path, open the card on Scryfall, open its image folder, or download just that card.
- Optionally replace broken image files.

**Single card page (right column)**
- Paste a Scryfall card URL or type a card name and click **Find Card**.
- Large preview with name, set, number, artist, release date and layout.
- Browse all printings and artworks with the previous and next buttons or the drop-down list ("Artwork 3 of 5").
- Double-faced cards: use **Show other face** to see the back, and both faces are saved correctly.
- The destination box shows exactly which file will be written and whether it already exists.
- **Download Card** saves the chosen printing into XMage's folder.

**History page**
- Every deck you download images for is logged with its name, date, number of images downloaded and number of cards.
- Click **Check** on any entry to jump back to the Import page, reload that deck file and scan it again. If new cards were added to the deck since, they show up as missing and you can download them with one click.
- Right-click an entry to check it or remove it. **Clear history** empties the list (your image files are never touched).

**Database page**
- Shows every card image you have in your XMage folder, read straight from disk (images inside ZIP files are not shown).
- Group by Type, Sections (the deck or import a card came from), Color, Color Identity, Mana Value, Rarity, Set, Artist or No Grouping, and sort by name, mana value, rarity, set, artist, release date or when you added it.
- Filter by your history: all cards, your latest 20 decks, your latest 20 Cardmarket imports or your latest 20 single cards, or pick one entry. There is also a name search.
- A slider sets the card size and the grid re-flows to fit. Click a section header to collapse it, double-click a card to see it larger, right-click for copy and open actions.
- Card details (type, color, rarity, artist) are fetched from Scryfall once and cached; the images never leave your disk.

**Deck Editor page**
- The left side is the deck itself, in the same six views as Moxfield: Text, Text Compact, Image Grid, Image Grid Compact, Image Stacks and Image Stacks (Split, every copy on its own). Group, sort and card size work like in Database, with a badge for the number of copies. Cards you have no image for show as a name plate. Select a card to change it with +1 / -1 / To sideboard / Remove (also the keys + - Delete, and right-click).
- The second button on the icon rail opens the **Maybeboard**: a text list of cards you might play, with a preview image under it. Right-click a deck card → "Move to Maybeboard", or a search result → "Add to Maybeboard". The list is the same for every deck and is saved in `maybeboard.json` next to the program.
- The third rail button, **Imports**, lists your import history (decks, Cardmarket lists, single cards) with a name filter and sorting by name or date. Double-click an import to list its cards, with a preview under the list. Drag a card onto the deck wall (onto the Sideboard area in Custom View for the sideboard), or right-click it → "Add to deck".
- **Custom View** is like Image Stacks, but you drag the cards yourself: drop a card on a column to stack it there, between two columns to open a new column, or into the Sideboard area. The arrangement is saved in the `.dck` file (as XMage's own `LAYOUT` lines) and the deck opens exactly as you left it.
- The search side folds in and out with the magnifier button on the icon rail at the right edge of the window (a short slide animation). Its width and open/closed state are remembered.
- The right side searches every card in XMage's own card database (offline, instant): by name, color, type, mana value and rarity, or only the cards you have images for. Under the list you see the card, with a printing picker. If the printing has no image yet, a "Download Card" button fetches it into your XMage folder as usual. "Download Cards" above the deck fetches the images of every card in the deck you do not have yet (after a warning that tells you how many), and "Refresh" reads your image folder again. Double-click a result, or right-click it (also a card in the deck) to add it or download its image.
- Open and save `.dck` files in exactly the format XMage writes (set and collector number per card), so XMage opens them directly. A commander is simply a sideboard card. Saved decks also appear in History. Under the deck you get card counts, colors and a mana curve.

**Settings page**
- XMage folders: client folder and images folder, with automatic detection and a Browse button.
- Image quality and whether to hide unavailable printings.
- Appearance: light or dark theme and eight accent colours, with a live preview. Settings are only applied when you press **Save settings**.
- ZIP mode control (see below).

**Window and portability**
- Custom title bar and a status bar that shows the images folder and the latest message.
- The window remembers its size, position, maximised state and column widths.
- Fully portable: settings, history, log and cache are stored next to the program. Copy the folder anywhere and it keeps working.

## ZIP mode

XMage can be set to store images inside ZIP files ("Store images in zip files" under Preferences, GUI Images). When it is on, XMage ignores loose image files, so images downloaded by this program would not show up.

Turn it off either way:

- In XMage: Preferences, GUI Images tab, untick "Store images in zip files", then restart XMage.
- In this program: Settings, XMage ZIP mode, **Turn ZIP mode off**. Close XMage first.

Nothing is deleted. If you already have images inside ZIP files, they stop showing while ZIP mode is off. Turn ZIP mode back on and everything is as it was.

## Running from source

Requires Python 3.12 or newer on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Run the tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Build a standalone program (output in `dist\XMage Image Helper`):

```powershell
.\.venv\Scripts\python.exe build.py
```

## Notes

- Card data and images come from the public Scryfall API, used within its rate limits.
- The card database is read from your XMage client folder, with a daily database used when the installed one lacks the newest sets.
- Project specifications are in the `Documentation` folder.
