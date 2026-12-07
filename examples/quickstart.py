"""Buy a WhatsApp number, wait for the code and close the order.

    SMSVAR_API_KEY=sandbox python3 examples/quickstart.py

With the key "sandbox" nothing is charged: the number is fictional and a code arrives after about 15 seconds.
"""
import os

from smsvar import Smsvar, SmsvarError

client = Smsvar(os.environ.get("SMSVAR_API_KEY", "sandbox"), user_agent="quickstart/1.0")

whatsapp = next(p for p in client.list_platforms() if p.name.lower() == "whatsapp")
offers = [o for o in client.list_countries(whatsapp.id) if o.stock > 0]
offer = min(offers, key=lambda o: (o.recommended or 99, o.price))
print("Buying %s for at most %.2f TRY" % (offer.country, offer.price))

try:
    order = client.buy_number(offer.service_id, max_price=offer.price)
except SmsvarError as err:
    if err.code == "price_changed":
        raise SystemExit("The price is now %.2f TRY; run again to accept it." % err.new_price)
    raise SystemExit("%s: %s" % (err.code, err.message))

print("Number: +%s (order %d)" % (order.phone_number, order.order_id))
try:
    sms = client.wait_for_sms(order.order_id, timeout=300)
    print("Code:", sms.code)
    client.finish_order(order.order_id)
except SmsvarError as err:
    if err.code == "timeout":
        client.cancel_order(order.order_id)  # allowed 2-10 minutes after purchase; the price goes back to the balance
        print("No SMS in 5 minutes, the order was cancelled.")
    else:
        print("%s: %s" % (err.code, err.message))
