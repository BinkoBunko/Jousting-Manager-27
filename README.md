# Jousting Manager 27

A Python tool for generating and managing NPC jousters for a 5e jousting system. NPCs are randomly generated with a race, nationality, combat stats, and maneuver tendencies, and are saved to a local JSON database.

Rules reference: [JOUSTING_RULES.md](JOUSTING_RULES.md) (from [Homebrew Homunculus](https://homebrewhomunculus.blogspot.com/2018/02/simple-jousting-rules-for-5e.html)).

## Features

- **NPC generation** ([npc.py](npc.py)): random name, race (Human, Elf, Dwarf), and nationality, plus:
  - **Stats** (Strength, Animal Handling, AC) drawn from normal distributions.
  - **Tendencies** (Aggressive, Defensive, Braced, High in Saddle, Eyes Fixed) as whole numbers that sum to 100, so each tendency maps to a range of d100 results (1 to 100). Each tendency gets at least 1.
- **Stat distributions** are configured in [variables.py](variables.py) (means and standard deviations).
- **Persistence** ([db.py](db.py)): NPCs are stored in `db.json`, which is created on first use. The file is git-ignored, so each machine keeps its own data. NPCs have a stable `id`; older records get one the first time they are loaded.
- **GUI** ([app.py](app.py), [ui/](ui/)): CustomTkinter app with three tabs:
  - **Tournament**: pick roster NPCs (plus optional random ones), seed, and play. Each match can be auto-simulated or played roll by roll. Tournaments are saved after every action and can be resumed, including a half-played match.
  - **Match**: a single match between two roster NPCs, played roll by roll.
  - **NPCs**: create, edit, delete and generate NPCs. Selecting one shows its maneuver d100 ranges, and a lookup box turns a physically rolled d100 into a maneuver.
- **Manual rolling**: in a roll-by-roll match, each prompt shows the die, modifier and target. Type the die result (the preview shows the outcome) or click Auto-roll. Both riders' tendency tables stay visible for the maneuver rolls.
- **Player characters**: tick "Player character" when creating an NPC. A PC has no tendencies; the player picks the maneuver each pass and enters every one of the PC's dice. Matches with a PC are never auto-simulated: Auto-play and Sim stop at them and open roll by roll, where the opponent's dice are rolled automatically.

## Project Structure

| File | Purpose |
|------|---------|
| `npc.py` | `Npc` class: random generation and string formatting |
| `variables.py` | Currently stores Stat means and standard deviations but planning more |
| `db.py` | Load and save NPC records in `db.json` |
| `joust.py` | 1v1 match engine: runs passes between two NPCs until a winner is decided |
| `dice.py` | Dice expression and structured roll helpers |
| `tournament.py` | Bracket, seeding, per-match play, and saving/resuming tournaments |
| `appConsole.py` | Command-line tournament runner (for development) |
| `app.py` | CustomTkinter GUI entry point |
| `ui/` | GUI views, widgets, and `presenter.py` (UI logic without tkinter, unit tested) |
| `JOUSTING_RULES.md` | Jousting rules and maneuver summary |
| `requirements.txt` | Python dependencies |

## Requirements

- Python 3.10 or newer (the code uses `str | None` type hints).
- Dependencies listed in `requirements.txt`:
  - `customtkinter` (GUI)
  - `darkdetect`
  - `packaging`
  - `pytest` (tests)

## Setup

```powershell
git clone https://github.com/BinkoBunko/Jousting-Manager-27.git
cd Jousting-Manager-27
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

To run the UI:

```powershell
python app.py
```

Tournaments saved before resuming was supported (names only) are listed read-only as history.

Run the tests with `python -m pytest`.

To run a simulated 1v1 match between two random NPCs and print the pass-by-pass log:

```powershell
python joust.py
```

A match ends when one jouster is unhorsed (and the other is not), or when a jouster reaches 3 lances broken (hits) while the other has fewer. If both are unhorsed on the same pass, the joust continues.

## Database Format

`db.json` holds a JSON array of NPC records:

```json
{
  "id": "3f2a9c1e5b7d4e0f8a6b2c1d9e8f7a60",
  "name": "Eryn Caldwell",
  "race": "Dwarf",
  "nationality": "Damaran",
  "stats": { "proficiency": 2, "strength": 10, "animalHandling": 4, "ac": 16, "shield_proficient": true },
  "tendencies": {
    "none": 10,
    "aggressive": 18,
    "defensive": 8,
    "braced": 25,
    "highInSaddle": 22,
    "eyesFixed": 17
  },
  "pc": false
}
```

`pc` marks a player character (its `tendencies` are `{}`); records without it are NPCs.

## Roadmap / Known TODOs

These are noted in the source code:

- Connect name generation to a name generator API.
- Move races and nationalities into the database or a game data source.
- Base tendencies on stats (for example, high Animal Handling makes riding braced less likely).
- The optional "Reading opponents" rule (Insight vs Animal Handling) is not modeled.
- And more!
