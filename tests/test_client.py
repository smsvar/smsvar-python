"""Tests against the mock API (tests/mock_server.py), started automatically.

Set SMSVAR_MOCK_URL (for example http://127.0.0.1:8787/api/) to use a running mock instead.
"""
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from smsvar import Smsvar, SmsvarError, __version__  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = None
BASE = os.environ.get("SMSVAR_MOCK_URL", "")


def setUpModule():
    global SERVER, BASE
    if BASE:
        return
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    SERVER = subprocess.Popen([sys.executable, os.path.join(HERE, "mock_server.py"), str(port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    BASE = "http://127.0.0.1:%d/api/" % port
    for _ in range(100):
        try:
            urllib.request.urlopen(BASE + "getCategories", timeout=1).read()
            return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("mock server did not start")


def tearDownModule():
    if SERVER:
        SERVER.terminate()
        SERVER.wait()


def root():
    return BASE[: BASE.rstrip("/").rfind("/")]


def last_request():
    return json.loads(urllib.request.urlopen(root() + "/__last").read())


class ClientTest(unittest.TestCase):
    def client(self, key="TESTKEY", **kw):
        return Smsvar(key, base_url=BASE, **kw)

    def assertCode(self, code, fn):
        with self.assertRaises(SmsvarError) as ctx:
            fn()
        self.assertEqual(ctx.exception.code, code, ctx.exception.message)
        return ctx.exception

    def test_platforms(self):
        platforms = self.client(None).list_platforms()
        self.assertEqual(platforms[0].id, 3)
        self.assertEqual(platforms[0].name, "Whatsapp")

    def test_countries(self):
        offers = self.client(None).list_countries(3)
        self.assertEqual(len(offers), 4)
        best = [o for o in offers if o.recommended == 1][0]
        self.assertEqual((best.service_id, best.iso2, best.stock), (1146, "ID", 1520))
        kenya = [o for o in offers if o.country == "Kenya"][0]
        self.assertEqual((kenya.price, kenya.stock), (20.1, 40))
        self.assertEqual(self.client(None).list_countries(99), [])

    def test_price_and_options(self):
        self.assertEqual(self.client(None).get_price(1146).price, 27.26)
        self.assertCode("service_not_found", lambda: self.client(None).get_price(424242))
        options = self.client().get_price_options(1146)
        self.assertEqual(options.auto_price, 27.26)
        self.assertEqual([t.tier for t in options.tiers], [0.1, 0.25])

    def test_balance(self):
        balance = self.client().get_balance()
        self.assertEqual((balance.balance, balance.total_spent), (250.0, 1240.5))

    def test_invalid_key(self):
        self.assertCode("invalid_api_key", lambda: self.client("WRONG").get_balance())
        self.assertCode("invalid_api_key", lambda: self.client("WRONG").list_orders())
        self.assertCode("invalid_api_key", lambda: self.client(None).get_balance())

    def test_restricted(self):
        err = self.assertCode("account_restricted", lambda: self.client("RESTRICTED").get_balance())
        self.assertEqual(err.http_status, 403)

    def test_html_response(self):
        err = self.assertCode("invalid_response", lambda: self.client("HTMLKEY", max_retries=0).get_balance())
        self.assertEqual(err.http_status, 503)
        self.assertIn("firewall", err.message)

    def test_busy_answer(self):
        before = last_request()["count"]
        err = self.assertCode("temporarily_unavailable", lambda: self.client("BUSYKEY", max_retries=1).get_balance())
        self.assertEqual(err.http_status, 503)
        self.assertEqual(last_request()["count"] - before, 2)
        self.assertCode("temporarily_unavailable", lambda: self.client("BUSYKEY", max_retries=2).buy_number(1146))
        self.assertEqual(last_request()["count"] - before, 3)

    def test_price_changed(self):
        err = self.assertCode("price_changed", lambda: self.client().buy_number(1146, max_price=10))
        self.assertEqual(err.new_price, 27.26)

    def test_buy_errors(self):
        self.assertCode("no_numbers", lambda: self.client().buy_number(7001))
        err = self.assertCode("insufficient_balance", lambda: self.client().buy_number(9000))
        self.assertEqual((err.price, err.balance), (300.0, 250.0))
        self.assertCode("tier_unavailable", lambda: self.client().buy_number(1146, tier=0.3))
        with self.assertRaises(ValueError):
            self.client().buy_number(1146, max_price=0)

    def test_buy_and_wait(self):
        client = self.client()
        order = client.buy_number(1146, max_price=40)
        self.assertGreater(order.order_id, 0)
        self.assertEqual((order.phone_number, order.price, order.expires_at), ("6281234567890", 27.26, 1796413472))
        self.assertEqual(last_request()["query"]["max_price"], "40")
        sms = client.wait_for_sms(order.order_id, timeout=10, interval=0.05)
        self.assertTrue(sms.received)
        self.assertEqual((sms.code, len(sms.messages), sms.can_request_another), ("482913", 1, True))
        client.finish_order(order.order_id)

    def test_tier_buy(self):
        order = self.client().buy_number(1146, tier=0.25)
        self.assertEqual(order.price, 43.62)
        self.assertEqual(last_request()["query"]["tier"], "0.25")

    def test_cancel(self):
        err = self.assertCode("cancel_too_early", lambda: self.client().cancel_order(601))
        self.assertEqual(err.retry_after, 42)
        self.assertCode("already_completed", lambda: self.client().cancel_order(603))
        self.assertIsNone(self.client().cancel_order(602))

    def test_cancelled_and_timeout(self):
        self.assertTrue(self.client().get_sms(777).cancelled)
        self.assertCode("order_cancelled", lambda: self.client().wait_for_sms(777, interval=0.05))
        self.assertCode("timeout", lambda: self.client().wait_for_sms(888, timeout=0.3, interval=0.05))
        self.assertCode("order_not_found", lambda: self.client().get_sms(404))

    def test_minimal_sms(self):
        sms = self.client().get_sms(555)
        self.assertEqual((sms.status, sms.code, sms.messages, sms.can_request_another, sms.expires_at), ("received", "1234", [], False, None))

    def test_finish_and_repeat(self):
        self.assertCode("finish_not_allowed", lambda: self.client().finish_order(605))
        self.assertCode("repeat_not_available", lambda: self.client().request_another_sms(606))
        self.assertIsNone(self.client().request_another_sms(607))

    def test_orders(self):
        orders = self.client().list_orders(limit=2)
        self.assertEqual(len(orders), 2)
        self.assertEqual((orders[1].order_id, orders[1].status, orders[1].code, orders[1].price), (123457, "received", "482913", 27.26))
        self.assertEqual((orders[0].status, orders[0].code), ("waiting", None))
        self.assertEqual(last_request()["query"], {"limit": "2", "offset": "0", "lang": "en"})
        rows = self.client().list_orders()
        self.assertEqual((rows[2].status, rows[2].price, rows[2].expires_at), ("cancelled", None, None))

    def test_user_agent_and_lang(self):
        self.client(user_agent="my-app/2.0", lang="tr").get_balance()
        req = last_request()
        self.assertEqual(req["user_agent"], "my-app/2.0 smsvar-py/" + __version__)
        self.assertEqual(req["query"]["lang"], "tr")
        self.client(user_agent="My-Python-Bot/1.0").get_balance()
        self.assertEqual(last_request()["user_agent"], "My-py-Bot/1.0 smsvar-py/" + __version__)
        with self.assertRaises(ValueError):
            Smsvar("x", lang="de")

    def test_network_error(self):
        self.assertCode("network_error", lambda: Smsvar("TESTKEY", base_url="http://127.0.0.1:9/api/", max_retries=0, timeout=2).get_balance())


if __name__ == "__main__":
    unittest.main()
