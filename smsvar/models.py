from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

WAITING = "waiting"
RECEIVED = "received"
CANCELLED = "cancelled"


def to_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    if value is None or value == "":
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def to_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def to_str(value: Any) -> Optional[str]:
    if value is None or value == "":
        return None
    return str(value)


def to_status(value: Any) -> str:
    number = to_int(value, 0)
    if number == 1:
        return RECEIVED
    if number == -1:
        return CANCELLED
    return WAITING


@dataclass(frozen=True)
class Platform:
    """An app or website you can receive codes for (WhatsApp, Telegram, ...)."""
    id: int
    name: str


@dataclass(frozen=True)
class CountryOffer:
    """One country of a platform. Buy it with ``service_id``."""
    service_id: int
    country: str
    price: float
    stock: int
    recommended: Optional[int] = None
    iso2: Optional[str] = None


@dataclass(frozen=True)
class Price:
    service_id: int
    price: float
    stock: int


@dataclass(frozen=True)
class PriceTier:
    tier: float
    price: float
    stock: int


@dataclass(frozen=True)
class PriceOptions:
    auto_price: Optional[float]
    tiers: List[PriceTier] = field(default_factory=list)


@dataclass(frozen=True)
class Balance:
    balance: float
    total_spent: float


@dataclass(frozen=True)
class Order:
    """A number you bought. ``phone_number`` has the country code and no ``+``."""
    order_id: int
    phone_number: str
    price: Optional[float] = None
    expires_at: Optional[int] = None


@dataclass(frozen=True)
class SmsMessage:
    code: Optional[str]
    text: Optional[str]
    date: Optional[str]


@dataclass(frozen=True)
class Sms:
    """State of an order: ``waiting``, ``received`` (code is set) or ``cancelled``."""
    order_id: int
    status: str
    code: Optional[str] = None
    messages: List[SmsMessage] = field(default_factory=list)
    can_request_another: bool = False
    expires_at: Optional[int] = None

    @property
    def received(self) -> bool:
        return self.status == RECEIVED

    @property
    def waiting(self) -> bool:
        return self.status == WAITING

    @property
    def cancelled(self) -> bool:
        return self.status == CANCELLED


@dataclass(frozen=True)
class OrderInfo:
    order_id: int
    phone_number: str
    service_id: int
    platform: str
    country: str
    status: str
    code: Optional[str]
    price: Optional[float]
    created_at: Optional[int]
    expires_at: Optional[int]
    can_request_another: bool


def platform_from(raw: Dict[str, Any]) -> Platform:
    return Platform(id=to_int(raw.get("id"), 0), name=str(raw.get("name") or ""))


def offer_from(raw: Dict[str, Any]) -> CountryOffer:
    return CountryOffer(
        service_id=to_int(raw.get("id"), 0),
        country=str(raw.get("name") or ""),
        price=to_float(raw.get("price"), 0.0),
        stock=to_int(raw.get("stock"), 0),
        recommended=to_int(raw.get("recommended")),
        iso2=to_str(raw.get("iso2")),
    )


def sms_from(raw: Dict[str, Any], order_id: int) -> Sms:
    messages = [
        SmsMessage(code=to_str(m.get("code")), text=to_str(m.get("text")), date=to_str(m.get("date")))
        for m in (raw.get("messages") or []) if isinstance(m, dict)
    ]
    return Sms(
        order_id=to_int(raw.get("id"), order_id),
        status=to_status(raw.get("status")),
        code=to_str(raw.get("code")),
        messages=messages,
        can_request_another=to_int(raw.get("can_repeat"), 0) == 1,
        expires_at=to_int(raw.get("expires_at")),
    )


def order_info_from(raw: Dict[str, Any]) -> OrderInfo:
    return OrderInfo(
        order_id=to_int(raw.get("id"), 0),
        phone_number=str(raw.get("number") or ""),
        service_id=to_int(raw.get("service_id"), 0),
        platform=str(raw.get("category_name") or ""),
        country=str(raw.get("service_name") or ""),
        status=to_status(raw.get("status")),
        code=to_str(raw.get("message")),
        price=to_float(raw.get("buy_price")),
        created_at=to_int(raw.get("time")),
        expires_at=to_int(raw.get("expires_at")),
        can_request_another=to_int(raw.get("can_repeat"), 0) == 1,
    )
