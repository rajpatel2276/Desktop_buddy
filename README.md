# Buddy

A tiny pixel-art desktop companion for Windows. Buddy lives on your
taskbar, wanders around, reacts to your mouse, falls asleep when you
leave and says hi when you come back. Fully offline and light on
resources.

> **Buddy's artwork is not included.** You add your own sprite sheet
> (see below).

## Download and run

1. Open the **Releases** page of this repository and download
   `Buddy-windows.zip`.
2. Extract it somewhere permanent, for example `C:\Apps\Buddy`.
3. Add your sprite sheet: put `spritesheet.png` and `spritesheet.json`
   in the `assets` folder next to `Buddy.exe`. Copy
   `spritesheet.example.json` to `spritesheet.json` and edit it to
   match your sheet.
4. Run `Buddy.exe`. Windows may show "Windows protected your PC"
   because the app is unsigned: click **More info**, then **Run anyway**.
5. Find Buddy's tray icon (click the **^** arrow by the clock) and tick
   **Start with Windows** to launch him at every login.

If the sprite files are missing, Buddy shows a message and exits.

## Sprite sheet format

- One transparent PNG. Every frame is the same size (`frame_size` in the
  JSON, width x height in pixels).
- One **row per animation**, frames laid out left to right from column 0.
- The JSON lists each animation's `row`, number of `frames`, `fps` and
  `loop`.
- Draw the character standing with feet near the bottom of the frame and
  a few empty rows under the shoes.
- Use these animation names (the code uses all of them):

| Name | When it plays |
|---|---|
| `idle_front` | standing around (loops) |
| `walk_right`, `walk_left` | walking along the taskbar (loops) |
| `happy_hop` | happy or petted (plays once) |
| `surprised` | startled, woken up, falling (plays once) |
| `sleep` | sleeping (loops) |
| `dragged` | being held with the mouse (loops) |
| `wave` | greeting (plays once) |
| `spin` | playful twirl (plays once) |

Notes:

- Which animations play once is set by `ONE_SHOT` in
  `src/pet/animator.py`.
- `SCALE`, `FEET` (empty rows under the shoes) and `HEAD_Y` (row where
  the hair starts, used to place speech bubbles) are at the top of
  `src/pet/main.py`. Adjust them for your frame size. Use whole-number
  scales (1, 2, 3) to keep pixel art sharp.
- Handy tools: Piskel, LibreSprite, Aseprite, or an image generator plus
  cleanup.

## Features

- Wanders along the taskbar and turns at screen edges
- Drag him (a hand lifts him), drop him, and he falls back down
- Click him, or click three times quickly to pet him; he keeps count
- Mood system (energy, fun, boredom) that drives what he does
- Notices your cursor: waves when you hover, startles on fast mouse
  moves, follows you in "Follow my cursor" mode
- Offline speech bubbles with time-of-day greetings and reminders
- Naps when you are away and welcomes you back
- Focus timer, low-battery warning, milestones
- Tray icon (hide, quiet mode, start with Windows), single instance
- Offline chat: ask for jokes, the time, reminders ("remind me in 20 minutes
  to stretch"), focus mode, and more
- Remembers your name, bond level and reminders between runs
- Learns your daily schedule from active hours and adapts when it naps
- Rock-paper-scissors with a running score

- Optional local AI brain: with [Ollama](https://ollama.com) installed and a
  small model pulled (`ollama pull llama3.2:3b`), Buddy chats in character,
  remembers things you tell her, and occasionally says something original.
  Everything stays on your computer. Without Ollama she uses built-in replies.

- Mini theater: acts out stories, poems, haiku, riddles and dances with
  matching animations, tells dreams after naps, and learns facts you tell her
- Optional app awareness: comments on broad categories like coding or video
  (never reads or stores window titles)

## Controls

- Drag: pick him up. Click: he reacts. Three quick clicks: pat.
- Right-click him: stats, follow mode, focus timer, sleep, walk, hide,
  quit.
- Tray icon: hide/show, quiet mode, focus timer, start with Windows,
  quit.

## Run from source (Windows 10/11, Python 3.10+)

Add your sprite sheet to the `assets` folder first.

```powershell
git clone https://github.com/rajpatel2276/Desktop_buddy.git
cd Desktop_buddy
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src\pet\main.py
```

## Build the .exe yourself

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconsole --onedir --name Buddy --add-data "assets;assets" src\pet\main.py
```

The app is `dist\Buddy\Buddy.exe`. Anything in your `assets` folder at
build time is bundled into the app, so move your own sprite out first if
you plan to share the build.

## Project layout

| File | Purpose |
|---|---|
| `src/pet/main.py` | window, movement, dragging, tray icon |
| `src/pet/brain.py` | moods and decisions |
| `src/pet/animator.py` | plays animations from the sprite sheet |
| `src/pet/bubble.py` | speech bubble |
| `src/pet/lines.py` | everything he can say (edit to customize) |
| `src/pet/system.py` | Windows helpers: idle time, battery, auto-start |
| `src/pet/settings.py` | saves settings to `%APPDATA%\DesktopPet\settings.json` |

## Privacy

Everything runs locally and offline. To notice when you are away, Buddy only
reads how long it has been since your last mouse or keyboard input, never
what you type. To learn your schedule it stores counts of active minutes per
hour of the day in `%APPDATA%\DesktopPet\settings.json` on your machine.

Conversations with the AI stay on your computer (Buddy talks only to Ollama
on localhost). Things you ask her to "remember" are stored in
`%APPDATA%\DesktopPet\settings.json`; say "forget everything" to clear them.
## License

The code is released under the MIT License (see `LICENSE`). Artwork is
not included and is not covered by this license.