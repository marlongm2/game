#!/usr/bin/env python3
"""2D terminal terrain walker with procedural ASCII projection rendering."""

import curses
import math
import random
import time
from dataclasses import dataclass


WORLD_WIDTH = 480
WORLD_HEIGHT = 220
PLAYER_CHAR = "P"
CACTUS_CHAR = "X"
ANIMAL_CHAR = "O"
HOSTILE_CHAR = "Y"
HUNTER_CHAR = "K"
DEAD_CHAR = "#"
PROJECTION_NAME = "2D ASCII projection"
LEVEL_HEIGHTS = (-0.80, -0.28, 0.0, 0.30, 0.78)
MAX_CLIMB_STEP = 1
CACTUS_DENSITY = 0.004
ANIMAL_DENSITY = 0.0012
HOUSE_CHAR = "H"
H_WALL_CHAR = "<"
V_WALL_CHAR = "v"
ANIMAL_MOVE_INTERVAL = 0.35
VILLAGER_MOVE_INTERVAL = 0.45
PLAYER_MOVE_INTERVAL = 0.11
FRAME_INTERVAL = 1.0 / 30.0
HOSTILE_DENSITY = 0.00006
HOSTILE_MIN_COUNT = 4
HOSTILE_MOVE_INTERVAL = 0.20
HOSTILE_CHASE_RADIUS = 18
HOSTILE_CHASE_FOCUS_CHANCE = 0.88
VILLAGE_MOB_BUFFER = 7
HOSTILE_MIN_VILLAGE_DISTANCE = 50
HUNTER_DENSITY = 0.00004
HUNTER_MIN_COUNT = 3
HUNTER_MOVE_INTERVAL = 0.18
HUNTER_HUNT_RADIUS = 24
BOLT_RANGE = 18
INTRUSION_NOTICE_RADIUS = 16
HUNTER_INTRUSION_RADIUS = 1000
HUNTER_INTRUSION_CHANCE = 0.60
HUNTER_INTRUSION_DIRECTION_BIAS = 0.95
BOLT_STEP_INTERVAL = FRAME_INTERVAL
ELITE_HUNTER_CHAR = "M"
ELITE_HUNTER_MOVE_INTERVAL = 0.14
ELITE_KILL_TARGET = 2
HUD_HEIGHT = 2
TERRAIN_VISIBILITY_RADIUS = 34
DISTANT_TERRAIN_SIMPLIFY_RADIUS = 18
STRUCTURE_VISIBILITY_RADIUS = 28
ENTITY_VISIBILITY_RADIUS = 20

CAVE_ROOM_COUNT = 18
CAVE_ROOM_MIN_W = 8
CAVE_ROOM_MAX_W = 18
CAVE_ROOM_MIN_H = 5
CAVE_ROOM_MAX_H = 10

NPC_CHAR = "N"
CAVE_CHAR = "C"
BUILDING_TAVERN_CHAR = "T"
BUILDING_BLACKSMITH_CHAR = "B"
QUEST_KILL_TARGET = 6
ELDER_REWARD_COINS = 8
CAVE_REWARD_COINS = 10
THREAT_REWARD_COINS = 14
RUMOR_REWARD_COINS = 6
ELITE_REWARD_COINS = 20

ARROW_BY_DIRECTION: dict[tuple[int, int], str] = {
    (1, 0): ">",
    (-1, 0): "<",
    (0, 1): "v",
    (0, -1): "^",
}


@dataclass
class Village:
    left: int
    top: int
    right: int
    bottom: int
    gate: tuple[int, int]
    wall_positions: set[tuple[int, int]]
    house_positions: set[tuple[int, int]]


@dataclass
class Npc:
    x: int
    y: int
    name: str
    dialogue: str
    quest_tag: str | None = None


@dataclass
class RegionState:
    name: str
    world: list[str]
    height_tiers: list[list[int]]
    player_x: int
    player_y: int
    cactuses: set[tuple[int, int]]
    animals: list[tuple[int, int]]
    hostiles: list[tuple[int, int]]
    hunters: list[tuple[int, int]]
    elite_hunters: list[tuple[int, int]]
    wall_tiles: dict[tuple[int, int], str]
    gate_tiles: set[tuple[int, int]]
    house_tiles: set[tuple[int, int]]
    villages: list[Village]
    villagers: list[tuple[int, int]]
    mob_graves: set[tuple[int, int]]
    cave_tiles: set[tuple[int, int]]
    building_tiles: dict[tuple[int, int], str]
    building_names: dict[tuple[int, int], str]
    npcs: list[Npc]


@dataclass
class GameState:
    world: list[str]
    height_tiers: list[list[int]]
    player_x: int
    player_y: int
    cactuses: set[tuple[int, int]]
    animals: list[tuple[int, int]]
    hostiles: list[tuple[int, int]]
    hunters: list[tuple[int, int]]
    elite_hunters: list[tuple[int, int]]
    wall_tiles: dict[tuple[int, int], str]
    gate_tiles: set[tuple[int, int]]
    house_tiles: set[tuple[int, int]]
    villages: list[Village]
    villagers: list[tuple[int, int]]
    mob_graves: set[tuple[int, int]]
    cave_tiles: set[tuple[int, int]]
    building_tiles: dict[tuple[int, int], str]
    building_names: dict[tuple[int, int], str]
    npcs: list[Npc]
    regions: dict[str, RegionState]
    current_region: str = "surface"
    quest_talk_elder_done: bool = False
    quest_enter_cave_done: bool = False
    quest_threat_hunt_done: bool = False
    quest_hear_rumor_done: bool = False
    quest_slay_wardens_done: bool = False
    rewarded_talk_elder: bool = False
    rewarded_enter_cave: bool = False
    rewarded_threat_hunt: bool = False
    rewarded_hear_rumor: bool = False
    rewarded_slay_wardens: bool = False
    threat_kills: int = 0
    elite_kills: int = 0
    coins: int = 0
    bolt_upgrade_level: int = 0
    tavern_rumor_index: int = 0
    journal_open: bool = False
    facing: tuple[int, int] = (1, 0)
    pending_move: tuple[int, int] = (0, 0)
    active_shot_pos: tuple[int, int] | None = None
    active_shot_dir: tuple[int, int] = (0, 0)
    active_shot_char: str = ">"
    active_shot_remaining: int = 0
    last_shot_step: float = 0.0
    quit_requested: bool = False
    player_dead: bool = False
    death_marker: tuple[int, int] | None = None
    last_animal_step: float = 0.0
    last_hostile_step: float = 0.0
    last_hunter_step: float = 0.0
    last_elite_step: float = 0.0
    last_villager_step: float = 0.0
    last_player_step: float = 0.0
    status_message: str = ""


def make_height_map(width: int, height: int) -> tuple[list[list[float]], list[list[int]]]:
    """Build mostly-flat, boundary-rich terrain from layered value noise."""

    def smoothstep(t: float) -> float:
        return t * t * (3.0 - 2.0 * t)

    def lerp(a: float, b: float, t: float) -> float:
        return a + (b - a) * t

    def sample_value_noise(
        x: int,
        y: int,
        cell_size: int,
        grid: list[list[float]],
    ) -> float:
        fx = x / cell_size
        fy = y / cell_size

        ix = int(fx)
        iy = int(fy)

        tx = smoothstep(fx - ix)
        ty = smoothstep(fy - iy)

        v00 = grid[iy][ix]
        v10 = grid[iy][ix + 1]
        v01 = grid[iy + 1][ix]
        v11 = grid[iy + 1][ix + 1]

        nx0 = lerp(v00, v10, tx)
        nx1 = lerp(v01, v11, tx)
        return lerp(nx0, nx1, ty)

    def make_noise_grid(cell_size: int) -> list[list[float]]:
        gw = max(3, width // cell_size + 3)
        gh = max(3, height // cell_size + 3)
        return [[random.uniform(-1.0, 1.0) for _ in range(gw)] for _ in range(gh)]

    macro_grid = make_noise_grid(cell_size=64)
    meso_grid = make_noise_grid(cell_size=24)
    micro_grid = make_noise_grid(cell_size=10)

    heights = [[0.0 for _ in range(width)] for _ in range(height)]
    tiers = [[0 for _ in range(width)] for _ in range(height)]

    for y in range(height):
        for x in range(width):
            macro = sample_value_noise(x, y, 64, macro_grid) * 1.0
            meso = sample_value_noise(x, y, 24, meso_grid) * 0.18
            micro = sample_value_noise(x, y, 10, micro_grid) * 0.04

            raw = macro + meso + micro
            # Compress values so broad flat regions dominate, with occasional edges.
            flattened = math.tanh(raw * 0.95)

            # Terrace levels emulate classic overworld steps.
            if flattened < -0.72:
                tier = 0
            elif flattened < -0.34:
                tier = 1
            elif flattened < 0.36:
                tier = 2
            elif flattened < 0.70:
                tier = 3
            else:
                tier = 4

            tiers[y][x] = tier
            heights[y][x] = LEVEL_HEIGHTS[tier]

    return heights, tiers


def terrain_char(heights: list[list[float]], x: int, y: int) -> str:
    """Map local slope direction to the requested ASCII terrain symbols."""
    width = len(heights[0])
    height = len(heights)

    left = heights[y][max(0, x - 1)]
    right = heights[y][min(width - 1, x + 1)]
    up = heights[max(0, y - 1)][x]
    down = heights[min(height - 1, y + 1)][x]

    gx = right - left
    gy = down - up

    mag = abs(gx) + abs(gy)
    if mag < 0.16:
        return "."

    if abs(gx) > abs(gy) * 1.45:
        return "-"
    if abs(gy) > abs(gx) * 1.45:
        return "|"

    # Positive product means both gradients point the same rough direction.
    return "\\" if gx * gy > 0 else "/"


def generate_world(width: int, height: int) -> tuple[list[str], list[list[int]]]:
    heights, tiers = make_height_map(width, height)
    rows: list[str] = []

    for y in range(height):
        row = [terrain_char(heights, x, y) for x in range(width)]
        rows.append("".join(row))

    return rows, tiers


def build_village_structures(
    left: int,
    top: int,
    width: int,
    height: int,
) -> tuple[Village, dict[tuple[int, int], str], set[tuple[int, int]], set[tuple[int, int]]]:
    """Create one walled village, a single gate, and two central houses."""
    right = left + width - 1
    bottom = top + height - 1

    side = random.choice(("bottom", "top", "left", "right"))
    if side == "bottom":
        gate = (right - 2, bottom)
    elif side == "top":
        gate = (left + 2, top)
    elif side == "left":
        gate = (left, top + 2)
    else:
        gate = (right, bottom - 2)

    wall_tiles: dict[tuple[int, int], str] = {}
    for x in range(left, right + 1):
        if (x, top) != gate:
            wall_tiles[(x, top)] = H_WALL_CHAR
        if (x, bottom) != gate:
            wall_tiles[(x, bottom)] = H_WALL_CHAR
    for y in range(top, bottom + 1):
        if (left, y) != gate:
            wall_tiles[(left, y)] = V_WALL_CHAR
        if (right, y) != gate:
            wall_tiles[(right, y)] = V_WALL_CHAR

    house_tiles: set[tuple[int, int]] = set()
    mid_y = (top + bottom) // 2
    house_w = 4
    house_h = 3
    hx1 = left + 2
    hx2 = right - house_w - 1
    hy = max(top + 2, mid_y - 1)

    for hx in (hx1, hx2):
        for y in range(hy, min(hy + house_h, bottom)):
            for x in range(hx, min(hx + house_w, right)):
                house_tiles.add((x, y))

    gate_tiles = {gate}
    village = Village(
        left=left,
        top=top,
        right=right,
        bottom=bottom,
        gate=gate,
        wall_positions=set(wall_tiles.keys()),
        house_positions=set(house_tiles),
    )
    return village, wall_tiles, gate_tiles, house_tiles


def generate_villages(
    width: int,
    height: int,
    tiers: list[list[int]],
    player_x: int,
    player_y: int,
) -> tuple[list[Village], dict[tuple[int, int], str], set[tuple[int, int]], set[tuple[int, int]]]:
    """Place a few villages on broad, flat terrain regions."""
    villages: list[Village] = []
    wall_tiles: dict[tuple[int, int], str] = {}
    gate_tiles: set[tuple[int, int]] = set()
    house_tiles: set[tuple[int, int]] = set()
    occupied: set[tuple[int, int]] = set()

    target_villages = 4
    attempts = 1400

    for _ in range(attempts):
        if len(villages) >= target_villages:
            break

        vw = random.randint(14, 20)
        vh = random.randint(8, 12)
        left = random.randint(2, width - vw - 3)
        top = random.randint(2, height - vh - 3)

        if abs((left + vw // 2) - player_x) + abs((top + vh // 2) - player_y) < 22:
            continue

        fits_flat = True
        overlap = False
        smooth_tiles = 0
        for y in range(top, top + vh):
            for x in range(left, left + vw):
                if tiers[y][x] not in (2, 3):
                    fits_flat = False
                    break
                if tiers[y][x] == 2:
                    smooth_tiles += 1
                if (x, y) in occupied:
                    overlap = True
                    break
            if not fits_flat or overlap:
                break

        # Keep villages mostly on flat tier-2 tiles but allow slight variation.
        if fits_flat:
            area = vw * vh
            if smooth_tiles / area < 0.78:
                fits_flat = False

        if not fits_flat or overlap:
            continue

        village, v_walls, v_gate, v_houses = build_village_structures(left, top, vw, vh)
        villages.append(village)
        wall_tiles.update(v_walls)
        gate_tiles.update(v_gate)
        house_tiles.update(v_houses)

        for y in range(top - 1, top + vh + 1):
            for x in range(left - 1, left + vw + 1):
                if 0 <= x < width and 0 <= y < height:
                    occupied.add((x, y))

    return villages, wall_tiles, gate_tiles, house_tiles


def spawn_villagers(
    villages: list[Village],
    house_tiles: set[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Spawn villagers inside each village, away from walls and houses."""
    villagers: list[tuple[int, int]] = []
    occupied: set[tuple[int, int]] = set()

    for village in villages:
        count = random.randint(2, 4)
        placed = 0
        tries = 0
        while placed < count and tries < 120:
            tries += 1
            x = random.randint(village.left + 1, village.right - 1)
            y = random.randint(village.top + 1, village.bottom - 1)
            pos = (x, y)
            if pos in house_tiles or pos in occupied:
                continue
            villagers.append(pos)
            occupied.add(pos)
            placed += 1

    return villagers


def place_caves(
    width: int,
    height: int,
    tiers: list[list[int]],
    villages: list[Village],
    count: int,
) -> set[tuple[int, int]]:
    """Place cave entrances away from village interiors."""
    caves: set[tuple[int, int]] = set()
    attempts = 0
    while len(caves) < count and attempts < count * 200:
        attempts += 1
        x = random.randint(2, width - 3)
        y = random.randint(2, height - 3)
        if tiers[y][x] not in (1, 2):
            continue
        inside_village = False
        for village in villages:
            if village.left < x < village.right and village.top < y < village.bottom:
                inside_village = True
                break
        if inside_village:
            continue
        caves.add((x, y))
    return caves


def place_buildings_and_npcs(villages: list[Village], house_tiles: set[tuple[int, int]]) -> tuple[dict[tuple[int, int], str], dict[tuple[int, int], str], list[Npc]]:
    """Add special buildings and named NPCs for village flavor and quests."""
    building_tiles: dict[tuple[int, int], str] = {}
    building_names: dict[tuple[int, int], str] = {}
    npcs: list[Npc] = []

    for index, village in enumerate(villages):
        cx = (village.left + village.right) // 2
        cy = (village.top + village.bottom) // 2

        tavern_pos = (max(village.left + 1, cx - 2), cy)
        smith_pos = (min(village.right - 1, cx + 2), cy)

        if tavern_pos not in house_tiles:
            building_tiles[tavern_pos] = BUILDING_TAVERN_CHAR
            building_names[tavern_pos] = "Tavern"
        if smith_pos not in house_tiles:
            building_tiles[smith_pos] = BUILDING_BLACKSMITH_CHAR
            building_names[smith_pos] = "Blacksmith"

        elder_pos = (cx, min(village.bottom - 1, cy + 1))
        elder = Npc(
            x=elder_pos[0],
            y=elder_pos[1],
            name=f"Elder {index + 1}",
            dialogue="Keep our people safe. Find caves and thin the monsters.",
            quest_tag="talk_elder",
        )
        npcs.append(elder)

        ranger_pos = (max(village.left + 1, cx - 1), min(village.bottom - 1, cy + 2))
        ranger = Npc(
            x=ranger_pos[0],
            y=ranger_pos[1],
            name=f"Ranger {index + 1}",
            dialogue="Broken walls draw hunters. Keep your crossbow ready.",
            quest_tag=None,
        )
        npcs.append(ranger)

    return building_tiles, building_names, npcs


def generate_cave_dungeon(
    width: int,
    height: int,
) -> tuple[list[str], list[list[int]], tuple[int, int], set[tuple[int, int]], list[tuple[int, int]]]:
    """Build cave rooms and corridors with a distinct biome palette."""
    wall_tier = 4
    floor_tier = 2
    tiers = [[wall_tier for _ in range(width)] for _ in range(height)]
    floor_tiles: set[tuple[int, int]] = set()
    rooms: list[tuple[int, int, int, int]] = []

    for _ in range(CAVE_ROOM_COUNT * 8):
        if len(rooms) >= CAVE_ROOM_COUNT:
            break
        rw = random.randint(CAVE_ROOM_MIN_W, CAVE_ROOM_MAX_W)
        rh = random.randint(CAVE_ROOM_MIN_H, CAVE_ROOM_MAX_H)
        rx = random.randint(2, width - rw - 3)
        ry = random.randint(2, height - rh - 3)
        overlap = False
        for ox, oy, ow, oh in rooms:
            if rx <= ox + ow + 2 and rx + rw + 2 >= ox and ry <= oy + oh + 2 and ry + rh + 2 >= oy:
                overlap = True
                break
        if overlap:
            continue
        rooms.append((rx, ry, rw, rh))

    if not rooms:
        rooms = [(width // 2 - 8, height // 2 - 5, 16, 10)]

    for rx, ry, rw, rh in rooms:
        for y in range(ry, ry + rh):
            for x in range(rx, rx + rw):
                tiers[y][x] = floor_tier
                floor_tiles.add((x, y))

    centers = [((rx + rw // 2), (ry + rh // 2)) for rx, ry, rw, rh in rooms]
    for index in range(1, len(centers)):
        x0, y0 = centers[index - 1]
        x1, y1 = centers[index]
        step = 1 if x1 >= x0 else -1
        for x in range(x0, x1 + step, step):
            tiers[y0][x] = floor_tier
            floor_tiles.add((x, y0))
        step = 1 if y1 >= y0 else -1
        for y in range(y0, y1 + step, step):
            tiers[y][x1] = floor_tier
            floor_tiles.add((x1, y))

    world_rows: list[str] = []
    for y in range(height):
        chars: list[str] = []
        for x in range(width):
            if tiers[y][x] == floor_tier:
                chars.append(random.choice((".", ",", "`", ":")))
            else:
                chars.append(random.choice(("^", "~")))
        world_rows.append("".join(chars))

    spawn_point = centers[0]
    cave_exits = {spawn_point}
    if len(centers) >= 2:
        cave_exits.add(centers[-1])
    if len(centers) >= 4:
        cave_exits.add(centers[len(centers) // 2])

    return world_rows, tiers, spawn_point, cave_exits, list(floor_tiles)


def spawn_cave_entities(
    floor_tiles: list[tuple[int, int]],
    player_x: int,
    player_y: int,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]], list[tuple[int, int]], list[tuple[int, int]]]:
    """Populate cave floors with life and danger, including elite wardens."""
    random.shuffle(floor_tiles)

    far_tiles = [
        pos
        for pos in floor_tiles
        if abs(pos[0] - player_x) + abs(pos[1] - player_y) > 12
    ]

    animals = far_tiles[:16]
    hostiles = far_tiles[16:36]
    hunters = far_tiles[36:48]
    elites = far_tiles[48 : 48 + ELITE_KILL_TARGET]
    return animals, hostiles, hunters, elites


def build_quest_journal_lines(state: GameState) -> list[str]:
    lines = [
        "Quest Journal",
        "",
        f"Coins: {state.coins} | Crossbow level: {state.bolt_upgrade_level}",
        "",
    ]

    lines.append(
        f"[{'X' if state.quest_talk_elder_done else ' '}] Speak to an elder ({'rewarded' if state.rewarded_talk_elder else str(ELDER_REWARD_COINS) + ' coins'})"
    )
    if state.quest_talk_elder_done:
        lines.append(
            f"[{'X' if state.quest_hear_rumor_done else ' '}] Hear tavern rumor ({'rewarded' if state.rewarded_hear_rumor else str(RUMOR_REWARD_COINS) + ' coins'})"
        )
        lines.append(
            f"[{'X' if state.quest_enter_cave_done else ' '}] Enter the cave dimension ({'rewarded' if state.rewarded_enter_cave else str(CAVE_REWARD_COINS) + ' coins'})"
        )

    lines.append(
        f"[{'X' if state.quest_threat_hunt_done else ' '}] Hunt threats {state.threat_kills}/{QUEST_KILL_TARGET} ({'rewarded' if state.rewarded_threat_hunt else str(THREAT_REWARD_COINS) + ' coins'})"
    )

    if state.quest_enter_cave_done:
        lines.append(
            f"[{'X' if state.quest_slay_wardens_done else ' '}] Slay cave wardens {state.elite_kills}/{ELITE_KILL_TARGET} ({'rewarded' if state.rewarded_slay_wardens else str(ELITE_REWARD_COINS) + ' coins'})"
        )

    lines.extend(
        [
            "",
            "Economy:",
            "- Tavern gives rumors and marks dangerous zones.",
            "- Blacksmith upgrades crossbow range for coins.",
            "",
            "Press J to close journal.",
        ]
    )
    return lines


def blacksmith_upgrade_cost(level: int) -> int:
    return 8 + (level * 6)


def capture_region(state: GameState) -> RegionState:
    return RegionState(
        name=state.current_region,
        world=state.world,
        height_tiers=state.height_tiers,
        player_x=state.player_x,
        player_y=state.player_y,
        cactuses=state.cactuses,
        animals=state.animals,
        hostiles=state.hostiles,
        hunters=state.hunters,
        elite_hunters=state.elite_hunters,
        wall_tiles=state.wall_tiles,
        gate_tiles=state.gate_tiles,
        house_tiles=state.house_tiles,
        villages=state.villages,
        villagers=state.villagers,
        mob_graves=state.mob_graves,
        cave_tiles=state.cave_tiles,
        building_tiles=state.building_tiles,
        building_names=state.building_names,
        npcs=state.npcs,
    )


def load_region(state: GameState, region: RegionState) -> None:
    state.current_region = region.name
    state.world = region.world
    state.height_tiers = region.height_tiers
    state.player_x = region.player_x
    state.player_y = region.player_y
    state.cactuses = region.cactuses
    state.animals = region.animals
    state.hostiles = region.hostiles
    state.hunters = region.hunters
    state.elite_hunters = region.elite_hunters
    state.wall_tiles = region.wall_tiles
    state.gate_tiles = region.gate_tiles
    state.house_tiles = region.house_tiles
    state.villages = region.villages
    state.villagers = region.villagers
    state.mob_graves = region.mob_graves
    state.cave_tiles = region.cave_tiles
    state.building_tiles = region.building_tiles
    state.building_names = region.building_names
    state.npcs = region.npcs


def build_surface_region(width: int, height: int) -> RegionState:
    world, tiers = generate_world(width, height)
    player_x = width // 2
    player_y = height // 2
    villages, wall_tiles, gate_tiles, house_tiles = generate_villages(width, height, tiers, player_x, player_y)
    blocked_for_wildlife = set(house_tiles)
    blocked_for_wildlife.update(wall_tiles.keys())
    cactuses, animals, hostiles, hunters = spawn_entities(width, height, tiers, player_x, player_y, blocked_for_wildlife, villages)
    villagers = spawn_villagers(villages, house_tiles)
    cave_tiles = place_caves(width, height, tiers, villages, count=7)
    building_tiles, building_names, npcs = place_buildings_and_npcs(villages, house_tiles)

    return RegionState(
        name="surface",
        world=world,
        height_tiers=tiers,
        player_x=player_x,
        player_y=player_y,
        cactuses=cactuses,
        animals=animals,
        hostiles=hostiles,
        hunters=hunters,
        elite_hunters=[],
        wall_tiles=wall_tiles,
        gate_tiles=gate_tiles,
        house_tiles=house_tiles,
        villages=villages,
        villagers=villagers,
        mob_graves=set(),
        cave_tiles=cave_tiles,
        building_tiles=building_tiles,
        building_names=building_names,
        npcs=npcs,
    )


def build_cave_region(width: int, height: int) -> RegionState:
    world, tiers, spawn_point, cave_tiles, floor_tiles = generate_cave_dungeon(width, height)
    player_x, player_y = spawn_point
    villages: list[Village] = []
    wall_tiles: dict[tuple[int, int], str] = {}
    gate_tiles: set[tuple[int, int]] = set()
    house_tiles: set[tuple[int, int]] = set()
    cactuses: set[tuple[int, int]] = set()
    animals, hostiles, hunters, elite_hunters = spawn_cave_entities(floor_tiles, player_x, player_y)

    return RegionState(
        name="cave",
        world=world,
        height_tiers=tiers,
        player_x=player_x,
        player_y=player_y,
        cactuses=cactuses,
        animals=animals,
        hostiles=hostiles,
        hunters=hunters,
        elite_hunters=elite_hunters,
        wall_tiles=wall_tiles,
        gate_tiles=gate_tiles,
        house_tiles=house_tiles,
        villages=villages,
        villagers=[],
        mob_graves=set(),
        cave_tiles=cave_tiles,
        building_tiles={},
        building_names={},
        npcs=[],
    )


def nearest_npc(state: GameState) -> Npc | None:
    for npc in state.npcs:
        if abs(npc.x - state.player_x) + abs(npc.y - state.player_y) <= 1:
            return npc
    return None


def interact(state: GameState) -> None:
    if (state.player_x, state.player_y) in state.cave_tiles:
        state.regions[state.current_region] = capture_region(state)
        next_region = "cave" if state.current_region == "surface" else "surface"
        load_region(state, state.regions[next_region])
        if next_region == "cave" and not state.quest_enter_cave_done:
            state.quest_enter_cave_done = True
            if not state.rewarded_enter_cave:
                state.coins += CAVE_REWARD_COINS
                state.rewarded_enter_cave = True
        state.status_message = f"Entered {next_region} dimension"
        return

    npc = nearest_npc(state)
    if npc is not None:
        if npc.quest_tag == "talk_elder" and not state.quest_talk_elder_done:
            state.quest_talk_elder_done = True
            if not state.rewarded_talk_elder:
                state.coins += ELDER_REWARD_COINS
                state.rewarded_talk_elder = True
            state.status_message = f"{npc.name}: {npc.dialogue} (+{ELDER_REWARD_COINS} coins)"
        else:
            state.status_message = f"{npc.name}: {npc.dialogue}"
        return

    building_name = state.building_names.get((state.player_x, state.player_y))
    if building_name == "Tavern":
        rumors = [
            "Rumor: Deeper cave rooms hide wardens with old coin caches.",
            "Rumor: Hunters gather near broken walls before raids.",
            "Rumor: Elders trust explorers who return from the cave.",
        ]
        rumor = rumors[state.tavern_rumor_index % len(rumors)]
        state.tavern_rumor_index += 1
        if state.quest_talk_elder_done and not state.quest_hear_rumor_done:
            state.quest_hear_rumor_done = True
            if not state.rewarded_hear_rumor:
                state.coins += RUMOR_REWARD_COINS
                state.rewarded_hear_rumor = True
            state.status_message = f"{rumor} (+{RUMOR_REWARD_COINS} coins)"
        else:
            state.status_message = rumor
        return

    if building_name == "Blacksmith":
        if state.bolt_upgrade_level >= 4:
            state.status_message = "Blacksmith: Your crossbow is already maxed"
            return
        cost = blacksmith_upgrade_cost(state.bolt_upgrade_level)
        if state.coins < cost:
            state.status_message = f"Blacksmith: Need {cost} coins for upgrade"
            return
        state.coins -= cost
        state.bolt_upgrade_level += 1
        state.status_message = f"Blacksmith: Crossbow range upgraded to level {state.bolt_upgrade_level}"
        return

    state.status_message = "Nothing to interact with"


def spawn_entities(
    width: int,
    height: int,
    tiers: list[list[int]],
    player_x: int,
    player_y: int,
    blocked_tiles: set[tuple[int, int]],
    villages: list[Village],
) -> tuple[set[tuple[int, int]], list[tuple[int, int]], list[tuple[int, int]], list[tuple[int, int]]]:
    """Spawn cactuses and animals mostly on flatter, drier-looking regions."""

    def too_close_to_village(x: int, y: int) -> bool:
        for wx, wy in blocked_tiles:
            if abs(x - wx) + abs(y - wy) <= VILLAGE_MOB_BUFFER:
                return True
        return False

    def inside_village_walls(x: int, y: int) -> bool:
        for village in villages:
            if village.left < x < village.right and village.top < y < village.bottom:
                return True
        return False

    def distance_to_village_rect(x: int, y: int, village: Village) -> int:
        if village.left <= x <= village.right:
            dx = 0
        else:
            dx = min(abs(x - village.left), abs(x - village.right))

        if village.top <= y <= village.bottom:
            dy = 0
        else:
            dy = min(abs(y - village.top), abs(y - village.bottom))

        return dx + dy

    total_tiles = width * height
    cactus_target = max(12, int(total_tiles * CACTUS_DENSITY))
    animal_target = max(6, int(total_tiles * ANIMAL_DENSITY))
    hostile_target = max(HOSTILE_MIN_COUNT, int(total_tiles * HOSTILE_DENSITY))
    hunter_target = max(HUNTER_MIN_COUNT, int(total_tiles * HUNTER_DENSITY))

    valid_for_life: list[tuple[int, int]] = []
    for y in range(height):
        for x in range(width):
            tier = tiers[y][x]
            # Favor upper-mid terraces for a sparse dry-biome vibe.
            if tier in (2, 3):
                if abs(x - player_x) + abs(y - player_y) > 8:
                    if (x, y) not in blocked_tiles:
                        if not too_close_to_village(x, y):
                            valid_for_life.append((x, y))

    random.shuffle(valid_for_life)

    cactuses: set[tuple[int, int]] = set()
    for pos in valid_for_life:
        if len(cactuses) >= cactus_target:
            break
        if inside_village_walls(pos[0], pos[1]):
            continue
        cactuses.add(pos)

    animals: list[tuple[int, int]] = []
    hostiles: list[tuple[int, int]] = []
    hunters: list[tuple[int, int]] = []
    for pos in valid_for_life[cactus_target:]:
        if len(animals) >= animal_target:
            break
        if pos not in cactuses:
            animals.append(pos)

    used = set(cactuses)
    used.update(animals)
    hostile_candidates: list[tuple[int, tuple[int, int]]] = []
    for pos in valid_for_life[cactus_target + animal_target :]:
        if pos in used:
            continue
        # Keep dangerous mobs farther from spawn.
        if abs(pos[0] - player_x) + abs(pos[1] - player_y) < 22:
            continue

        if villages:
            village_dist = min(distance_to_village_rect(pos[0], pos[1], v) for v in villages)
        else:
            village_dist = width + height
        hostile_candidates.append((village_dist, pos))

    near_floor = [pos for dist, pos in hostile_candidates if dist >= HOSTILE_MIN_VILLAGE_DISTANCE]
    random.shuffle(near_floor)
    hostiles = near_floor[:hostile_target]

    # Fallback if map constraints cannot satisfy full target count.
    if len(hostiles) < hostile_target:
        hostile_candidates.sort(key=lambda item: item[0], reverse=True)
        existing = set(hostiles)
        for _, pos in hostile_candidates:
            if len(hostiles) >= hostile_target:
                break
            if pos in existing:
                continue
            hostiles.append(pos)
            existing.add(pos)

    used.update(hostiles)
    hunter_candidates: list[tuple[int, tuple[int, int]]] = []
    for pos in valid_for_life[cactus_target + animal_target :]:
        if pos in used:
            continue
        if abs(pos[0] - player_x) + abs(pos[1] - player_y) < 26:
            continue
        if villages:
            village_dist = min(distance_to_village_rect(pos[0], pos[1], v) for v in villages)
        else:
            village_dist = width + height
        if village_dist < HOSTILE_MIN_VILLAGE_DISTANCE:
            continue
        hunter_candidates.append((village_dist, pos))

    random.shuffle(hunter_candidates)
    hunters = [pos for _, pos in hunter_candidates[:hunter_target]]

    if len(hunters) < hunter_target:
        hunter_candidates.sort(key=lambda item: item[0], reverse=True)
        existing_hunters = set(hunters)
        for _, pos in hunter_candidates:
            if len(hunters) >= hunter_target:
                break
            if pos in existing_hunters:
                continue
            hunters.append(pos)
            existing_hunters.add(pos)

    return cactuses, animals, hostiles, hunters


def can_animal_step(
    tiers: list[list[int]],
    x0: int,
    y0: int,
    x1: int,
    y1: int,
) -> bool:
    """Animals follow the same no-too-steep climbing rule as the player."""
    height = len(tiers)
    width = len(tiers[0])
    if not (0 <= x1 < width and 0 <= y1 < height):
        return False

    current_tier = tiers[y0][x0]
    target_tier = tiers[y1][x1]
    if target_tier - current_tier > MAX_CLIMB_STEP:
        return False

    dx = x1 - x0
    dy = y1 - y0
    if target_tier > current_tier:
        look_x = x1 + dx
        look_y = y1 + dy
        if 0 <= look_x < width and 0 <= look_y < height:
            look_tier = tiers[look_y][look_x]
            if look_tier > target_tier:
                return False

    return True


def move_animals(state: GameState) -> None:
    """Move animals in random cardinal directions, avoiding collisions."""
    occupied = set(state.cactuses)
    occupied.update(state.house_tiles)
    for wall_pos in state.wall_tiles:
        occupied.add(wall_pos)
    occupied.add((state.player_x, state.player_y))
    occupied.update(state.villagers)
    occupied.update(state.hostiles)
    occupied.update(state.hunters)
    occupied.update(state.elite_hunters)
    original_animals = set(state.animals)

    moved: list[tuple[int, int]] = []
    for ax, ay in state.animals:
        candidates = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
        random.shuffle(candidates)

        next_pos = (ax, ay)
        for dx, dy in candidates:
            nx = ax + dx
            ny = ay + dy
            if (nx, ny) == (ax, ay):
                next_pos = (ax, ay)
                break
            if not can_animal_step(state.height_tiers, ax, ay, nx, ny):
                continue
            if (nx, ny) in occupied:
                continue
            if (nx, ny) in original_animals:
                continue
            next_pos = (nx, ny)
            break

        moved.append(next_pos)
        occupied.add(next_pos)

    state.animals = moved


def kill_player(state: GameState, reason: str) -> None:
    """Put player in dead state and leave a death marker tile."""
    if state.player_dead:
        return
    state.player_dead = True
    state.death_marker = (state.player_x, state.player_y)
    state.pending_move = (0, 0)
    state.status_message = reason


def move_hostiles(state: GameState) -> None:
    """Move hostile mobs. They wander and bias toward the player at short range."""

    def village_buffer_contains(village: Village, x: int, y: int, radius: int) -> bool:
        if village.left - radius <= x <= village.right + radius:
            if village.top - radius <= y <= village.bottom + radius:
                return True
        return False

    def inside_village_buffer(x: int, y: int) -> bool:
        for village in state.villages:
            if village_buffer_contains(village, x, y, VILLAGE_MOB_BUFFER):
                return True
        return False

    occupied = set(state.cactuses)
    occupied.update(state.house_tiles)
    occupied.update(state.wall_tiles.keys())
    occupied.update(state.animals)
    occupied.update(state.hunters)
    occupied.update(state.elite_hunters)
    original_hostiles = set(state.hostiles)

    moved: list[tuple[int, int]] = []
    for hx, hy in state.hostiles:
        dx_to_player = state.player_x - hx
        dy_to_player = state.player_y - hy
        dist = abs(dx_to_player) + abs(dy_to_player)

        candidates: list[tuple[int, int]]
        chase_mode = (
            not state.player_dead
            and dist <= HOSTILE_CHASE_RADIUS
            and (dist <= 8 or random.random() < HOSTILE_CHASE_FOCUS_CHANCE)
        )
        if chase_mode:
            primary: list[tuple[int, int]] = []
            if abs(dx_to_player) >= abs(dy_to_player):
                step_x = 1 if dx_to_player > 0 else -1 if dx_to_player < 0 else 0
                if step_x != 0:
                    primary.append((step_x, 0))
                step_y = 1 if dy_to_player > 0 else -1 if dy_to_player < 0 else 0
                if step_y != 0:
                    primary.append((0, step_y))
            else:
                step_y = 1 if dy_to_player > 0 else -1 if dy_to_player < 0 else 0
                if step_y != 0:
                    primary.append((0, step_y))
                step_x = 1 if dx_to_player > 0 else -1 if dx_to_player < 0 else 0
                if step_x != 0:
                    primary.append((step_x, 0))

            rest = [(1, 0), (-1, 0), (0, 1), (0, -1)]
            random.shuffle(rest)
            candidates = primary + [m for m in rest if m not in primary] + [(0, 0)]
        else:
            candidates = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
            random.shuffle(candidates)

        next_pos = (hx, hy)
        for dx, dy in candidates:
            nx = hx + dx
            ny = hy + dy
            if (nx, ny) == (hx, hy):
                next_pos = (hx, hy)
                break
            if not can_animal_step(state.height_tiers, hx, hy, nx, ny):
                continue
            if inside_village_buffer(nx, ny):
                continue
            if (nx, ny) in occupied:
                continue
            if (nx, ny) in original_hostiles:
                continue
            next_pos = (nx, ny)
            break

        moved.append(next_pos)
        occupied.add(next_pos)

    state.hostiles = moved

    if not state.player_dead and (state.player_x, state.player_y) in set(state.hostiles):
        kill_player(state, "Killed by hostile mob")


def move_hunters(state: GameState) -> None:
    """Hunters stalk people outside villages and attack player or villagers."""

    def village_buffer_contains(village: Village, x: int, y: int, radius: int) -> bool:
        if village.left - radius <= x <= village.right + radius:
            if village.top - radius <= y <= village.bottom + radius:
                return True
        return False

    def village_breached(village: Village) -> bool:
        for wall_pos in village.wall_positions:
            if wall_pos not in state.wall_tiles:
                return True
        return False

    def any_breached_village() -> bool:
        return any(village_breached(village) for village in state.villages)

    def nearest_breached_village(x: int, y: int) -> tuple[Village | None, int]:
        nearest: Village | None = None
        nearest_dist = 10**9
        for village in state.villages:
            if not village_breached(village):
                continue
            cx = (village.left + village.right) // 2
            cy = (village.top + village.bottom) // 2
            dist = abs(x - cx) + abs(y - cy)
            if dist < nearest_dist:
                nearest = village
                nearest_dist = dist
        return nearest, nearest_dist

    def inside_village_buffer(x: int, y: int) -> bool:
        for village in state.villages:
            if village_buffer_contains(village, x, y, VILLAGE_MOB_BUFFER):
                if village_breached(village):
                    continue
                return True
        return False

    occupied = set(state.cactuses)
    occupied.update(state.house_tiles)
    occupied.update(state.wall_tiles.keys())
    occupied.update(state.animals)
    occupied.update(state.hostiles)
    occupied.update(state.elite_hunters)
    original_hunters = set(state.hunters)

    moved: list[tuple[int, int]] = []
    villagers_set = set(state.villagers)

    for kx, ky in state.hunters:
        targets: list[tuple[int, int]] = []

        intrude_mode = False
        breached_village, breached_dist = nearest_breached_village(kx, ky)
        if (
            breached_village is not None
            and breached_dist <= HUNTER_INTRUSION_RADIUS
            and random.random() < HUNTER_INTRUSION_CHANCE
        ):
            in_villagers = [
                (vx, vy)
                for vx, vy in villagers_set
                if breached_village.left < vx < breached_village.right
                and breached_village.top < vy < breached_village.bottom
            ]
            if in_villagers:
                # Opportunistic hunters may switch focus to breached-village villagers.
                targets = in_villagers
                intrude_mode = True

        nearest: tuple[int, int] | None = None
        nearest_dist = 10**9
        for tx, ty in targets:
            dist = abs(tx - kx) + abs(ty - ky)
            if dist < nearest_dist:
                nearest_dist = dist
                nearest = (tx, ty)

        chase_mode = nearest is not None and nearest_dist <= HUNTER_HUNT_RADIUS
        candidates: list[tuple[int, int]]
        if intrude_mode and nearest is not None:
            tx, ty = nearest
            dx_to_target = tx - kx
            dy_to_target = ty - ky

            if abs(dx_to_target) >= abs(dy_to_target):
                primary_step = (
                    (1 if dx_to_target > 0 else -1 if dx_to_target < 0 else 0),
                    0,
                )
                secondary_step = (
                    0,
                    (1 if dy_to_target > 0 else -1 if dy_to_target < 0 else 0),
                )
            else:
                primary_step = (
                    0,
                    (1 if dy_to_target > 0 else -1 if dy_to_target < 0 else 0),
                )
                secondary_step = (
                    (1 if dx_to_target > 0 else -1 if dx_to_target < 0 else 0),
                    0,
                )

            # In breach mode, heavily bias toward direct pursuit of villagers.
            if random.random() < HUNTER_INTRUSION_DIRECTION_BIAS and primary_step != (0, 0):
                candidates = [primary_step]
                if secondary_step != (0, 0) and secondary_step != primary_step:
                    candidates.append(secondary_step)
                candidates.extend([(1, 0), (-1, 0), (0, 1), (0, -1), (0, 0)])
            else:
                rest = [(1, 0), (-1, 0), (0, 1), (0, -1), (0, 0)]
                random.shuffle(rest)
                candidates = rest
        elif chase_mode and nearest is not None:
            tx, ty = nearest
            primary: list[tuple[int, int]] = []
            dx_to_target = tx - kx
            dy_to_target = ty - ky
            if abs(dx_to_target) >= abs(dy_to_target):
                step_x = 1 if dx_to_target > 0 else -1 if dx_to_target < 0 else 0
                if step_x != 0:
                    primary.append((step_x, 0))
                step_y = 1 if dy_to_target > 0 else -1 if dy_to_target < 0 else 0
                if step_y != 0:
                    primary.append((0, step_y))
            else:
                step_y = 1 if dy_to_target > 0 else -1 if dy_to_target < 0 else 0
                if step_y != 0:
                    primary.append((0, step_y))
                step_x = 1 if dx_to_target > 0 else -1 if dx_to_target < 0 else 0
                if step_x != 0:
                    primary.append((step_x, 0))

            rest = [(1, 0), (-1, 0), (0, 1), (0, -1)]
            random.shuffle(rest)
            candidates = primary + [m for m in rest if m not in primary] + [(0, 0)]
        else:
            candidates = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
            random.shuffle(candidates)

        next_pos = (kx, ky)
        for dx, dy in candidates:
            nx = kx + dx
            ny = ky + dy
            if (nx, ny) == (kx, ky):
                next_pos = (kx, ky)
                break
            if inside_village_buffer(nx, ny) and not intrude_mode:
                continue
            if (nx, ny) in villagers_set:
                if intrude_mode:
                    villagers_set.remove((nx, ny))
                    next_pos = (nx, ny)
                    break
                continue
            if not can_animal_step(state.height_tiers, kx, ky, nx, ny):
                continue
            if (nx, ny) in occupied:
                continue
            if (nx, ny) in original_hunters:
                continue
            next_pos = (nx, ny)
            break

        moved.append(next_pos)
        occupied.add(next_pos)

    state.hunters = moved
    hunters_set = set(state.hunters)

    if villagers_set:
        state.villagers = [v for v in villagers_set if v not in hunters_set]
    else:
        state.villagers = []


def move_elite_hunters(state: GameState) -> None:
    """Elite cave hunters aggressively path toward the player."""
    if not state.elite_hunters:
        return

    occupied = set(state.cactuses)
    occupied.update(state.house_tiles)
    occupied.update(state.wall_tiles.keys())
    occupied.update(state.animals)
    occupied.update(state.hostiles)
    occupied.update(state.hunters)
    originals = set(state.elite_hunters)

    moved: list[tuple[int, int]] = []
    for ex, ey in state.elite_hunters:
        dx_to_player = state.player_x - ex
        dy_to_player = state.player_y - ey
        primary: list[tuple[int, int]] = []
        if abs(dx_to_player) >= abs(dy_to_player):
            step_x = 1 if dx_to_player > 0 else -1 if dx_to_player < 0 else 0
            if step_x != 0:
                primary.append((step_x, 0))
            step_y = 1 if dy_to_player > 0 else -1 if dy_to_player < 0 else 0
            if step_y != 0:
                primary.append((0, step_y))
        else:
            step_y = 1 if dy_to_player > 0 else -1 if dy_to_player < 0 else 0
            if step_y != 0:
                primary.append((0, step_y))
            step_x = 1 if dx_to_player > 0 else -1 if dx_to_player < 0 else 0
            if step_x != 0:
                primary.append((step_x, 0))

        rest = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        random.shuffle(rest)
        candidates = primary + [m for m in rest if m not in primary] + [(0, 0)]

        next_pos = (ex, ey)
        for dx, dy in candidates:
            nx = ex + dx
            ny = ey + dy
            if (nx, ny) == (ex, ey):
                next_pos = (ex, ey)
                break
            if not can_animal_step(state.height_tiers, ex, ey, nx, ny):
                continue
            if (nx, ny) in occupied:
                continue
            if (nx, ny) in originals:
                continue
            next_pos = (nx, ny)
            break

        moved.append(next_pos)
        occupied.add(next_pos)

    state.elite_hunters = moved

    if not state.player_dead and (state.player_x, state.player_y) in set(state.elite_hunters):
        kill_player(state, "Slain by cave warden")


def move_villagers(state: GameState) -> None:
    """Villagers wander only inside their village walls and avoid houses."""
    if not state.villagers:
        return

    gate_set = set(state.gate_tiles)
    occupied = set(state.villagers)
    occupied.add((state.player_x, state.player_y))
    occupied.update(state.animals)

    moved: list[tuple[int, int]] = []
    for vx, vy in state.villagers:
        occupied.discard((vx, vy))
        options = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
        random.shuffle(options)

        chosen = (vx, vy)
        for dx, dy in options:
            nx = vx + dx
            ny = vy + dy
            pos = (nx, ny)
            if pos == (vx, vy):
                chosen = pos
                break
            if pos in occupied:
                continue
            if pos in state.house_tiles:
                continue
            if pos in state.wall_tiles and pos not in gate_set:
                continue
            if not can_animal_step(state.height_tiers, vx, vy, nx, ny):
                continue

            # Keep villagers inside some village interior.
            in_village = False
            for village in state.villages:
                if village.left < nx < village.right and village.top < ny < village.bottom:
                    in_village = True
                    break
            if not in_village:
                continue

            chosen = pos
            break

        moved.append(chosen)
        occupied.add(chosen)

    state.villagers = moved


def apply_player_move(state: GameState, move_dx: int, move_dy: int) -> None:
    """Apply one player step with terrain and obstacle checks."""
    if move_dx == 0 and move_dy == 0:
        return

    if state.player_dead:
        return

    next_x = state.player_x + move_dx
    next_y = state.player_y + move_dy

    target_x = clamp(next_x, 0, WORLD_WIDTH - 1)
    target_y = clamp(next_y, 0, WORLD_HEIGHT - 1)

    current_tier = state.height_tiers[state.player_y][state.player_x]
    target_tier = state.height_tiers[target_y][target_x]

    # Block movement if this direction climbs too aggressively.
    too_steep = False
    if target_tier - current_tier > MAX_CLIMB_STEP:
        too_steep = True
    elif target_tier > current_tier:
        look_x = target_x + move_dx
        look_y = target_y + move_dy
        if 0 <= look_x < WORLD_WIDTH and 0 <= look_y < WORLD_HEIGHT:
            look_tier = state.height_tiers[look_y][look_x]
            if look_tier > target_tier:
                too_steep = True

    if too_steep:
        state.status_message = "Too steep to climb"
        return

    if (target_x, target_y) in state.wall_tiles and (target_x, target_y) not in state.gate_tiles:
        state.status_message = "Blocked by village wall"
        return

    if (target_x, target_y) in state.house_tiles:
        state.status_message = "Blocked by house"
        return

    if (target_x, target_y) in state.cactuses:
        state.status_message = "Blocked by cactus"
        return

    if (target_x, target_y) in set(state.hostiles):
        kill_player(state, "Killed by hostile mob")
        return

    if (target_x, target_y) in set(state.hunters):
        kill_player(state, "Killed by hunter")
        return

    if (target_x, target_y) in set(state.elite_hunters):
        kill_player(state, "Slain by cave warden")
        return

    state.player_x = target_x
    state.player_y = target_y
    state.status_message = ""


def fire_crossbow(state: GameState) -> None:
    """Start a bolt that advances one tile per simulation step."""
    if state.player_dead:
        return

    if state.active_shot_pos is not None:
        state.status_message = "Crossbow reloading"
        return

    dx, dy = state.facing
    if dx == 0 and dy == 0:
        dx, dy = (1, 0)

    state.active_shot_pos = (state.player_x, state.player_y)
    state.active_shot_dir = (dx, dy)
    state.active_shot_char = ARROW_BY_DIRECTION.get((dx, dy), ">")
    state.active_shot_remaining = BOLT_RANGE + (state.bolt_upgrade_level * 4)
    state.last_shot_step = time.monotonic()
    state.status_message = "Bolt fired"


def advance_shot(state: GameState) -> None:
    """Advance one projectile tile and resolve the first collision."""
    if state.active_shot_pos is None or state.active_shot_remaining <= 0:
        state.active_shot_pos = None
        return

    sx, sy = state.active_shot_pos
    dx, dy = state.active_shot_dir
    nx = sx + dx
    ny = sy + dy

    if not (0 <= nx < WORLD_WIDTH and 0 <= ny < WORLD_HEIGHT):
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "Bolt lost"
        return

    state.active_shot_pos = (nx, ny)
    state.active_shot_remaining -= 1
    pos = (nx, ny)

    source_tier = state.height_tiers[sy][sx]
    target_tier = state.height_tiers[ny][nx]
    if target_tier - source_tier > MAX_CLIMB_STEP:
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "Bolt hits stone"
        return

    if pos in state.wall_tiles and pos not in state.gate_tiles:
        del state.wall_tiles[pos]
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "Wall destroyed"
        return

    if pos in state.house_tiles:
        state.house_tiles.remove(pos)
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "House damaged"
        return

    if pos in state.cactuses:
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "Bolt hit cactus"
        return

    if pos in set(state.hunters):
        state.hunters = [k for k in state.hunters if k != pos]
        state.mob_graves.add(pos)
        state.threat_kills += 1
        state.coins += 2
        if state.threat_kills >= QUEST_KILL_TARGET:
            if not state.quest_threat_hunt_done:
                state.quest_threat_hunt_done = True
                if not state.rewarded_threat_hunt:
                    state.coins += THREAT_REWARD_COINS
                    state.rewarded_threat_hunt = True
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "You shot a hunter"
        return

    if pos in set(state.hostiles):
        state.hostiles = [h for h in state.hostiles if h != pos]
        state.mob_graves.add(pos)
        state.threat_kills += 1
        state.coins += 1
        if state.threat_kills >= QUEST_KILL_TARGET:
            if not state.quest_threat_hunt_done:
                state.quest_threat_hunt_done = True
                if not state.rewarded_threat_hunt:
                    state.coins += THREAT_REWARD_COINS
                    state.rewarded_threat_hunt = True
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "You shot a hostile"
        return

    if pos in set(state.elite_hunters):
        state.elite_hunters = [e for e in state.elite_hunters if e != pos]
        state.mob_graves.add(pos)
        state.elite_kills += 1
        state.coins += 5
        if state.elite_kills >= ELITE_KILL_TARGET and not state.quest_slay_wardens_done:
            state.quest_slay_wardens_done = True
            if not state.rewarded_slay_wardens:
                state.coins += ELITE_REWARD_COINS
                state.rewarded_slay_wardens = True
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "You dropped a cave warden"
        return

    if pos in set(state.animals):
        state.animals = [a for a in state.animals if a != pos]
        state.mob_graves.add(pos)
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "You shot an animal"
        return

    if pos in set(state.villagers):
        state.villagers = [v for v in state.villagers if v != pos]
        state.mob_graves.add(pos)
        state.active_shot_pos = None
        state.active_shot_remaining = 0
        state.status_message = "You shot a villager"
        return

    if state.active_shot_remaining <= 0:
        state.active_shot_pos = None
        state.status_message = "Bolt missed"


def draw_journal(stdscr: curses.window, state: GameState) -> None:
    """Render a simple full-screen quest/economy journal."""
    stdscr.erase()
    term_h, term_w = stdscr.getmaxyx()
    lines = build_quest_journal_lines(state)

    for index, line in enumerate(lines):
        if index >= term_h:
            break
        try:
            stdscr.addnstr(index, 0, line, max(1, term_w - 1))
        except curses.error:
            pass
    stdscr.refresh()


def draw(stdscr: curses.window, state: GameState) -> None:
    if state.journal_open:
        draw_journal(stdscr, state)
        return

    stdscr.erase()
    term_h, term_w = stdscr.getmaxyx()

    if term_h < HUD_HEIGHT + 1 or term_w < 2:
        try:
            stdscr.addstr(0, 0, "Terminal too small. Resize window.")
            stdscr.refresh()
        except curses.error:
            pass
        return

    view_h = max(1, term_h - HUD_HEIGHT)
    view_w = max(1, term_w)

    half_h = view_h // 2
    half_w = view_w // 2

    top = max(0, min(len(state.world) - view_h, state.player_y - half_h))
    left = max(0, min(len(state.world[0]) - view_w, state.player_x - half_w))

    offscreen_hostile_count = 0
    offscreen_hunter_count = 0
    offscreen_elite_count = 0
    for hx, hy in state.hostiles:
        if not (left <= hx < left + view_w and top <= hy < top + view_h):
            offscreen_hostile_count += 1
    for kx, ky in state.hunters:
        if not (left <= kx < left + view_w and top <= ky < top + view_h):
            offscreen_hunter_count += 1
    for ex, ey in state.elite_hunters:
        if not (left <= ex < left + view_w and top <= ey < top + view_h):
            offscreen_elite_count += 1

    header = (
        f"{PROJECTION_NAME} [{state.current_region}]  "
        f"coins:{state.coins}  bolt:{state.bolt_upgrade_level}  "
        f"Y:{len(state.hostiles)} K:{len(state.hunters)} M:{len(state.elite_hunters)}"
    )
    controls = (
        f"move:arrows act:E shoot:F journal:J regen:R quit:Q"
        f"  offscreen Y/K/M:{offscreen_hostile_count}/{offscreen_hunter_count}/{offscreen_elite_count}"
    )
    if state.status_message:
        controls += f"  | {state.status_message}"

    info_width = max(1, term_w - 1)
    try:
        stdscr.addnstr(0, 0, header, info_width)
        stdscr.addnstr(1, 0, controls, info_width)
    except curses.error:
        pass

    def distance_from_player(wx: int, wy: int) -> int:
        return abs(wx - state.player_x) + abs(wy - state.player_y)

    def draw_world_char(wx: int, wy: int, ch: str) -> None:
        if not (top <= wy < top + view_h and left <= wx < left + view_w):
            return
        sx = wx - left
        sy = wy - top + HUD_HEIGHT
        if HUD_HEIGHT <= sy < term_h and 0 <= sx < term_w:
            try:
                stdscr.addch(sy, sx, ch)
            except curses.error:
                pass

    def structure_visible(wx: int, wy: int) -> bool:
        return distance_from_player(wx, wy) <= STRUCTURE_VISIBILITY_RADIUS

    def entity_visible(wx: int, wy: int) -> bool:
        return distance_from_player(wx, wy) <= ENTITY_VISIBILITY_RADIUS

    for screen_y in range(view_h):
        world_y = top + screen_y
        if world_y >= len(state.world):
            break

        line = list(state.world[world_y][left : left + view_w])
        for index, tile in enumerate(line):
            world_x = left + index
            dist = distance_from_player(world_x, world_y)
            if dist > TERRAIN_VISIBILITY_RADIUS:
                line[index] = " "
            elif dist > DISTANT_TERRAIN_SIMPLIFY_RADIUS and tile in ("/", "\\", "|", "-", "~", "^"):
                line[index] = "."

        try:
            stdscr.addnstr(screen_y + HUD_HEIGHT, 0, "".join(line), view_w)
        except curses.error:
            # Safe during terminal resize or edge clipping.
            pass

    for cx, cy in state.cactuses:
        if structure_visible(cx, cy):
            draw_world_char(cx, cy, CACTUS_CHAR)

    for (wx, wy), w_char in state.wall_tiles.items():
        if structure_visible(wx, wy):
            draw_world_char(wx, wy, w_char)

    for cx, cy in state.cave_tiles:
        if structure_visible(cx, cy):
            draw_world_char(cx, cy, CAVE_CHAR)

    for (bx, by), b_char in state.building_tiles.items():
        if structure_visible(bx, by):
            draw_world_char(bx, by, b_char)

    for hx, hy in state.house_tiles:
        if structure_visible(hx, hy):
            draw_world_char(hx, hy, HOUSE_CHAR)

    for ax, ay in state.animals:
        if entity_visible(ax, ay):
            draw_world_char(ax, ay, ANIMAL_CHAR)

    for hx, hy in state.hostiles:
        if entity_visible(hx, hy):
            draw_world_char(hx, hy, HOSTILE_CHAR)

    for kx, ky in state.hunters:
        if entity_visible(kx, ky):
            draw_world_char(kx, ky, HUNTER_CHAR)

    for ex, ey in state.elite_hunters:
        if entity_visible(ex, ey):
            draw_world_char(ex, ey, ELITE_HUNTER_CHAR)

    for vx, vy in state.villagers:
        if entity_visible(vx, vy):
            draw_world_char(vx, vy, PLAYER_CHAR)

    for npc in state.npcs:
        if entity_visible(npc.x, npc.y):
            draw_world_char(npc.x, npc.y, NPC_CHAR)

    for gx, gy in state.mob_graves:
        if entity_visible(gx, gy):
            draw_world_char(gx, gy, DEAD_CHAR)

    if state.active_shot_pos is not None:
        tx, ty = state.active_shot_pos
        if entity_visible(tx, ty):
            draw_world_char(tx, ty, state.active_shot_char)

    if state.death_marker is not None:
        dx, dy = state.death_marker
        if structure_visible(dx, dy):
            draw_world_char(dx, dy, DEAD_CHAR)

    if not state.player_dead:
        player_screen_y = state.player_y - top + HUD_HEIGHT
        player_screen_x = state.player_x - left

        if HUD_HEIGHT <= player_screen_y < term_h and 0 <= player_screen_x < term_w:
            try:
                stdscr.addch(player_screen_y, player_screen_x, PLAYER_CHAR)
            except curses.error:
                pass

        fx, fy = state.facing
        if fx != 0 or fy != 0:
            marker_x = state.player_x + fx
            marker_y = state.player_y + fy
            marker_char = ARROW_BY_DIRECTION.get((fx, fy), ">")
            draw_world_char(marker_x, marker_y, marker_char)

    stdscr.refresh()


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def main(stdscr: curses.window) -> None:
    try:
        curses.curs_set(0)
    except curses.error:
        # Some terminals do not allow changing cursor visibility.
        pass
    stdscr.keypad(True)
    stdscr.nodelay(False)
    stdscr.timeout(10)

    random.seed(time.time())

    surface_region = build_surface_region(WORLD_WIDTH, WORLD_HEIGHT)
    cave_region = build_cave_region(WORLD_WIDTH, WORLD_HEIGHT)
    regions = {
        "surface": surface_region,
        "cave": cave_region,
    }

    world = surface_region.world
    tiers = surface_region.height_tiers
    player_x = surface_region.player_x
    player_y = surface_region.player_y
    now = time.monotonic()
    state = GameState(
        world=world,
        height_tiers=tiers,
        player_x=player_x,
        player_y=player_y,
        cactuses=surface_region.cactuses,
        animals=surface_region.animals,
        hostiles=surface_region.hostiles,
        hunters=surface_region.hunters,
        elite_hunters=surface_region.elite_hunters,
        wall_tiles=surface_region.wall_tiles,
        gate_tiles=surface_region.gate_tiles,
        house_tiles=surface_region.house_tiles,
        villages=surface_region.villages,
        villagers=surface_region.villagers,
        mob_graves=surface_region.mob_graves,
        cave_tiles=surface_region.cave_tiles,
        building_tiles=surface_region.building_tiles,
        building_names=surface_region.building_names,
        npcs=surface_region.npcs,
        regions=regions,
        current_region="surface",
        last_animal_step=now,
        last_hostile_step=now,
        last_hunter_step=now,
        last_elite_step=now,
        last_villager_step=now,
        last_player_step=now,
        last_shot_step=now,
    )

    next_frame_time = now

    while True:
        key = stdscr.getch()
        if key in (ord("q"), ord("Q")):
            state.quit_requested = True

        if key in (ord("r"), ord("R")):
            state.regions["surface"] = build_surface_region(WORLD_WIDTH, WORLD_HEIGHT)
            state.regions["cave"] = build_cave_region(WORLD_WIDTH, WORLD_HEIGHT)
            load_region(state, state.regions["surface"])
            state.pending_move = (0, 0)
            state.facing = (1, 0)
            state.active_shot_pos = None
            state.active_shot_remaining = 0
            state.player_dead = False
            state.death_marker = None
            state.quest_talk_elder_done = False
            state.quest_enter_cave_done = False
            state.quest_threat_hunt_done = False
            state.quest_hear_rumor_done = False
            state.quest_slay_wardens_done = False
            state.rewarded_talk_elder = False
            state.rewarded_enter_cave = False
            state.rewarded_threat_hunt = False
            state.rewarded_hear_rumor = False
            state.rewarded_slay_wardens = False
            state.threat_kills = 0
            state.elite_kills = 0
            state.coins = 0
            state.bolt_upgrade_level = 0
            state.tavern_rumor_index = 0
            state.journal_open = False
            reset_now = time.monotonic()
            state.last_animal_step = reset_now
            state.last_hostile_step = reset_now
            state.last_hunter_step = reset_now
            state.last_elite_step = reset_now
            state.last_villager_step = reset_now
            state.last_player_step = reset_now
            state.last_shot_step = reset_now
            next_frame_time = reset_now
            state.status_message = ""

        if not state.player_dead and not state.journal_open:
            if key == curses.KEY_LEFT:
                state.pending_move = (-1, 0)
                state.facing = (-1, 0)
            elif key == curses.KEY_RIGHT:
                state.pending_move = (1, 0)
                state.facing = (1, 0)
            elif key == curses.KEY_UP:
                state.pending_move = (0, -1)
                state.facing = (0, -1)
            elif key == curses.KEY_DOWN:
                state.pending_move = (0, 1)
                state.facing = (0, 1)
            elif key in (ord("e"), ord("E")):
                interact(state)
            elif key in (ord("f"), ord("F")):
                fire_crossbow(state)

        if key in (ord("j"), ord("J")):
            state.journal_open = not state.journal_open

        now = time.monotonic()

        if state.quit_requested:
            break

        if now < next_frame_time:
            continue

        while now - state.last_animal_step >= ANIMAL_MOVE_INTERVAL:
            move_animals(state)
            state.last_animal_step += ANIMAL_MOVE_INTERVAL
        while now - state.last_hostile_step >= HOSTILE_MOVE_INTERVAL:
            move_hostiles(state)
            state.last_hostile_step += HOSTILE_MOVE_INTERVAL
        while now - state.last_hunter_step >= HUNTER_MOVE_INTERVAL:
            move_hunters(state)
            state.last_hunter_step += HUNTER_MOVE_INTERVAL
        while now - state.last_elite_step >= ELITE_HUNTER_MOVE_INTERVAL:
            move_elite_hunters(state)
            state.last_elite_step += ELITE_HUNTER_MOVE_INTERVAL
        while now - state.last_villager_step >= VILLAGER_MOVE_INTERVAL:
            move_villagers(state)
            state.last_villager_step += VILLAGER_MOVE_INTERVAL

        while now - state.last_player_step >= PLAYER_MOVE_INTERVAL:
            move_dx, move_dy = state.pending_move
            apply_player_move(state, move_dx, move_dy)
            state.pending_move = (0, 0)
            state.last_player_step += PLAYER_MOVE_INTERVAL

        while state.active_shot_pos is not None and now - state.last_shot_step >= BOLT_STEP_INTERVAL:
            advance_shot(state)
            state.last_shot_step += BOLT_STEP_INTERVAL

        draw(stdscr, state)
        next_frame_time += FRAME_INTERVAL
        if now > next_frame_time + FRAME_INTERVAL * 2:
            next_frame_time = now


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except curses.error as err:
        print("Terminal does not fully support curses mode in this session.")
        print("Run this in a standard terminal (bash/zsh) and try again.")
        print(f"Details: {err}")
