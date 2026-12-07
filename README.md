# SMSVAR Python SDK

Official Python client for the [SMSVAR](https://smsvar.com) SMS verification API. Buy a one-time virtual number for WhatsApp, Telegram, Google and many other apps, read the SMS code and cancel or close the order from your code.

- No dependencies, Python 3.8+
- Typed results (dataclasses) and one error type with stable error codes
- Test mode: try every call for free with the key `sandbox`

## Install

```bash
pip install smsvar
```

## Quick start

```python
from smsvar import Smsvar, SmsvarError

client = Smsvar("YOUR_API_KEY")  # Profile page of the panel

# 1. Find the platform and a country
whatsapp = next(p for p in client.list_platforms() if p.name.lower() == "whatsapp")
offer = next(o for o in client.list_countries(whatsapp.id) if o.recommended == 1)

# 2. Buy the number; nothing is charged if the live price is above max_price
order = client.buy_number(offer.service_id, max_price=offer.price)
print("Number:", order.phone_number)

# 3. Wait for the code, then close the order
sms = client.wait_for_sms(order.order_id)
print("Code:", sms.code)
client.finish_order(order.order_id)
```

## Test mode

```python
client = Smsvar.sandbox()          # same as Smsvar("sandbox")
order = client.buy_number(1146)    # fictional number, no charge
sms = client.wait_for_sms(order.order_id)   # code arrives after about 15 seconds
```

Test mode uses the real catalog and the same rules and response shapes as live orders, but no account, balance or real number. `list_orders` returns sample orders; orders bought in test mode are not listed. Use `scenario` to get the other outcomes:

| `scenario` | Result |
| --- | --- |
| `no_sms` | No code arrives; the order can be cancelled 2 to 10 minutes after purchase and expires at 20 minutes. |
| `no_numbers` | `no_numbers` error |
| `no_balance` | `insufficient_balance` error |
| `price_changed` | `price_changed` error with `new_price` |

```python
client.buy_number(1146, scenario="no_sms")
```

## Methods

| Method | API endpoint | Returns |
| --- | --- | --- |
| `list_platforms()` | `getCategories` | `list[Platform]` |
| `list_countries(platform_id)` | `getServicesLive/{id}` | `list[CountryOffer]` with live price and stock |
| `get_price(service_id)` | `getServiceDetails/{id}` | `Price` |
| `get_price_options(service_id)` | `getServiceOffers/{id}` | `PriceOptions` |
| `get_balance()` | `getBalance` | `Balance` |
| `buy_number(service_id, max_price=None, tier=None)` | `getNumber/{id}` | `Order` |
| `get_sms(order_id)` | `getMessage/{id}` | `Sms` |
| `wait_for_sms(order_id, timeout=1200, interval=5)` | polls `getMessage` | `Sms` |
| `request_another_sms(order_id)` | `requestAnotherSms/{id}` | `None` |
| `finish_order(order_id)` | `finishActivation/{id}` | `None` |
| `cancel_order(order_id)` | `cancelNumber/{id}` | `None` |
| `list_orders(limit=None, offset=0)` | `getActivations` | `list[OrderInfo]` |

Catalog methods work without an API key. Prices are in Turkish lira (TRY). Phone numbers include the country code without `+`.

## Errors

Every failure raises `SmsvarError`. Branch on `code`; `message` is human-readable and follows `lang`.

```python
try:
    order = client.buy_number(1146, max_price=30)
except SmsvarError as err:
    if err.code == "price_changed":
        print("New price:", err.new_price)      # buy again with max_price=err.new_price to accept it
    elif err.code == "insufficient_balance":
        print("Price", err.price, "balance", err.balance)
    else:
        print(err.code, err.message)
```

| Code | Meaning |
| --- | --- |
| `invalid_api_key` | Wrong or reset API key |
| `account_restricted` | The account is restricted (HTTP 403); contact support |
| `service_not_found` | Unknown `service_id` |
| `no_numbers` | No numbers in stock for this offer right now |
| `price_changed` | Live price is above `max_price`; nothing was charged (`new_price`) |
| `tier_unavailable` | The price tier is no longer available |
| `insufficient_balance` | Balance is lower than the price (`price`, `balance`) |
| `order_not_found` | No such order in this account |
| `cancel_too_early` | Cancelling opens 2 minutes after purchase (`retry_after` seconds) |
| `cancel_window_closed` | 10 minutes have passed; an order without a code is refunded when it expires |
| `already_completed` | The code has arrived; the order cannot be cancelled |
| `already_cancelled` | The order is already cancelled |
| `finish_not_allowed` | Only orders with a code can be finished |
| `repeat_not_available` | Another SMS cannot be requested for this order |
| `order_expired` | The order has expired |
| `temporarily_unavailable`, `internal_error` | Try again in a few minutes |
| `timeout`, `order_cancelled` | Raised by `wait_for_sms` |
| `network_error`, `invalid_response` | The API could not be reached or did not answer with JSON |

## Order rules

- An order lasts 20 minutes. If no code arrives, it is cancelled automatically and the price is refunded to your SMSVAR balance.
- An order without a code can be cancelled from 2 to 10 minutes after purchase.
- An order that has received a code cannot be cancelled. While it is active you can request one more SMS for free.
- Refunds go to the SMSVAR balance only.
- `get_sms` asks the provider at most every 5 seconds; poll every 5 to 10 seconds.
- `buy_number`, `cancel_order`, `finish_order` and `request_another_sms` are never retried automatically. If `buy_number` times out, check `list_orders()` before buying again.

## Options

```python
Smsvar(
    "YOUR_API_KEY",
    lang="en",              # message language: tr, en, zh, pt, es
    timeout=30,             # seconds per request
    max_retries=2,          # for read-only calls on network errors, HTTP 429 and 5xx
    user_agent="my-app/1.0" # sent before smsvar-python/x.y.z
)
```

## Development

```bash
python3 -m unittest discover -s tests -v   # starts tests/mock_server.py automatically
```

## Links

- API documentation: https://smsvar.com/en/sms-verification-api
- MCP server for AI assistants: https://smsvar.com/mcp
- OpenAPI: https://smsvar.com/openapi.json
- Support: https://smsvar.com/en/contact

## Türkçe

SMSVAR SMS onay API'sinin resmi Python kütüphanesi. Kurulum `pip install smsvar`, belge: https://smsvar.com/sms-onay-api. Ücretsiz denemek için anahtar yerine `sandbox` yazın.

## License

MIT © IRODEV LTD
