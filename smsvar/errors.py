from typing import Any, Dict, Optional


class SmsvarError(Exception):
    """Raised for every failed request.

    ``code`` is a stable, machine-readable value such as ``"price_changed"``,
    ``"no_numbers"`` or ``"insufficient_balance"``. Branch on it, not on the message,
    which is translated. Errors raised by the SDK itself use ``timeout``,
    ``order_cancelled``, ``network_error`` and ``invalid_response``.
    """

    def __init__(self, code: str, message: str, http_status: Optional[int] = None,
                 response: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.response = response or {}

    def _number(self, *keys: str) -> Optional[float]:
        for key in keys:
            value = self.response.get(key)
            if value is not None:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    pass
        return None

    @property
    def new_price(self) -> Optional[float]:
        """Current price for ``price_changed``; buy again with this as ``max_price`` to accept it."""
        return self._number("new_price", "yeni_fiyat")

    @property
    def retry_after(self) -> Optional[int]:
        """Seconds until the order can be cancelled, for ``cancel_too_early``."""
        value = self._number("retry_after")
        return int(value) if value is not None else None

    @property
    def price(self) -> Optional[float]:
        """Price of the number, for ``insufficient_balance``."""
        return self._number("price")

    @property
    def balance(self) -> Optional[float]:
        """Account balance at the time of the request, for ``insufficient_balance``."""
        return self._number("balance")

    def __repr__(self) -> str:
        return "SmsvarError(code=%r, message=%r, http_status=%r)" % (self.code, self.message, self.http_status)
