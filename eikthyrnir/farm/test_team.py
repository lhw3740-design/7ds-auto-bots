import unittest
from unittest.mock import Mock,patch
import numpy as np
from pybattle.core import Stop
from eikthyrnir.farm.team import Team,find_hero,reference

class TeamTests(unittest.TestCase):
    def test_observed_face_can_move_but_unrelated_art_is_rejected(self):
        scr=np.zeros((1920,1080,3),np.uint8)
        scr[1200:1280,285:385]=reference('ban').astype(np.uint8)
        self.assertEqual(find_hero(scr,'ban'),(335,1230))
        self.assertIsNone(find_hero(scr,'mael'))

    def test_wrong_recommendation_never_gets_applied(self):
        bot=Mock();team=Team(bot);team.open=Mock();team.tap=Mock()
        with patch('eikthyrnir.farm.team.fixed',return_value=False):
            with self.assertRaises(Stop):team.four()
        self.assertEqual(team.tap.call_count,1)
        self.assertEqual(team.tap.call_args.args[:2],(195,1345))

    def test_duplicate_hero_warning_is_not_confirmed(self):
        bot=Mock();team=Team(bot);team.tap=Mock()
        with patch('eikthyrnir.farm.team.fixed',side_effect=[True,True,False]),patch('eikthyrnir.farm.team.find_hero',return_value=(335,1325)):
            with self.assertRaises(Stop):team.choose(2,'meli_other')
        # Stops on the unexpected dialog, never touches its green confirm.
        self.assertNotIn((710,1100),[x.args[:2] for x in team.tap.call_args_list])
        self.assertEqual(team.tap.call_count,3)

if __name__=='__main__':unittest.main()
