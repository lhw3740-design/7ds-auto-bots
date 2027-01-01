import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from village_shop import Route, TOWNS, prices, valid_order, ShopError
from daily_bot import Bot


def screen(name, x, y):
    s = np.zeros((1920, 1080, 3), np.float32)
    with Image.open(Path(__file__).parent / "testdata" / (name + ".png")) as im:
        s[y:y+im.height, x:x+im.width] = np.asarray(im.convert("RGB"))
    return s


class VillageTest(unittest.TestCase):
    def setUp(self):
        b = self.bot = Mock(dry=False, inv_full=False)
        b.state_path = str(datetime.date.today()) + ".json"
        b.state = {"bosses": {"붉은마신": "win"}}
        b.done.side_effect = lambda key, value: b.state.update({key: value})
        self.route = Route(b, Mock())

    def test_price_and_stock(self):
        self.assertTrue(prices(screen("shop_sale", 260, 1390), False))
        self.assertFalse(prices(screen("shop_regular", 260, 1390), False))
        self.assertTrue(prices(screen("shop_lower", 260, 1390), True))
        s = screen("shop_lower", 260, 1390)
        s[1720:1800, 280:450] = 0
        self.assertFalse(prices(s, True))

    def test_exact_seven_and_currency(self):
        s = screen("shop_order", 100, 400)
        self.assertTrue(valid_order(s))
        for x, y in [(393,1301), (673,1301), (820,950), (425,1110), (520,1420)] + [
                (285+i%4*204, 770+i//4*204) for i in range(7)]:
            damaged = s.copy()
            damaged[y-12:y+12, x-12:x+12] = 255
            self.assertFalse(valid_order(damaged), (x, y))

    def test_no_win_or_duplicate(self):
        self.bot.state["bosses"] = {"인듀라":"lose"}
        self.assertFalse(self.route.run())
        self.bot.state["bosses"]["붉은마신"] = "win"
        self.bot.state["ingredient_towns"] = {t:"bought" for t in TOWNS}
        self.assertTrue(self.route.run())
        self.bot.state["ingredient_towns"][TOWNS[1]] = "pending"
        self.assertFalse(self.route.run())
        self.bot.tap.assert_not_called()

    @patch("village_shop.time.sleep")
    def test_dry_and_changed_confirmation(self, _):
        self.route.select = Mock(return_value="ready")
        self.bot.dry = True
        self.route.purchase(TOWNS[0])
        self.bot.tap.assert_called_once_with(905,466)
        self.bot.done.assert_not_called()
        self.bot.tap.reset_mock()
        self.bot.dry = False
        self.bot.grab.return_value = np.zeros((1920,1080,3), np.float32)
        with self.assertRaises(ShopError):
            self.route.purchase(TOWNS[0])
        self.bot.tap.assert_not_called()

    @patch("village_shop.time.sleep")
    def test_uncertain_payment_is_not_repeated(self, _):
        self.route.select = Mock(return_value="ready")
        self.bot.grab.return_value = screen("shop_order", 100, 400)
        self.route.see = Mock(side_effect=ShopError("lost"))
        with self.assertRaises(ShopError):
            self.route.purchase(TOWNS[0])
        self.assertEqual(self.bot.state["ingredient_towns"][TOWNS[0]], "pending")
        self.assertFalse(self.route.run())
        self.bot.tap.assert_called_once_with(540,1427)

    @patch("daily_bot.time.sleep")
    def test_ai_retry_only_in_event_menu(self, _):
        b = Bot.__new__(Bot)
        b.wait = Mock(side_effect=["ai_event_menu", None, "search"])
        b.has = lambda key: key == "ai_event_menu"
        b.grab = Mock()
        b.tap = Mock()
        self.assertTrue(b.wait_ai_search())
        self.assertEqual(b.tap.call_count, 2)
