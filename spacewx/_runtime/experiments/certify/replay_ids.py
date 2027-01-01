"""Public replay IDs follow the paper. T codes identify stable scoring protocols."""
from typing import NamedTuple


class Replay(NamedTuple):
    forecast: str
    protocol: str
    reference: str
    target: str


REPLAYS = {
    "R1": Replay("D7", "T1", "linear", "Kp storms"),
    "R2": Replay("D6", "T3", "trend", "F10.7 radio flux"),
    "R3": Replay("D5", "T2", "latest", "X-class flare days"),
}
BY_FORECAST = {item.forecast: key for key, item in REPLAYS.items()}
HELP = ", ".join(f"{k} = {v.forecast} {v.target} ({v.protocol})" for k, v in REPLAYS.items())
