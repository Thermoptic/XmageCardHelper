# XMage Image Helper

A Windows desktop tool that downloads missing Magic: The Gathering card images from Scryfall straight into XMage's image folder, using exactly the file names and folders XMage expects. It also has a full deck editor that reads and writes XMage `.dck` files.

![The Deck Editor: Image Stacks sorted by mana value with creatures in their own row](docs/screenshots/05_editor_stacks_separate_creatures.png)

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
- Build and edit decks with real card images, and save them as `.dck` files that XMage opens directly.

It never touches ZIP archives and never overwrites an image that is already valid.

## Why you want it

- Decks with the newest cards show proper artwork instead of blank cards.
- You choose the artwork. Every printing of a card on Scryfall is available.
- No manual renaming or folder juggling. File names, set folders and collector numbers follow XMage's rules automatically.
- Safe by design: downloads go to a temporary file, are verified as a real JPEG, and only then move into place.
- Portable: everything the program stores lives next to the `.exe`.

## Quick start

1. Download or build the program and start `XMage Image Helper.exe`.
2. Open **Settings** and choose your XMage folder (the one that contains `db` and `lib`). The images folder is detected automatically; you can change it.
3. Turn off ZIP mode if the program tells you to (see [ZIP mode](#zip-mode)).
4. Open the **Import** page, click **Import .dck file...**, and select your deck.
5. Click **Download missing**. That is all.

You can also skip the Import page and work entirely in the [Deck Editor](#deck-editor): open a deck, click **Download Cards**, and every card you are missing is fetched.

---

## Import

![The Import page: a scanned deck on the left, a single card preview on the right](docs/screenshots/01_import_deck.png)

The Import page is the quickest way to fill the holes in your image folder. The left column is the deck or card list, the right column is a single card.

**What you can do**

- Click **Import .dck file...** and pick any XMage deck, or **Import Cardmarket .csv** to read a Cardmarket order or wants list. The list is scanned immediately.
- Or paste a card list into the text box and click **Scan**. Lines like `4 Lightning Bolt` and `1 [M21:126] Village Rites` both work. A line with a set and collector number keeps that exact printing; a bare name gets a sensible default printing that XMage knows.
- Every card gets a status: **Have it** (valid image on disk), **Missing** (will be downloaded), **Broken file** (a file exists but is not a real image) or **Not possible** (the card or printing cannot be downloaded, for example because it is not on Scryfall).
- The summary line under the list says how many distinct cards, how many in total, and how many you have, miss or could not find.
- **Download missing (n)** fetches everything that is missing, with a progress bar. Existing images are skipped.

**Smart things**

- Files are written exactly where XMage looks: `<images>/<SET>/<name>[.<collector number>].full.jpg`, including split cards, double-faced cards, tokens and the `.N` suffix XMage uses when a name appears more than once in a set. You never have to think about it.
- Double-click a row to show that card in the preview. Right-click for: copy the Scryfall URL, card name, deck line or file path; open the card on Scryfall; open its image folder; download just that one card.
- Tick **Replace broken files** to re-download images that exist but are corrupt. Nothing valid is ever overwritten.

**The single card column (right side)**

- Paste a Scryfall URL or type a card name and click **Find Card**. If the name is ambiguous you pick the right card from a list.
- You see the large preview with name, set, number, artist, release date and layout.
- Step through every printing and artwork with the arrow buttons or the drop-down ("Artwork 3 of 5"). Left and Right arrow keys work too.
- Double-faced cards have **Show other face**, and both faces are saved correctly.
- The destination box shows the exact file that will be written and whether it already exists. **Download Card** saves it.
- Images already on your disk are read from disk instead of Scryfall.

---

## History

![History: every deck and single card you downloaded for](docs/screenshots/02_history.png)

Every deck you download images for, every Cardmarket import, every pasted list and every single card is logged here with its name, date, number of images downloaded and number of cards. Decks you save in the Deck Editor are added too.

**What you can do**

- Click **Check** on a deck to jump back to the Import page, reload the deck file and scan it again. If cards were added to the deck since, they show up as missing and one click downloads them.
- Click **Show** on a single card to open it in the preview.
- Right-click an entry to check it or remove it. **Clear history** empties the list. Your image files are never touched.

**Smart things**

- The history is more than a log. The **Database** page can filter on it ("only the cards from my latest 20 decks"), and the Deck Editor's **Imports** panel uses it to let you pull cards from an old import into the deck you are building.
- Decks are re-read from their file when you check them, so you always scan the current state.

---

## Database

![Database: every card image in your XMage folder, grouped by type](docs/screenshots/03_database.png)

The Database page shows every card image you actually have, read straight from the XMage folder (images inside ZIP files are not shown). Think of it as a browsable view of your own collection of artwork.

**What you can do**

- **Group by** Type, Sections (the deck or import a card came from), Color, Color Identity, Mana Value, Rarity, Set, Artist or No Grouping. **Sort by** name, mana value, rarity, set, artist, release date or when you added it, ascending or descending.
- **Filter by** your history: all cards, your latest 20 decks, latest 20 Cardmarket imports, latest 20 single cards, or one specific entry. **Show** can narrow to cards you have, plus a name search.
- A slider sets the card size and the grid re-flows to fit. Click a section header to collapse it.
- Right-click a card for: Show larger, **Add to Maybeboard**, copy the name or file path, open on Scryfall, open the image folder.

**Smart things**

- Type, colour, rarity and artist are fetched from Scryfall once and cached on disk. The first load takes a moment ("loading card details"), after that it is instant. The images themselves never leave your disk.
- "Sections" grouping lets you see which of your images came from which deck, which is handy for tidying up.

### Large preview

![A card shown large over the window, no extra window](docs/screenshots/04_database_large_preview.png)

Any card image in the program can be shown big without opening a window:

- **Double-click** a card to show it in the middle of the window. Double-click it again (or click the big image) to hide it.
- **Hold the middle mouse button** on a card to show it while the button is down. Let go and it disappears. This is the fastest way to read a card while you are building a deck. It is on by default and can be turned off in Settings.

This works everywhere there is a card: the Database, the deck wall, and every preview image (Import, Deck Editor search, Maybeboard, Imports panel).

---

## Deck Editor

The Deck Editor is a full deck builder around real XMage `.dck` files. The left side is your deck as a wall of card images, the right side is a collapsible panel for searching cards, your Maybeboard and your imports.

![Deck Editor in Image Stacks, sorted by mana value, creatures on their own row](docs/screenshots/05_editor_stacks_separate_creatures.png)

### The deck side

**Top row.** The box shows the full path of the `.dck` file you are working on (with "unsaved changes" when needed). **New**, **Open .dck...**, **Save as...** and **Save** do what you expect. Files are written in exactly the format XMage uses (set and collector number per card, Windows line endings), so XMage opens them directly. A commander is simply a sideboard card.

- The deck is always named after its file. **Save as** switches the editor over to the new file, so you can keep working on version 11 without any risk to version 10.

**Toolbar.** Choose a **View**, **Group by**, **Sort by** (with ascending or descending) and **Card size**. The views are the same ones you know from Moxfield: Text, Text Compact, Image Grid, Image Grid Compact, Image Stacks and Image Stacks (Split, every copy of a card on its own), plus Custom View (below). Your view, sorting and panel width are remembered between sessions.

**Action row.** Select a card and use **+1**, **-1**, **To sideboard** or **Remove** (also `+`, `-`, `Delete` and right-click). **Download Cards** fetches the images of every card in the deck you do not have yet, after telling you how many. **Refresh** re-reads your image folder, for example after you copied files in by hand. Cards you have no image for are drawn as a name plate instead of a blank space.

**Separate creatures**

Tick **Separate creatures** and the deck is split into two rows, exactly like in XMage's own deck editor: all creatures on top, everything else in a row below. Combine it with Group by *Mana Value* and Sort by *Name* and you get a classic curve layout, one stack per mana value, creatures above and spells and lands below.

**Custom View: arrange the deck yourself**

You do not have to pick Custom View by hand. In any image view, **just drag a card**. The moment you start dragging, the view turns into a Custom View built from what you were looking at (your grouping, your sorting, Separate creatures), and the drag carries on:

- Drop a card **on a column** to stack it there.
- Drop it **between two columns** to open a new column. The other columns move aside.
- Drop it **in the Sideboard area** to move it to the sideboard. Drop it where you want it and it lands exactly there.
- A ghost of the card follows your mouse and a second ghost shows where it will land. **Esc** cancels the drag.

The arrangement is saved inside the `.dck` file as XMage's own `LAYOUT` lines, so the deck opens exactly the way you left it, next time and in XMage. Your earlier Group by, Sort by and Separate creatures settings stay in place: switch back to a normal view and the sorted version is there again.

Hover a card in a stack and it lifts to full view, even if it is hidden behind another card. Move the mouse away and it slips back.

### The search side

![The Deck Editor search panel with filters and a preview of the selected printing](docs/screenshots/07_editor_search.png)

The right side is a panel you can fold in and out. The **icon rail** at the right edge of the window has three buttons (search, Maybeboard, Imports). Click the active one to slide the panel away and give the deck more room, click any of them to slide it back. Its width and whether it is open are remembered.

**Search** looks through every card in XMage's own card database. It works offline and is instant:

- Filter by name, colour, type, mana value and rarity. Tick **Only cards I have images for** to see just what you own.
- Select a result to see the card and a **printing** picker. Every printing XMage knows is there.
- **Add to deck** and **Add to sideboard**, or double-click a result. Right-click for more (add, add to Maybeboard, download the image).
- If the printing has no image yet, a **Download Card** button fetches it into your XMage folder, in the usual safe way.
- The preview image can be dragged straight into the deck wall.

**Maybeboard.** The second rail button opens the Maybeboard, a plain list of cards you might play, with a preview under it. Right-click a card in the deck and choose **Move to Maybeboard**, or right-click a search result or a Database card and choose **Add to Maybeboard**. Select a card to preview it, then **Add to deck**, **Add to sideboard** or **Remove from maybeboard**. There is one Maybeboard for all your decks, saved in `maybeboard.json` next to the program.

### Imports panel

![The Imports panel: history on top, the cards of the selected import below, a preview at the bottom](docs/screenshots/09_editor_imports.png)

The third rail button is the Imports panel. It is the bridge between everything you have imported and the deck you are building right now.

- The top list is your import history (decks, Cardmarket lists, pasted lists, single cards). Filter by name, choose a **Type** (All imports, XMage Decks, Cardmarket, Pasted lists, Single cards) and sort by name or date.
- Double-click an import and its cards are listed in the middle box, with a preview in the lower box. All three areas get the same height.
- **Drag a card from the list into your deck.** In Custom View it lands exactly where you drop it, with a ghost showing the spot. You can also right-click and choose **Add to deck**. The preview image can be dragged too.

This is useful when you buy a batch of cards on Cardmarket and want to drop them straight into a deck, or want to pull a few cards from an old deck into a new one.

---

## Settings

![Settings: XMage folders, ZIP mode, appearance and downloads](docs/screenshots/10_settings.png)

- **XMage folders:** the client folder (contains `db` and `lib`) and the images folder, detected automatically, with **Browse** buttons and a **Test Directory** check.
- **ZIP mode:** shows whether XMage is set to store images in ZIP files and lets you turn it off (see below).
- **Appearance:** light or dark theme and eight accent colours, with a live preview. Nothing is applied until you press **Save settings**; **Discard changes** puts everything back.
- **Downloads:** image quality (Large 672 x 936, which is what XMage itself uses, or Normal 488 x 680 for smaller files), whether to hide printings that XMage's card database does not contain, and **Hold the middle mouse button on a card to show it large** (on by default).

## ZIP mode

XMage can be set to store images inside ZIP files ("Store images in zip files" under Preferences, GUI Images). When it is on, XMage ignores loose image files, so images downloaded by this program would not show up.

Turn it off either way:

- In XMage: Preferences, GUI Images tab, untick "Store images in zip files", then restart XMage.
- In this program: Settings, XMage ZIP mode, **Turn ZIP mode off**. Close XMage first.

Nothing is deleted. If you already have images inside ZIP files, they stop showing while ZIP mode is off. Turn ZIP mode back on and everything is as it was.

## Window and portability

- Custom title bar and a status bar that shows the images folder and the latest message.
- The window remembers its size, position, maximised state and column widths.
- Fully portable: settings, history, Maybeboard, log and cache are stored next to the program. Copy the folder anywhere and it keeps working. (If the folder is not writable, for example under Program Files, they go to `%LOCALAPPDATA%\XMageImageHelper`.)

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

Build a standalone program (output in `dist\XMage Image Helper`). Your settings, history, Maybeboard and cache next to the old build are kept:

```powershell
.\.venv\Scripts\python.exe build.py
```

## Notes

- Card data and images come from the public Scryfall API, used within its rate limits.
- The card database is read from your XMage client folder, with a daily database used when the installed one lacks the newest sets.
- Project specifications are in the `Documentation` folder.
