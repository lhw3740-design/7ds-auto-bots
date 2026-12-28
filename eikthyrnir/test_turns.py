"""실기/ADB 없이 턴 중복 및 신호등 사이클 계수를 검증한다."""
import unittest
from unittest.mock import Mock
from bot import Eik


class TurnTests(unittest.TestCase):
    def test_signal_with_intervening_buffs(self):
        from pathlib import Path
        from PIL import Image
        import numpy as np
        bot = self.bot()
        for name, expected in (("str_buff", "str"), ("hp_buff", "hp"),
                               ("spd_stance", "spd"), ("str_skull", "str"),
                               ("no_signal", None)):
            with self.subTest(name=name):
                # 실전 HUD의 아이콘 줄만 보존. 칼 위치가 밀려도 버프 색을 읽지 않는다.
                a = np.zeros((960, 540, 3), dtype=np.uint8)
                a[12:44, 90:360] = np.asarray(Image.open(Path(__file__).parent / "testdata" / (name + ".png")))
                bot.scr = a.repeat(2, 0).repeat(2, 1)
                self.assertEqual(bot.need_attr(), expected)
                if name == "str_buff":
                    # 실제 칼 아이콘만 지워도 청록 버프/파란 공격 버프를
                    # 다음 속성으로 오인하지 않아야 한다.
                    a[:, 192:212] = 0
                    bot.scr = a.repeat(2, 0).repeat(2, 1)
                    self.assertIsNone(bot.need_attr())

    def test_loss_hud_immunity_and_scaled_signal(self):
        from pathlib import Path
        from PIL import Image
        import numpy as np
        from eikthyrnir.signal_vision import strength_immunity
        bot = self.bot()
        for stamp, immunity, signal in (("215253", None, "spd"), ("220021", True, "spd"),
                                        ("220109", True, "spd"), ("221037", False, "str")):
            with self.subTest(stamp=stamp):
                bot.mem = {}  # 서로 다른 전투의 독립 HUD 자료
                bot.scr = np.zeros((1920, 1080, 3), dtype=np.uint8)
                bot.scr[:88, 180:1000] = np.asarray(Image.open(Path(__file__).parent / "testdata" / ("hud_" + stamp + ".png")))
                self.assertIs(strength_immunity(bot.scr), immunity)
                self.assertEqual(bot.need_attr(), signal)
        bot.mem = {}
        bot.scr[:] = 0
        self.assertIsNone(strength_immunity(bot.scr))
        self.assertIsNone(bot.need_attr())

    def test_p3_even_preserves_two_thor_normals_and_one_frey(self):
        bot = self.bot()
        hand = [(0, "thor1", 1), (1, "thor2", 1), (2, "frey1", 3),
                (3, "tyr1", 1), (4, "skuld1", 1), (5, "ult_frey", "U")]
        bot.my_turn = Mock(return_value=True)
        bot.phase = Mock(return_value=3)
        bot.usable = Mock(side_effect=lambda: hand[:])
        def play(index, why):
            hand[:] = [x for x in hand if x[0] != index]
            return True
        bot.play = Mock(side_effect=play)
        bot.p3(2)
        self.assertCountEqual([call.args[0] for call in bot.play.call_args_list], [3, 4])
        self.assertEqual(len(hand), 4)
        bot.fill_rest.assert_called_once()

    def test_p3_stops_damage_on_phase_transition(self):
        bot = self.bot()
        bot.my_turn = Mock(return_value=True)
        bot.phase = Mock(return_value=4)
        bot.usable = Mock()
        bot.p3(2)
        bot.usable.assert_not_called()
        bot.fill_rest.assert_not_called()

    def test_blocked_fallback_keeps_last_strength_card_while_immune(self):
        bot = self.bot()
        bot.mem["stuck"] = 2
        bot.str_immune = Mock(return_value=True)
        bot.need_attr = Mock(return_value="spd")
        bot.my_turn = Mock(return_value=True)
        bot.boss_stance = Mock(return_value=False)
        hand = [(0, "frey2", 3), (1, "frey2", 3)]
        bot.usable = Mock(side_effect=lambda: hand[:])
        def play(index, why):
            hand[:] = [x for x in hand if x[0] != index]
            return True
        bot.play = Mock(side_effect=play)
        bot.p4()
        bot.play.assert_called_once()
        self.assertEqual(len(hand), 1)
        bot.fill_rest.assert_called_once()

    def test_explicit_new_batch_preserves_history_and_stops_after_three_new_losses(self):
        import tempfile
        from pathlib import Path
        bot = self.bot()
        bot.enter = Mock(return_value=True)
        bot.after = Mock(return_value=True)
        bot.record = Mock()
        bot.battle = Mock(return_value="lose")
        bot.new_batch = True
        with tempfile.TemporaryDirectory() as bot.here:
            path = Path(bot.here) / "results.json"
            history = '[{"r":"lose"},{"r":"lose"},{"r":"lose"}]'
            path.write_text(history)
            self.assertEqual(bot.run(20), (0, 3))
            self.assertFalse(bot.new_batch)
            self.assertEqual(path.read_text(), history)
            self.assertEqual(bot.initial_streak(), 3)

    def test_weekly_reset_warning_only_confirms_matching_entry_dialog(self):
        from pathlib import Path
        from unittest.mock import patch
        import numpy as np
        from PIL import Image
        from eikthyrnir.recovery import FreezeRecoveryMixin
        root = Path(__file__).parent
        source = np.zeros((1920, 1080, 3), dtype=np.uint8)
        source[:1300] = np.asarray(Image.open(root.parent / "pybattle/ref/eik_weekly_reset.png"))
        for mode, both, expected in (("enter", True, 1), ("turn", True, 0),
                                     ("enter", False, 0)):
            with self.subTest(mode=mode, both=both):
                bot = Eik(str(root))
                bot.freeze_mode = mode
                bot.check_stop = Mock()
                bot.tap = Mock()
                screen = source.copy()
                if not both: screen[740:970, 320:760] = 0
                def capture(): bot.scr = screen
                with patch.object(FreezeRecoveryMixin, "grab", side_effect=capture), patch("bot.time.sleep"):
                    bot.grab()
                self.assertEqual(bot.tap.call_count, expected)
                if expected: self.assertEqual(bot.tap.call_args.args[:2], (710, 1190))

    def test_immunity_removal_requires_three_clear_samples_and_prior_evidence(self):
        from unittest.mock import patch
        bot = self.bot()
        bot.scr = None
        bot.my_turn = Mock(return_value=True)
        bot.phase = Mock(return_value=4)
        bot.need_attr = Mock(return_value="str")
        with patch("bot.time.sleep"), patch("eikthyrnir.signal_vision.strength_immunity", side_effect=[False]*3):
            self.assertIsNone(bot.str_immune())  # P4 entry absence cannot latch.
        with patch("eikthyrnir.signal_vision.strength_immunity", return_value=True):
            self.assertIs(bot.str_immune(), True)
        with patch("bot.time.sleep"), patch("eikthyrnir.signal_vision.strength_immunity", side_effect=[False, None, False]):
            self.assertIsNone(bot.str_immune())
        with patch("bot.time.sleep"), patch("eikthyrnir.signal_vision.strength_immunity", return_value=False):
            self.assertIs(bot.str_immune(), False)
        with patch("eikthyrnir.signal_vision.strength_immunity", return_value=True) as reader:
            self.assertIs(bot.str_immune(), False)
            reader.assert_not_called()
            bot.mem = {}
            self.assertIs(bot.str_immune(), True)

    def test_immunity_absence_without_signal_does_not_latch(self):
        from unittest.mock import patch
        bot = self.bot(); bot.mem['str_immunity_seen'] = True
        bot.scr = None
        bot.my_turn = Mock(return_value=True); bot.phase = Mock(return_value=4)
        bot.need_attr = Mock(return_value=None)
        with patch("bot.time.sleep"), patch("eikthyrnir.signal_vision.strength_immunity", return_value=False):
            self.assertIsNone(bot.str_immune())
        self.assertFalse(bot.mem.get('str_immunity_removed'))

    def test_blessing_preserves_both_colors_in_previous_seventh_loss(self):
        # Previous run: 3 Frey + 3 Thor. Don't spend all Frey merely to save Thor.
        bot = self.bot()
        hand = [(i, 'frey1', 1) for i in range(3)] + [(i+3, 'thor1', 1) for i in range(3)]
        self.assertEqual(bot.blessing_attr(hand), ('str', 3))  # equally impossible; user Thor tie preference
        hand += [(6, 'thor2', 1)]
        self.assertEqual(bot.blessing_attr(hand), ('spd', 4))  # Frey3 / Thor1 remains
        hand += [(7, 'tyr1', 1), (8, 'tyr1', 1), (9, 'tyr1', 1)]
        self.assertEqual(bot.blessing_attr(hand), ('hp', 3))

    def test_p3_blessing_uses_other_attribute_to_preserve_thor_when_possible(self):
        for hp_count, expected in ((3, [4, 5, 6]), (2, [0, 1, 2])):
            with self.subTest(hp_count=hp_count):
                bot = self.bot()
                bot.phase = Mock(return_value=3)
                hand = [(i, "thor1", 1) for i in range(4)]
                hand += [(4+i, "tyr1", 1) for i in range(hp_count)]
                bot.usable = Mock(side_effect=lambda: hand[:])
                bot.my_turn = Mock(return_value=True)
                def play(index, why):
                    hand[:] = [x for x in hand if x[0] != index]
                    return True
                bot.play = Mock(side_effect=play)
                bot.p3(1)
                self.assertEqual([call.args[0] for call in bot.play.call_args_list], expected)
                bot.fill_rest.assert_called_once()
                bot.finish.assert_not_called()

    def bot(self):
        bot = Eik.__new__(Eik)
        bot.mem = {"pt4": 2, "full": 2}
        for name in ("log", "grab", "snap", "finish", "fill_rest", "_immunity_event"):
            setattr(bot, name, Mock())
        bot.play_name = Mock(return_value=False)
        bot.phase = Mock(return_value=4)
        bot.move = Mock(return_value=False)
        return bot

    def test_missing_attribute_merges_before_fallback_attacks(self):
        bot = self.bot()
        bot.str_immune = Mock(return_value=False)
        bot.need_attr = Mock(return_value="spd")
        bot.my_turn = Mock(side_effect=[True, True, False])
        bot.usable = Mock(return_value=[(0, "tyr1", 1), (1, "skuld2", 1),
                                       (2, "tyr1", 1), (3, "ult_frey", "U")])
        bot.move = Mock(return_value=True)
        bot.play = Mock()
        bot.p4()
        bot.move.assert_called_once_with("P4 순서 카드 부족 → 합치기 우선", merge_only=True)
        bot.play.assert_not_called()

    def test_batch_loss_limit(self):
        import tempfile
        from pathlib import Path
        bot = self.bot()
        bot.enter = Mock(return_value=True)
        bot.after = Mock(return_value=True)
        bot.record = Mock()
        bot.battle = Mock(return_value="lose")
        with tempfile.TemporaryDirectory() as bot.here:
            path = Path(bot.here) / "results.json"
            self.assertEqual(bot.initial_streak(), 0)
            path.write_text('[{"r":"win"},{"r":"lose"},{"r":"lose"}]')
            self.assertEqual(bot.run(3), (0, 1))
            bot.battle.assert_called_once()
            path.write_text('[{"r":"lose"},{"r":"lose"},{"r":"lose"}]')
            self.assertEqual(bot.run(3), (0, 0))
            bot.battle.assert_called_once()

    def test_partial_slots_do_not_restart_phase_strategy(self):
        bot = self.bot()
        bot.slots = Mock(return_value="ccce")
        bot.p4 = Mock()
        bot.turn(4)
        self.assertEqual(bot.mem, {"pt4": 2, "full": 2})
        bot.p4.assert_not_called()
        bot.fill_rest.assert_called_once()

    def test_transition_without_three_cards_does_not_complete_cycle(self):
        bot = self.bot()
        bot.str_immune = Mock(return_value=True)
        bot.need_attr = Mock(return_value="str")
        bot.my_turn = Mock(return_value=False)
        bot.play_name = Mock()
        bot.p4()
        self.assertEqual(bot.mem["full"], 2)
        bot.play_name.assert_not_called()

    def test_three_successful_cards_complete_cycle(self):
        bot = self.bot()
        bot.str_immune = Mock(return_value=None)
        bot.need_attr = Mock(return_value="str")
        bot.my_turn = Mock(return_value=True)
        bot.usable = Mock(return_value=[(0, "frey1", 1), (1, "tyr1", 1), (2, "thor1", 1)])
        bot.play = Mock(return_value=True)
        bot.play_name = Mock(return_value=True)
        bot.p4()
        self.assertEqual(bot.mem["full"], 3)
        self.assertEqual(bot.play.call_count, 3)
        self.assertEqual(bot.mem["seq_next"], "hp")
        self.assertEqual(bot.play_name.call_args_list[0].args[0], ["ult_frey"])
        self.assertEqual(bot.play_name.call_args_list[1].args[0], ["skuld2"])

    def test_visible_immunity_blocks_fourth_slot_ultimate_even_after_three_cycles(self):
        bot = self.bot()
        bot.str_immune = Mock(return_value=True); bot.need_attr = Mock(return_value='str')
        bot.my_turn = Mock(return_value=True)
        bot.usable = Mock(return_value=[(0,'frey1',1),(1,'tyr1',1),(2,'thor1',1)])
        bot.play = Mock(return_value=True)
        bot.p4()
        self.assertEqual(bot.mem['full'], 3)
        self.assertFalse(any(call.args[0] == ['ult_frey'] for call in bot.play_name.call_args_list))

    def test_p2_after_strength_turn_uses_single_stance_for_protection(self):
        bot = self.bot(); bot.mem['p2_last_attr'] = 'str'
        bot.phase = Mock(return_value=2); bot.my_turn = Mock(return_value=True)
        hand = [(0,'skuld2',1),(1,'frey1',3),(2,'frey2',3)]
        bot.usable = Mock(side_effect=lambda: hand[:])
        def play(index, why):
            hand[:] = [x for x in hand if x[0] != index]
            return True
        bot.play = Mock(side_effect=play)
        bot.p2()
        bot.play.assert_called_once()
        self.assertEqual(bot.play.call_args.args[0],0)
        bot.fill_rest.assert_called_once()

    def test_only_strength_ultimate_keeps_sequence(self):
        bot = self.bot()
        bot.mem["full"] = 0
        bot.str_immune = Mock(return_value=True)
        bot.need_attr = Mock(return_value="str")
        bot.my_turn = Mock(return_value=True)
        bot.usable = Mock(return_value=[(0, "ult_frey", "U"), (1, "tyr1", 1), (2, "thor1", 1)])
        bot.play = Mock(return_value=True)
        bot.p4()
        self.assertEqual([c.args[0] for c in bot.play.call_args_list], [0, 1, 2])

    def test_rotated_cycle_preserves_ultimate_and_prefers_normal(self):
        for start in ("hp", "spd"):
            bot = self.bot()
            bot.str_immune = Mock(return_value=True)
            bot.need_attr = Mock(return_value=start)
            bot.my_turn = Mock(return_value=True)
            bot.usable = Mock(return_value=[(0, "ult_frey", "U"), (1, "tyr1", 1),
                                            (2, "thor1", 1), (3, "frey1", 1)])
            bot.play = Mock(return_value=True)
            bot.play_name = Mock()
            bot.p4()
            self.assertEqual(bot.mem["seq_next"], start)
            self.assertCountEqual([c.args[0] for c in bot.play.call_args_list], [1, 2, 3])
            self.assertEqual(bot.play_name.call_args.args[0], ["skuld2"])

    def test_counter_fallback_uses_only_one_stance(self):
        bot = self.bot()
        bot.str_immune = Mock(return_value=False)
        bot.need_attr = Mock(return_value="spd")
        bot.my_turn = Mock(return_value=True)
        bot.boss_stance = Mock(return_value=True)
        bot.usable = Mock(return_value=[(0, "skuld2", 2), (1, "skuld2", 1),
                                       (2, "frey2", 3)])
        bot.play = Mock(return_value=True)
        bot.p4()
        bot.play.assert_called_once()
        self.assertEqual(bot.play.call_args.args[0], 0)
        bot.fill_rest.assert_called_once()

    def test_broken_sequence_does_not_attack_counter_stance(self):
        bot = self.bot()
        bot.mem["stuck"] = 2
        bot.str_immune = Mock(return_value=False)
        bot.need_attr = Mock(return_value="spd")
        bot.my_turn = Mock(return_value=True)
        bot.boss_stance = Mock(return_value=True)
        bot.usable = Mock(return_value=[(0, "ult_frey", "U"), (1, "frey2", 3), (2, "tyr1", 1)])
        bot.play = Mock()
        bot.p4()
        bot.play.assert_not_called()
        bot.finish.assert_not_called()
        bot.fill_rest.assert_called_once()


if __name__ == "__main__":
    unittest.main()
