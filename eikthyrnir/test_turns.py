"""실기/ADB 없이 턴 중복 및 신호등 사이클 계수를 검증한다."""
import unittest
from unittest.mock import Mock
from bot import Eik


class TurnTests(unittest.TestCase):
    def bot(self):
        bot = Eik.__new__(Eik)
        bot.mem = {"pt4": 2, "full": 2}
        for name in ("log", "grab", "snap", "finish", "fill_rest"):
            setattr(bot, name, Mock())
        return bot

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
        bot.str_immune = Mock(return_value=True)
        bot.need_attr = Mock(return_value="str")
        bot.my_turn = Mock(return_value=True)
        bot.usable = Mock(return_value=[(0, "frey1", 1), (1, "tyr1", 1), (2, "thor1", 1)])
        bot.play = Mock(return_value=True)
        bot.play_name = Mock(return_value=True)
        bot.p4()
        self.assertEqual(bot.mem["full"], 3)
        self.assertEqual(bot.play.call_count, 3)
        bot.play_name.assert_called_once()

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
            bot.play_name.assert_not_called()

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
