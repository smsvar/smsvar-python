import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from . import models
from .errors import SmsvarError
from .models import (Balance, CountryOffer, Order, OrderInfo, Platform, Price, PriceOptions,
                     PriceTier, Sms)

__version__ = "1.0.1"

DEFAULT_BASE_URL = "https://smsvar.com/api/"
SANDBOX_KEY = "sandbox"
LANGUAGES = ("tr", "en", "zh", "pt", "es")


class Smsvar:
    """Client for the SMSVAR SMS verification API.

    >>> client = Smsvar("YOUR_API_KEY")
    >>> order = client.buy_number(service_id=1146, max_price=40)
    >>> sms = client.wait_for_sms(order.order_id)
    >>> print(sms.code)

    Use ``Smsvar.sandbox()`` to try every method for free: numbers are fictional,
    a code arrives after about 15 seconds and nothing is charged.
    """

    def __init__(self, api_key: Optional[str] = None, *, base_url: str = DEFAULT_BASE_URL, lang: str = "en",
                 timeout: float = 30.0, user_agent: Optional[str] = None, max_retries: int = 2) -> None:
        if lang not in LANGUAGES:
            raise ValueError("lang must be one of: " + ", ".join(LANGUAGES))
        self.api_key = api_key
        self.base_url = base_url if base_url.endswith("/") else base_url + "/"
        self.lang = lang
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        sdk = "smsvar-py/" + __version__
        agent = (user_agent.strip() + " " + sdk) if user_agent else sdk
        # Some firewalls reject a User-Agent that contains "python", so keep that word out.
        self.user_agent = re.sub("python", "py", agent, flags=re.IGNORECASE)

    @classmethod
    def sandbox(cls, **options: Any) -> "Smsvar":
        """A client in test mode (API key ``sandbox``)."""
        return cls(SANDBOX_KEY, **options)

    # ------------------------------------------------------------------ catalog (no key needed)

    def list_platforms(self) -> List[Platform]:
        """Platforms on sale, most used first. ``id`` is the ``platform_id`` of the other calls."""
        return [models.platform_from(r) for r in self._list(self._get("getCategories"))]

    def list_countries(self, platform_id: int) -> List[CountryOffer]:
        """Countries of a platform with live price and stock. Recommended countries have ``recommended`` set (1 is best)."""
        return [models.offer_from(r) for r in self._list(self._get("getServicesLive/%d" % int(platform_id)))]

    def get_price(self, service_id: int) -> Price:
        """Live price and stock of one country offer."""
        r = self._get("getServiceDetails/%d" % int(service_id))
        return Price(service_id=models.to_int(r.get("id"), int(service_id)), price=models.to_float(r.get("price"), 0.0),
                     stock=models.to_int(r.get("stock"), 0))

    # ------------------------------------------------------------------ account

    def get_balance(self) -> Balance:
        r = self._get(self._key_path("getBalance"))
        return Balance(balance=models.to_float(r.get("balance"), 0.0), total_spent=models.to_float(r.get("total_spent"), 0.0))

    def get_price_options(self, service_id: int) -> PriceOptions:
        """Optional price tiers. Pass a tier's ``tier`` to ``buy_number`` to pay that price."""
        r = self._get(self._key_path("getServiceOffers/%d" % int(service_id)))
        tiers = [PriceTier(tier=models.to_float(t.get("tier_key"), 0.0), price=models.to_float(t.get("price"), 0.0),
                           stock=models.to_int(t.get("stock"), 0)) for t in (r.get("tiers") or []) if isinstance(t, dict)]
        return PriceOptions(auto_price=models.to_float(r.get("auto_price")), tiers=tiers)

    # ------------------------------------------------------------------ orders

    def buy_number(self, service_id: int, max_price: Optional[float] = None, tier: Optional[float] = None, *,
                   scenario: Optional[str] = None) -> Order:
        """Buy a number; the price is taken from your balance.

        ``max_price`` is the highest price you accept. If the live price is higher, nothing is
        charged and ``SmsvarError`` is raised with ``code == "price_changed"`` and ``new_price``.
        ``scenario`` only works in test mode (``no_sms``, ``no_numbers``, ``no_balance``, ``price_changed``).
        This call is never retried automatically.
        """
        params: Dict[str, Any] = {}
        if max_price is not None:
            if float(max_price) <= 0:
                raise ValueError("max_price must be greater than 0")
            params["max_price"] = _decimal(max_price)
        if tier is not None:
            params["tier"] = repr(float(tier))
        if scenario is not None:
            params["scenario"] = scenario
        r = self._get(self._key_path("getNumber/%d" % int(service_id)), params, retry=False)
        return Order(order_id=models.to_int(r.get("number_id"), 0), phone_number=str(r.get("number") or ""),
                     price=models.to_float(r.get("price")), expires_at=models.to_int(r.get("expires_at")))

    def get_sms(self, order_id: int) -> Sms:
        """Current state of an order and the code if it arrived. Poll every 5-10 seconds."""
        r = self._get(self._key_path("getMessage/%d" % int(order_id)))
        return models.sms_from(r, int(order_id))

    def wait_for_sms(self, order_id: int, timeout: float = 1200.0, interval: float = 5.0) -> Sms:
        """Poll ``get_sms`` until the code arrives.

        Raises ``SmsvarError`` with ``code == "order_cancelled"`` if the order is cancelled or expires
        (its price is refunded to the balance) and ``code == "timeout"`` after ``timeout`` seconds.
        """
        deadline = time.monotonic() + float(timeout)
        while True:
            sms = self.get_sms(order_id)
            if sms.received:
                return sms
            if sms.cancelled:
                raise SmsvarError("order_cancelled", "The order was cancelled or expired; its price was refunded to the balance.")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SmsvarError("timeout", "No SMS arrived within %s seconds." % _decimal(timeout))
            time.sleep(min(float(interval), remaining))

    def request_another_sms(self, order_id: int) -> None:
        """Ask for one more SMS to the same number at no extra cost (when ``can_request_another`` is true)."""
        self._get(self._key_path("requestAnotherSms/%d" % int(order_id)), retry=False)

    def finish_order(self, order_id: int) -> None:
        """Close an order after using its code."""
        self._get(self._key_path("finishActivation/%d" % int(order_id)), retry=False)

    def cancel_order(self, order_id: int) -> None:
        """Cancel an order that has no code and refund its price to the balance.

        Allowed from 2 to 10 minutes after purchase. Before that ``code == "cancel_too_early"``
        with ``retry_after``; an order without a code is cancelled automatically when it expires.
        """
        self._get(self._key_path("cancelNumber/%d" % int(order_id)), retry=False)

    def list_orders(self, limit: Optional[int] = None, offset: int = 0) -> List[OrderInfo]:
        """Your orders, newest first. ``limit`` is at most 500."""
        params: Dict[str, Any] = {}
        if limit is not None:
            params["limit"] = max(1, min(500, int(limit)))
            params["offset"] = max(0, int(offset))
        r = self._get(self._key_path("getActivations"), params)
        return [models.order_info_from(row) for row in (r.get("data") or []) if isinstance(row, dict)]

    # ------------------------------------------------------------------ HTTP

    def _key_path(self, path: str) -> str:
        if not self.api_key:
            raise SmsvarError("invalid_api_key", "This method needs an API key. Get it on the Profile page of the panel.")
        return urllib.parse.quote(self.api_key, safe="") + "/" + path

    @staticmethod
    def _list(value: Any) -> List[Dict[str, Any]]:
        return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None, retry: bool = True) -> Any:
        query = dict(params or {})
        query["lang"] = self.lang
        url = self.base_url + path + "?" + urllib.parse.urlencode(query)
        attempts = 1 + (self.max_retries if retry else 0)
        for attempt in range(attempts):
            try:
                return self._send(url)
            except SmsvarError as err:
                temporary = err.code == "network_error" or err.http_status == 429 or (err.http_status or 0) >= 500
                if not temporary or attempt == attempts - 1:
                    raise
                time.sleep(0.5 * (2 ** attempt))
        raise SmsvarError("network_error", "Request failed.")

    def _send(self, url: str) -> Any:
        request = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status, body = response.status, response.read()
        except urllib.error.HTTPError as err:
            status, body = err.code, err.read()
            err.close()
        except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as err:
            reason = getattr(err, "reason", err)
            raise SmsvarError("network_error", "Could not reach the SMSVAR API: %s" % reason) from None
        return _decode(status, body)


def _decimal(value: float) -> str:
    return format(float(value), ".4f").rstrip("0").rstrip(".")


def _decode(status: int, body: bytes) -> Any:
    text = body.decode("utf-8", "replace").strip()
    try:
        data = json.loads(text) if text else None
    except ValueError:
        data = None
    if data is None:
        snippet = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()[:160]
        hint = " The request may have been blocked by a firewall; send a descriptive User-Agent." if "One moment" in text else ""
        raise SmsvarError("invalid_response", "Unexpected response (HTTP %d): %s%s" % (status, snippet or "empty body", hint), status)
    if isinstance(data, dict):
        code = data.get("error_code")
        failed = data.get("success") is False or bool(data.get("error"))
        if code or failed or status >= 400:
            message = next((str(data[k]) for k in ("message", "error", "title") if isinstance(data.get(k), str) and data[k].strip()),
                           "Request failed (HTTP %d)." % status)
            raise SmsvarError(str(code or ("http_error" if status >= 400 else "request_failed")), message, status, data)
    elif status >= 400:
        raise SmsvarError("http_error", "Request failed (HTTP %d)." % status, status)
    return data
