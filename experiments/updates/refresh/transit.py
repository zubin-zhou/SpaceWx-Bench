"""Calendars and schemas shared by the transfer scorer and replay."""

from windows import hour

DESIGN = "f665a4579bae5e85ac38e8f9bfe2686c376ab6e6de86608d17b988517ebfee33"
INPUTS = "71d3a4a03ded8d21ffa601211ad9b01355a68c35c126a1d44f019d6748cd8e59"
BURSTS = {
    "test_a": (hour(2001, 6), hour(2004, 5), 2001, 2004),
    "test_b": (hour(2011), hour(2013, 6), 2011, 2013),
    "test_c": (hour(2019, 6), hour(2020, 11), 2019, 2020),
}
LAGS = (0, 3)
GATES = (45, 1, 60)
PATHS = ("O", "OI", "MI", "M")
ROUTES = (
    "W",
    "flags",
    "intact11",
    "intact37",
    "intact71",
    "dispersed11",
    "dispersed37",
    "dispersed71",
)
OPTIONS = (*ROUTES, "intact", "dispersed", "old", "D", "on_gap", "on_empty")
CONTROL = ("old", "D")
CONTRASTS = (
    [("intact", k) for k in ("W", "dispersed", "on_gap", "on_empty", "old", "D")]
    + [
        (k, "W")
        for k in (
            "flags",
            "dispersed",
            "intact11",
            "intact37",
            "intact71",
            "dispersed11",
            "dispersed37",
            "dispersed71",
        )
    ]
    + [("W", k) for k in ("old", "D", "on_gap", "on_empty")]
    + [("intact" + str(j), "dispersed" + str(j)) for j in (11, 37, 71)]
)
CHANGES = (("OI", "O"), ("MI", "OI"), ("M", "MI"), ("M", "O"))
