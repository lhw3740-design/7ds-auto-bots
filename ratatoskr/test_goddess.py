import unittest
from unittest.mock import Mock, patch

import numpy as np

from ratatoskr import goddess as g


class GoddessTests(unittest.TestCase):
    def test_charge_next(self):
        self.assertEqual(g.charge_order("cpghttms", "", {"G": 4, "L": 1}), "ghpc")
        self.assertEqual(g.charge_order("cpghttms", "", {"G": 5, "L": 1}), "cpgh")
        self.assertEqual(g.charge_order("cpghttms", "L", {}), "ghpc")
        self.assertEqual(g.charge_order("cpghttms", "G", {"G": 4, "L": 1}), "cpgh")

    def test_pips(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        self.assertIsNone(g.gauge(s, "L"))
        for i in range(5):
            x = 860 + 28 * i
            s[980:1006, x : x + 26] = g.T["pip_full" if i < 3 else "pip_empty"]
        self.assertEqual(g.gauge(s, "L"), 3)

    def test_only_one_movement_ult(self):
        for moved in (True, False):
            for used, remaining in (("G", "L"), ("L", "G")):
                self.assertEqual(
                    g.plan(
                        2, 5, [-1, -1, -1], moved, "-______" + remaining, 1, 0, used
                    ),
                    -1,
                )

    def test_centre_reticle(self):
        self.assertEqual(g.attack_target([-1, 1, 94], 0), 1)
        self.assertEqual(g.attack_target([98, 1, -1], 2), 1)
        self.assertEqual(g.attack_target([-1, 94, 94], 0), 0)
        self.assertEqual(g.attack_target([98, -1, 1], 2), 2)

    def test_auto(self):
        self.assertEqual(
            [[g.native(f, p) for p in (1, 2, 3)] for f in (1, 2, 3)],
            [[True] * 3, [True, False, False], [False] * 3],
        )

    def test_weak_opener(self):
        hand = "phchtgph"
        self.assertEqual(hand[g.plan(2, 1, [97, -1, 93], False, hand, 2, 0, "")], "p")
        self.assertEqual(
            g.plan(2, 1, [97, -1, 93], False, "-phchtgh", 1, 1, "", True), 1
        )
        self.assertEqual(g.plan(2, 1, [97, -1, 53], False, "-phchtgh", 1, 1, ""), 3)

    def test_f2_final(self):
        self.assertEqual(g.floor_two_card(3, [90, 93, -1], False, 0, "amttphLg", 1), 1)
        self.assertEqual(g.floor_two_card(3, [10, 93, -1], False, 0, "amttphLg", 1), 7)
        self.assertEqual(
            g.floor_two_card(3, [-1, -1, -1], True, None, "amttphLg", 0), 6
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

    def test_final_centre_only(self):
        self.assertEqual(g.floor_two([-1, 93, -1], 2), (False, None))
        self.assertEqual(g.floor_two([-1, 93, -1], 3), (True, None))
        self.assertEqual(g.floor_two([17, 93, -1], 3), (False, 0))

    def test_endgame_ult(self):
        hand = "ftpEccLG"
        self.assertEqual(g.plan(3, 27, [-1, -1, -1], True, hand, 4, 0, ""), 7)
        self.assertEqual(g.plan(3, 27, [-1, 93, -1], True, hand, 4, 0, ""), 3)

    def test_skill_animation_is_not_last_survivor(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        s[1405:1555, 500:586] = g.T["slot"]
        for x in g.XS[4:]:
            s[1690:1820, x - 45 : x + 45] = g.T["card_G"]
        self.assertEqual(g.ready(s), 1)
        s[1690:1820, 91:181] = g.T["card_G"]
        self.assertEqual(g.ready(s), 0)

    @patch("ratatoskr.goddess.time.sleep")
    def test_refill_only_retries_confirmed_start(self, _):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        for k in ("pot", "one", "use"):
            g.region(s, k)[:] = g.T[k]
        a = np.zeros_like(s)
        for k in ("team", "start"):
            g.region(a, k)[:] = g.T[k]
        for last, expected in ((a, 3), (np.zeros_like(s), 2)):
            bot = Mock(potions=0, max_potions=1)
            bot.frame.side_effect = [s, a, last]
            g.Rat.enter(bot, 1)
            self.assertEqual(bot.potions, 1)
            self.assertEqual(
                sum(c.args[:2] == (540, 1820) for c in bot.press.call_args_list),
                expected,
            )

    @patch("ratatoskr.goddess.time.sleep")
    def test_floor_selection_retry(self, _):
        blank = np.zeros((1920, 1080, 3), dtype=np.uint8)
        listing, team, wrong = (blank.copy() for _ in range(3))
        for key in ("title", "party"):
            g.region(listing, key)[:] = g.T[key]
        for key in ("team", "start"):
            g.region(team, key)[:] = g.T[key]
        g.region(wrong, "start")[:] = g.T["start"]
        timeout = g.ScreenTimeout("no entry")
        for frames, taps, starts in [
            ([listing, listing], 2, 1),
            ([listing, team], 1, 1),
            ([listing, wrong], 1, 0),
            ([blank], 1, 0),
            ([listing] * 5, 3, 0),
        ]:
            bot = Mock()
            bot.wait_for.side_effect = [
                listing,
                timeout,
                team if starts else timeout,
                timeout,
            ]
            bot.frame.side_effect = frames + [blank] * 5
            if starts:
                g.Rat.enter(bot, 2)
            else:
                with self.assertRaises(g.ScreenTimeout):
                    g.Rat.enter(bot, 2)
            self.assertEqual(
                [c.args[1] for c in bot.press.call_args_list],
                [1045] * taps + [1820] * starts,
            )

    def test_interior_unknown(self):
        i, j = g.swap("--G-__h_", "hG")
        self.assertEqual({i, j}, {2, 6})

    def test_one_hp_stump(self):
        s = np.zeros((1920, 1080, 3), dtype=np.uint8)
        s[650:720, 220:280] = [30, 210, 240]
        self.assertEqual(g.confirm_stumps(s, [0, 0, 94]), [1, -1, 94])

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
