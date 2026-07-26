"""
Fixed vocabulary of PD arrays / structural concepts the system recognizes.
Nothing is ever added to this list at runtime — if price reacts somewhere
with no PD array present here, it is simply ignored (per spec v2, section 9).
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import hashlib


class PDArrayType(str, Enum):
    # Liquidity / structure
    STH = "STH"          # short term high (swing high)
    STL = "STL"          # short term low (swing low)
    ITH = "ITH"          # intermediate term high
    ITL = "ITL"          # intermediate term low
    LTH = "LTH"          # long term high
    LTL = "LTL"          # long term low
    EQH = "EQH"          # equal highs
    EQL = "EQL"          # equal lows
    BSL = "BSL"          # buyside liquidity
    SSL = "SSL"          # sellside liquidity
    PDH = "PDH"          # previous day high
    PDL = "PDL"          # previous day low
    PWH = "PWH"          # previous week high
    PWL = "PWL"          # previous week low
    MSS = "MSS"          # market structure shift
    BOS = "BOS"          # break of structure

    # Imbalance / inefficiency
    FVG = "FVG"          # fair value gap (generic)
    BISI = "BISI"        # buyside imbalance sellside inefficiency (bullish FVG)
    SIBI = "SIBI"        # sellside imbalance buyside inefficiency (bearish FVG)
    VI = "VI"            # volume imbalance

    # Blocks
    OB = "OB"            # order block
    BB = "BB"            # breaker block
    MB = "MB"            # mitigation block
    DISPLACEMENT = "DISPLACEMENT"

    # Zones
    PREMIUM = "PREMIUM"
    DISCOUNT = "DISCOUNT"

    # Sessions / killzones (context tags, not tradeable targets)
    SESSION_ASIAN = "SESSION_ASIAN"
    SESSION_LONDON_OPEN = "SESSION_LONDON_OPEN"
    SESSION_LONDON_CLOSE = "SESSION_LONDON_CLOSE"
    SESSION_NY_KZ = "SESSION_NY_KZ"
    SESSION_NY_LUNCH = "SESSION_NY_LUNCH"


# Types planned for phase 2 (documented, not yet detected):
# Liquidity Void, Price Rebalance, Propulsion Block, Suspension Block,
# Inducement (IDM), Change of Character, Turtle Soup, CRT, AMD, PO3,
# MMBM/MMSM, OTE, CE, DOL, POI, IOF, SMT, STDV, MOP, MTH.
PHASE_2_PLANNED = [
    "LIQUIDITY_VOID", "PRICE_REBALANCE", "PROPULSION_BLOCK", "SUSPENSION_BLOCK",
    "IDM", "CHANGE_OF_CHARACTER", "TURTLE_SOUP", "CRT", "AMD", "PO3",
    "MMBM", "MMSM", "OTE", "CE", "DOL", "POI", "IOF", "SMT", "STDV", "MOP", "MTH",
]


@dataclass
class PDArray:
    type: PDArrayType
    timeframe: str
    symbol: str
    high: float
    low: float
    formed_index: int
    formed_time: datetime
    direction: str  # "bullish" | "bearish" | "neutral"
    id: str = ""  # auto-filled in __post_init__ if left blank
    mitigated: bool = False
    mitigated_time: Optional[datetime] = None
    value: float = 0.01  # universal base value, see value_ledger.py for updates
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.id:
            self.id = self._compute_stable_id()

    def _compute_stable_id(self):
        """Content-based id: same real-world zone gets the same id no
        matter how many times / from what window it's re-detected. Uses
        formed_time (absolute) rather than formed_index (positional,
        shifts depending on the slice a detector was run over)."""
        key = f"{self.type.value}|{self.timeframe}|{self.symbol}|" \
              f"{self.formed_time.isoformat()}|{self.direction}|" \
              f"{round(self.high, 6)}|{round(self.low, 6)}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def as_dict(self):
        d = self.__dict__.copy()
        d["type"] = self.type.value
        return d

    def __repr__(self):
        return (f"<{self.type.value} {self.direction} {self.timeframe} "
                f"[{self.low:.5f}-{self.high:.5f}] @{self.formed_time} "
                f"val={self.value:.2f}{' MIT' if self.mitigated else ''}>")
