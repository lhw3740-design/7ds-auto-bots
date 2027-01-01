import unittest
from unittest.mock import Mock, patch

import numpy as np

from ratatoskr import goddess as g


class GoddessTests(unittest.TestCase):
    def test_auto(self):
        self.assertEqual(
            [[g.native(f, p) for p in (1, 2, 3)] for f in (1, 2, 3)],
            [[True] * 3, [True, False, True], [False] * 3],
        )

    def test_avoid_elizabeth_before_move(self):
        # Replays from the 4 double pillar losses.
        for hand in ("hggtMhtt", "bptbtchg", "tbGhphgh", "chpMhtph"):
            i = g.plan(2, 2, [98, -1, 20], False, hand, 1, 0, "")
            self.assertIn(hand[i], g.SINGLES)
        self.assertEqual(g.plan(2, 2, [97, -1, 20], False, "ttbbMEaf", 1, 0, ""), -1)

    def test_move_first(self):
        self.assertEqual(g.plan(2, 4, [97, -1, -1], False, "GmaLghtp", 4, 0, ""), 3)
        self.assertEqual(g.plan(2, 4, [97, -1, -1], False, "-maGmhtp", 1, 0, "L"), -1)
        self.assertEqual(g.plan(2, 4, [-1, 93, -1], True, "GmaLghtM", 4, 0, ""), 7)

    def test_damage_cap(self):
        self.assertEqual(g.plan(3, 1, [97, -1, 94], False, "-----mmh", 3, 0, ""), 6)
        self.assertEqual(g.plan(3, 2, [32, -1, 94], False, "-----mmh", 2, 0, ""), -1)
        self.assertEqual(g.plan(3, 2, [32, -1, 94], False, "-----mmh", 1, 1, ""), -1)

    def test_no_empty_swipe(self):
        self.assertIsNone(g.swap("----_p_-", "ph"))
        self.assertEqual(g.swap("----_pht", "ph"), (5, 6))

    def test_floor_two_protect_centre(self):
        self.assertEqual(g.floor_two([97, -1, 93]), (True, 2))
        self.assertEqual(g.floor_two([97, 33, -1]), (False, 0))
        self.assertEqual(g.floor_two([-1, 0, -1]), (False, None))
        self.assertEqual(g.floor_two([97, 93, 0]), (False, 2))

    def test_ult_after_centre_falls(self):
        self.assertEqual(g.plan(3, 5, [-1, -1, -1], True, "-_____G_", 2, 0, ""), 6)
        self.assertEqual(g.plan(3, 5, [-1, 93, -1], True, "-_____G_", 2, 0, ""), -1)

    def test_auto_rim(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        for key, expected in [("on", True), ("off", False)]:
            g.region(s, "on")[:] = g.T[key]
            self.assertEqual(g.auto(s), expected)

    def test_ability_can_win(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        s[1270:1340, 510:570, 0] = 255
        bot = Mock()
        bot.frame.return_value = np.zeros_like(s)
        self.assertTrue(g.Rat.turn(bot, s, 3, 5, 4, True, 3))
        bot.press.assert_called_once_with(540, 1305, 4.6)
        bot.target.assert_not_called()

    @patch("ratatoskr.goddess.time.sleep")
    def test_dark_hand(self, _):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        g.region(s, "off")[:] = g.T["off"]
        g.region(s, "p1")[:] = g.T["p3"]
        s[1405:1555, 700:786] = g.T["slot"]
        bot = Mock()
        bot.frame.return_value = s
        self.assertFalse(g.Rat.confirm_locked(bot, 4, 1, 3))
        for x in g.XS[3:]:
            s[1690:1820, x - 45 : x + 45] = g.T["card_G"] // 4
        self.assertTrue(g.Rat.confirm_locked(bot, 4, 1, 3))
        s[1690:1820, g.XS[6] - 45 : g.XS[6] + 45] = g.T["card_G"]
        self.assertFalse(g.Rat.confirm_locked(bot, 4, 1, 3))

    def test_separated_cards(self):
        self.assertEqual(g.swap("c__p_b__", "cp"), (0, 3))
        self.assertIsNone(g.swap("c_-p----", "cp"))

    def test_partial_turn_not_two_heroes(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        for x in g.SLOTS[4][1:]:
            s[1405:1555, x : x + 86] = g.T["slot"]
        self.assertEqual(g.ready(s), 0)
        self.assertEqual(g.slots(s, 4), ".eee")

    def test_obscured_slots(self):
        for n in (4, 3, 2, 1):
            s = np.zeros((1920, 1080, 3), dtype=np.uint8)
            for x in g.SLOTS[n]:
                s[1405:1555, x : x + 86] = g.T["slot"]
            g.region(s, "hidden")[:] = g.T["hidden"]
            self.assertEqual(g.prompt_slots(s), n)

    def test_templates(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        self.assertEqual(g.phase(s), 0)
        self.assertFalse(g.entry(s))
        for p in (1, 2, 3):
            g.region(s, "p1")[:] = g.T[f"p{p}"]
            self.assertEqual(g.phase(s), p)
        for k in ("pot", "one", "use"):
            self.assertFalse(g.potion(s))
            g.region(s, k)[:] = g.T[k]
        self.assertTrue(g.potion(s))
        for k in ("team", "start"):
            self.assertFalse(g.entry(s))
            g.region(s, k)[:] = g.T[k]
        self.assertTrue(g.entry(s))


if __name__ == "__main__":
    unittest.main()
