# Terminal Terrain Game

A 2D projected Python terminal/console game where you move a person marker around procedurally generated ASCII terrain.

Visualization style (black-and-white, decluttered):

- two-line compact HUD with controls, stats, and status
- distance-based rendering: nearby area is detailed, distant area is simplified/faded
- structures remain visible farther out than moving entities
- minimal facing indicator (single directional marker) to reduce on-screen noise

## Terrain symbols

- `.` flat ground
- `-` elevation left/right
- `|` elevation up/down
- `/` and `\\` angled elevation
- `X` cactus (blocks player movement)
- `O` animal (moves around)
- `Y` hostile mob (rare, chases when nearby, kills on contact)
- `K` hunter mob (opportunistic raider targeting villagers in breached villages)
- `M` cave warden (elite hunter in cave dimension)
- `#` death marker where the player died
- `<` and `v` village walls
- `H` houses inside villages
- `C` cave portal tile (dimension switch)
- `N` named NPC
- `T` tavern building
- `B` blacksmith building
- `P` villagers moving inside villages (same glyph as player)

## Controls

- Arrow keys: move
- `E`: interact (talk to NPCs, use cave portals)
- `J`: open/close quest journal
- `F`: fire crossbow in facing direction
- `R`: regenerate terrain
- `Q`: quit

World simulation runs continuously:

- animals move on their own over time
- hostile mobs move on their own and chase at close range
- hunter mobs move on their own and opportunistically raid breached villages
- `Y` hostiles are the direct player chasers
- `K` hunters do not chase player; they focus on village villagers when breach conditions trigger
- villagers move inside village walls over time
- player movement is speed-limited and applied on frame ticks (input is queued)

Village breach behavior:

- crossbow can break village walls (`<`, `v`) and houses (`H`)
- once villages are breached (holes in walls), some `K` hunters may intrude and kill villagers

Dimensions and quests:

- two dimensions: `surface` and `cave`
- stand on a `C` tile and press `E` to switch dimensions
- talk to village elders (`N`) and complete goals shown in the HUD
- press `J` to view quest progress, rewards, coins, and economy tips
- cave dimension now uses dungeon-like rooms and corridors with cave-themed terrain

Village economy:

- tavern (`T`) provides rotating rumors; elder + rumor chain grants quest rewards
- blacksmith (`B`) spends coins to upgrade crossbow range
- coins are gained from quests and from killing threats

Crossbow can kill the first target in its path:

- `O` animals
- `Y` hostiles
- `K` hunters
- `M` cave wardens
- `P` villagers

Crossbow direction and shot rendering:

- direction is based on your last movement input
- shot moves one tile at a time at simulation speed using `^`, `v`, `<`, `>`
- when your shot kills a target, a `#` gravestone is left on that tile
- the four adjacent tiles around player show facing context, with the last-moved direction arrow highlighted

## Run

From this folder:

```bash
python3 main.py
```

If arrow keys do not work, make sure you run it in a real terminal (not a plain output panel).
