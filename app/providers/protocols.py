"""Provider protocols for future data adapters (manual, HTTP, local SDK, MCP).

Adapters should be thin, read-only by default, and must never log credentials.
A provider implementation can be registered in providers.registry when the
corresponding terminal / account / API is available.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, Sequence


@dataclass(frozen=True)
class BondInfo:
    code: str
    name: str = ""
    kind: str = ""            # 国债 / 地方债 / 政金债 / 信用债 ...
    issuer: str = ""
    issue_date: str = ""      # YYYY-MM-DD
    maturity_date: str = ""
    coupon: float | None = None
    coupon_freq: int | None = None
    rating: str = ""
    source: str = ""


@dataclass(frozen=True)
class CurvePoint:
    tenor: str
    yield_pct: float


@dataclass(frozen=True)
class Valuation:
    code: str
    date: str                 # YYYY-MM-DD
    net_price: float | None = None
    full_price: float | None = None
    yield_pct: float | None = None
    modified_duration: float | None = None
    convexity: float | None = None
    source: str = ""


@dataclass(frozen=True)
class IssuanceEvent:
    code: str = ""
    name: str = ""
    kind: str = ""
    issue_date: str = ""
    amount: float | None = None
    bid_range: tuple[float, float] | None = None
    source: str = ""


@dataclass(frozen=True)
class Position:
    code: str
    name: str = ""
    face_value: float = 0.0
    market_value: float = 0.0
    modified_duration: float | None = None
    rating: str = ""
    industry: str = ""
    source: str = ""


@dataclass
class ProviderResult:
    ok: bool
    data: object = None
    error: str = ""
    meta: dict = field(default_factory=dict)


class BondInfoProvider(Protocol):
    def get_bond(self, code: str) -> BondInfo | None: ...


class MarketDataProvider(Protocol):
    def history(self, code: str, start: str, end: str, fields: Sequence[str] = ("close",)) -> list[dict]: ...
    def snapshot(self, codes: Sequence[str], fields: Sequence[str] = ("price",)) -> list[dict]: ...
    def yield_curve(self, date: str, tenors: Sequence[str] | None = None) -> list[CurvePoint]: ...


class IssuanceProvider(Protocol):
    def upcoming(self, start: str, end: str) -> list[IssuanceEvent]: ...


class PositionProvider(Protocol):
    def positions(self) -> list[Position]: ...


class NewsProvider(Protocol):
    def announcements(self, code: str, start: str, end: str) -> list[dict]: ...
