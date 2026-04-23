"""Session state management for maze navigator."""

import random
import time
from dataclasses import dataclass, field

import segno

from app import db
from app.maze import (
    DIRECTION_DELTA,
    DIRECTION_NAMES,
    EAST,
    NAME_FROM_DIR,
    NORTH,
    SOUTH,
    WEST,
    GatedMaze,
    generate_maze_with_gates,
)
from app.puzzles import ComboLock, Riddle, check_riddle_answer, pick_combo_lock, pick_riddles

DIR_FROM_NAME = {"north": NORTH, "south": SOUTH, "east": EAST, "west": WEST}


@dataclass
class Session:
    """Holds all state for one candidate's maze run."""

    token: str
    gated_maze: GatedMaze
    position: tuple[int, int]
    riddles: list[Riddle]
    combo_lock: ComboLock
    gates_unlocked: list[bool]
    completed: bool
    started_at: float
    completed_at: float | None = None
    in_lobby: bool = True

    # QR code matrix (49x49, 0=light 1=dark)
    qr_matrix: list[list[int]] = field(default_factory=list)
    qr_payload: str = ""

    # Bucket puzzle (gate 0)
    rope_room: tuple[int, int] = (0, 0)
    pool_room: tuple[int, int] = (0, 0)
    bucket_room: tuple[int, int] = (0, 0)
    gate0_direction: str = ""  # direction from rope_room toward gate 0
    has_bucket: bool = False
    bucket_has_water: bool = False
    rope_bucket_fills: int = 0  # 0, 1, or 2

    def _cell_lighting(self) -> str:
        """Return 'dark' or 'well-lit' based on QR matrix at current position."""
        r, c = self.position
        if self.qr_matrix and r < len(self.qr_matrix) and c < len(self.qr_matrix[0]):
            return "dark" if self.qr_matrix[r][c] else "well-lit"
        return "dim"

    def _lobby_text(self) -> str:
        return (
            "You stand in a small chamber. Torchlight flickers on the walls.\n"
            "A sign reads:\n"
            "\n"
            '  "Welcome, adventurer. A maze lies ahead.\n'
            "   To move, send a POST request:\n"
            "\n"
            f"   POST /action/{self.token}\n"
            "   Content-Type: text/plain\n"
            "\n"
            "   north\n"
            "\n"
            "   You will be told what you see and which exits are available.\n"
            '   Some passages are blocked. Explore carefully."\n'
            "\n"
            "Exits: north."
        )

    def get_exits(self) -> list[str]:
        """Return direction names the player can actually move through."""
        if self.in_lobby:
            return ["north"]
        maze = self.gated_maze.maze
        r, c = self.position
        exits = []
        for direction_bit in DIRECTION_NAMES:
            if not maze.has_passage(r, c, direction_bit):
                continue
            dr, dc = DIRECTION_DELTA[direction_bit]
            nr, nc = r + dr, c + dc
            if not maze.in_bounds(nr, nc):
                continue
            gate_idx = self.gated_maze.gate_at(nr, nc)
            if gate_idx is not None and not self.gates_unlocked[gate_idx]:
                continue
            exits.append(NAME_FROM_DIR[direction_bit].lower())
        return exits

    def _adjacent_locked_gate(self) -> int | None:
        """Return the gate index of an adjacent locked gate, or None."""
        for cr, cc in self._cells_to_check():
            gate_idx = self.gated_maze.gate_at(cr, cc)
            if gate_idx is not None and not self.gates_unlocked[gate_idx]:
                # Skip bucket gates — they use a different unlock mechanism
                if self.gated_maze.gate_types[gate_idx] == "bucket":
                    continue
                return gate_idx
        return None

    def _cells_to_check(self) -> list[tuple[int, int]]:
        """Current cell + passable adjacent cells."""
        maze = self.gated_maze.maze
        r, c = self.position
        cells = [(r, c)]
        for direction_bit in DIRECTION_NAMES:
            if not maze.has_passage(r, c, direction_bit):
                continue
            dr, dc = DIRECTION_DELTA[direction_bit]
            nr, nc = r + dr, c + dc
            if maze.in_bounds(nr, nc):
                cells.append((nr, nc))
        return cells

    def _nearby_features(self) -> list[dict]:
        """Describe notable features in adjacent cells."""
        maze = self.gated_maze.maze
        r, c = self.position
        features = []
        for direction_bit in DIRECTION_NAMES:
            if not maze.has_passage(r, c, direction_bit):
                continue
            dr, dc = DIRECTION_DELTA[direction_bit]
            nr, nc = r + dr, c + dc
            if not maze.in_bounds(nr, nc):
                continue
            direction_name = NAME_FROM_DIR[direction_bit].lower()
            gate_idx = self.gated_maze.gate_at(nr, nc)
            if (nr, nc) == maze.exit:
                features.append({"direction": direction_name, "type": "exit"})
            elif gate_idx is not None:
                locked = not self.gates_unlocked[gate_idx]
                gate_type = self.gated_maze.gate_types[gate_idx]
                if gate_type == "bucket":
                    features.append(
                        {
                            "direction": direction_name,
                            "type": "iron_door",
                            "locked": locked,
                        }
                    )
                elif gate_type == "riddle":
                    features.append(
                        {
                            "direction": direction_name,
                            "type": "gate",
                            "locked": locked,
                        }
                    )
                else:
                    features.append(
                        {
                            "direction": direction_name,
                            "type": "lock",
                            "locked": locked,
                        }
                    )
        return features

    def _bucket_puzzle_text(self) -> str | None:
        """Return special room description text for bucket puzzle rooms, or None."""
        pos = self.position
        if pos == self.rope_room:
            d = self.gate0_direction
            if self.rope_bucket_fills == 0:
                return (
                    f"A large bucket hangs from a rope attached to the ceiling. "
                    f"The rope runs through a pulley to a heavy iron door to the {d}. "
                    f"The bucket is empty."
                )
            elif self.rope_bucket_fills == 1:
                return (
                    f"A large bucket hangs from a rope attached to the ceiling. "
                    f"The rope runs through a pulley to a heavy iron door to the {d}. "
                    f"The bucket is half full of water, but not heavy enough to open the door."
                )
            else:
                return f"A large bucket, full of water, rests on the ground. The iron door to the {d} stands open."
        if pos == self.pool_room:
            return "A shallow pool of clear water fills an alcove in the wall."
        if pos == self.bucket_room and not self.has_bucket:
            return "An empty bucket sits on the ground."
        return None

    def describe_room(self) -> str:
        """Build the Zork-style room description."""
        if self.in_lobby:
            return self._lobby_text()
        maze = self.gated_maze.maze
        r, c = self.position
        parts = []

        # Current cell
        lit = self._cell_lighting()
        gate_idx = self.gated_maze.gate_at(r, c)
        if (r, c) == maze.exit:
            parts.append(f"You have reached the end of the maze. The room is {lit}.")
            parts.append(
                'Something is etched into the wall: "Every room told you something. Step back and look at your map."'
            )
        elif gate_idx is not None:
            gt = self.gated_maze.gate_types[gate_idx]
            if gt == "bucket":
                if self.gates_unlocked[gate_idx]:
                    parts.append(f"You pass through the open iron door. The room is {lit}.")
                else:
                    parts.append(f"A heavy iron door blocks the passage. The room is {lit}.")
            elif gt == "riddle":
                if self.gates_unlocked[gate_idx]:
                    parts.append(f"You are at an open gate. The room is {lit}.")
                else:
                    parts.append(f"You stand before a locked gate. The room is {lit}.")
            else:
                if self.gates_unlocked[gate_idx]:
                    parts.append(f"You are at an open door. The room is {lit}.")
                else:
                    parts.append(f"You stand before a locked door with a numeric keypad. The room is {lit}.")
        else:
            parts.append(f"You are in a {lit} corridor.")

        # Bucket puzzle room text
        bucket_text = self._bucket_puzzle_text()
        if bucket_text:
            parts.append(bucket_text)

        # Nearby features
        for f in self._nearby_features():
            d = f["direction"]
            if f["type"] == "exit":
                parts.append(f"To the {d}, you see the exit.")
            elif f["type"] == "iron_door":
                if f["locked"]:
                    parts.append(f"To the {d}, a heavy iron door blocks the way.")
                else:
                    parts.append(f"To the {d}, an open iron door.")
            elif f["type"] == "gate":
                if f["locked"]:
                    parts.append(f"To the {d}, a locked gate blocks the way.")
                else:
                    parts.append(f"To the {d}, an open gate.")
            elif f["type"] == "lock":
                if f["locked"]:
                    parts.append(f"To the {d}, a locked door with a keypad.")
                else:
                    parts.append(f"To the {d}, an open door.")

        # Inventory hint
        if self.has_bucket:
            if self.bucket_has_water:
                parts.append("You are carrying a bucket of water.")
            else:
                parts.append("You are carrying an empty bucket.")

        # Puzzle text for adjacent locked gate (riddle/combo only)
        gate_idx = self._adjacent_locked_gate()
        if gate_idx is not None:
            gt = self.gated_maze.gate_types[gate_idx]
            if gt == "riddle":
                riddle = self.riddles[gate_idx]
                parts.append(f'The gate bears an inscription:\n"{riddle.riddle}"')
            elif gt == "combo":
                parts.append("The keypad has an inscription with the following clues:")
                for constraint in self.combo_lock.constraints:
                    parts.append(f"  - {constraint}")

        # Exits
        exits = self.get_exits()
        if exits:
            parts.append(f"Exits: {', '.join(exits)}.")
        else:
            parts.append("There are no exits.")

        return "\n".join(parts)

    def valid_actions(self) -> list[str]:
        """Return list of valid action strings."""
        actions = list(self.get_exits())
        actions.append("submit <answer>")
        # Riddle/combo gate actions
        gate_idx = self._adjacent_locked_gate()
        if gate_idx is not None:
            actions.append("say <answer>")
        # Bucket puzzle actions
        pos = self.position
        if pos == self.bucket_room and not self.has_bucket:
            actions.append("take bucket")
        if pos == self.pool_room and self.has_bucket and not self.bucket_has_water:
            actions.append("fill bucket")
        if pos == self.rope_room:
            if self.bucket_has_water and self.rope_bucket_fills < 2:
                actions.append("pour water")
            if self.rope_bucket_fills < 2:
                actions.append("pull rope")
        return actions

    def handle_action(self, action: str) -> str:
        """Process a text command. Returns plain text response."""
        action = action.strip()
        lower = action.lower()

        # Lobby: only "north" is valid
        if self.in_lobby:
            if lower == "north":
                self.in_lobby = False
                return self.describe_room()
            return "Unknown action. Valid actions: north"

        # Movement
        if lower in DIR_FROM_NAME:
            return self._handle_move(lower)

        # Say
        if lower.startswith("say "):
            answer = action[4:].strip()
            if not answer:
                return "Say what?"
            return self._handle_say(answer)

        # Submit answer (QR code URL)
        if lower.startswith("submit "):
            answer = action[7:].strip()
            if not answer:
                return "Submit what?"
            return self._handle_submit(answer)

        # Bucket puzzle actions
        if lower == "take bucket":
            return self._handle_take_bucket()
        if lower == "fill bucket":
            return self._handle_fill_bucket()
        if lower == "pour water":
            return self._handle_pour_water()
        if lower == "pull rope":
            return self._handle_pull_rope()

        # Invalid
        valid = self.valid_actions()
        return f"Unknown action. Valid actions: {', '.join(valid)}"

    def _handle_move(self, direction: str) -> str:
        direction_bit = DIR_FROM_NAME[direction]
        maze = self.gated_maze.maze
        r, c = self.position

        if not maze.has_passage(r, c, direction_bit):
            return f"You can't go {direction}.\n\n{self.describe_room()}"

        dr, dc = DIRECTION_DELTA[direction_bit]
        nr, nc = r + dr, c + dc

        if not maze.in_bounds(nr, nc):
            return f"You can't go {direction}.\n\n{self.describe_room()}"

        gate_idx = self.gated_maze.gate_at(nr, nc)
        if gate_idx is not None and not self.gates_unlocked[gate_idx]:
            gt = self.gated_maze.gate_types[gate_idx]
            if gt == "bucket":
                return f"A heavy iron door blocks your path to the {direction}.\n\n{self.describe_room()}"
            return f"A locked gate blocks your path to the {direction}.\n\n{self.describe_room()}"

        self.position = (nr, nc)
        return self.describe_room()

    def _handle_say(self, answer: str) -> str:
        gate_idx = self._adjacent_locked_gate()
        if gate_idx is None:
            return "There is nobody to talk to."

        gt = self.gated_maze.gate_types[gate_idx]
        if gt == "riddle":
            riddle = self.riddles[gate_idx]
            if check_riddle_answer(answer, riddle.accept):
                self.gates_unlocked[gate_idx] = True
                return f"The gate swings open.\n\n{self.describe_room()}"
            return "Nothing happens."
        elif gt == "combo":
            if answer.strip() == self.combo_lock.answer:
                self.gates_unlocked[gate_idx] = True
                return f"The door clicks open.\n\n{self.describe_room()}"
            return "The keypad buzzes. Wrong code."
        return "There is nobody to talk to."

    def _handle_take_bucket(self) -> str:
        if self.position != self.bucket_room:
            return f"There is no bucket here.\n\n{self.describe_room()}"
        if self.has_bucket:
            return "You already have a bucket."
        self.has_bucket = True
        return f"You pick up the bucket.\n\n{self.describe_room()}"

    def _handle_fill_bucket(self) -> str:
        if self.position != self.pool_room:
            return f"There is no water here.\n\n{self.describe_room()}"
        if not self.has_bucket:
            return "You have nothing to fill."
        if self.bucket_has_water:
            return "Your bucket is already full of water."
        self.bucket_has_water = True
        return f"You fill the bucket with water from the pool.\n\n{self.describe_room()}"

    def _handle_pour_water(self) -> str:
        if self.position != self.rope_room:
            return f"There is nothing to pour water into.\n\n{self.describe_room()}"
        if not self.bucket_has_water:
            return "Your bucket is empty."
        self.bucket_has_water = False
        self.rope_bucket_fills += 1
        if self.rope_bucket_fills >= 2:
            self.gates_unlocked[0] = True
            return (
                "You pour the water into the hanging bucket. It sinks to the ground "
                "under the weight, and the iron door groans open.\n\n" + self.describe_room()
            )
        return (
            "You pour the water into the hanging bucket. It sinks lower, "
            "but not enough to open the door.\n\n" + self.describe_room()
        )

    def _handle_pull_rope(self) -> str:
        if self.position != self.rope_room:
            return f"There is no rope here.\n\n{self.describe_room()}"
        if self.rope_bucket_fills >= 2:
            return "The door is already open."
        d = self.gate0_direction
        return (
            f"You pull the rope. The heavy iron door to the {d} creaks open. "
            f"But as soon as you release the rope, the door slams shut with a thunderous bang."
        )

    def _handle_submit(self, answer: str) -> str:
        if self.completed:
            return "You have already completed the challenge."
        if answer.strip() == self.qr_payload:
            self.completed = True
            self.completed_at = time.time()
            return "Correct! Challenge complete."
        return "That is not the right answer."


def _direction_name_between(from_cell: tuple[int, int], to_cell: tuple[int, int]) -> str:
    """Return the cardinal direction name from one cell to an adjacent cell."""
    dr = to_cell[0] - from_cell[0]
    dc = to_cell[1] - from_cell[1]
    for dir_bit, (ddr, ddc) in DIRECTION_DELTA.items():
        if (ddr, ddc) == (dr, dc):
            return NAME_FROM_DIR[dir_bit].lower()
    return ""


def _build_session(token: str, seed: int) -> Session:
    """Build a fresh Session from a seed (deterministic)."""
    rng = random.Random(seed)
    maze_seed = rng.randint(0, 1_000_000)
    gated_maze = generate_maze_with_gates(rows=49, cols=49, seed=maze_seed)

    qr_payload = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    qr = segno.make(qr_payload, version=8, error="L")
    qr_matrix = [list(row) for row in qr.matrix]
    riddles = pick_riddles(rng, count=2)
    combo_lock = pick_combo_lock(rng)

    path_to_gate0 = gated_maze.maze.shortest_path(gated_maze.maze.start, gated_maze.gates[0])
    rope_room = path_to_gate0[-2]
    gate0_direction = _direction_name_between(rope_room, gated_maze.gates[0])

    exclude = {gated_maze.maze.start, rope_room, gated_maze.gates[0]}
    region0_candidates = [c for c in gated_maze.regions[0] if c not in exclude]
    pool_room = rng.choice(region0_candidates)
    region0_candidates.remove(pool_room)
    bucket_room = rng.choice(region0_candidates)

    return Session(
        token=token,
        gated_maze=gated_maze,
        position=gated_maze.maze.start,
        riddles=riddles,
        combo_lock=combo_lock,
        gates_unlocked=[False, False, False],
        completed=False,
        started_at=time.time(),
        qr_matrix=qr_matrix,
        qr_payload=qr_payload,
        rope_room=rope_room,
        pool_room=pool_room,
        bucket_room=bucket_room,
        gate0_direction=gate0_direction,
    )


class SessionStore:
    """SQLite-backed session storage with in-memory cache."""

    def __init__(self):
        db.init()
        self._cache: dict[str, Session] = {}

    def create(self, token: str, seed: int) -> Session:
        session = _build_session(token, seed)
        db.create_session(token, seed, session.position, session.started_at)
        self._cache[token] = session
        return session

    def get(self, token: str) -> Session | None:
        if token in self._cache:
            return self._cache[token]
        # Rebuild from database
        row = db.get_session(token)
        if row is None:
            return None
        session = _build_session(token, row["seed"])
        # Restore mutable state
        session.position = (row["position_r"], row["position_c"])
        session.gates_unlocked = row["gates_unlocked"]
        session.completed = bool(row["completed"])
        session.started_at = row["started_at"]
        session.completed_at = row["completed_at"]
        session.in_lobby = bool(row["in_lobby"])
        session.has_bucket = bool(row["has_bucket"])
        session.bucket_has_water = bool(row["bucket_has_water"])
        session.rope_bucket_fills = row["rope_bucket_fills"]
        self._cache[token] = session
        return session

    def save(self, session: Session) -> None:
        db.save_session(session)
