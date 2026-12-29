"""No game/ADB: preserve cleanse, sequence cleanse/Thunderclap and changed team."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('skoll_strategy',HERE/'bot.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
Skoll=module.Skoll

class StrategyTests(unittest.TestCase):
    def bot(self):
        b=Skoll.__new__(Skoll);b.mem={};b.snap=Mock();b.log=Mock();b.play=Mock(return_value=True)
        return b

    def test_last_cleanse_and_gold_donar_survive_phase_one_and_two(self):
        for phase in (1,2,3):
            b=self.bot();h=[(0,'nas2',3),(1,'donar2',3),(2,'ult_nas','U'),(3,'roxy1',1)]
            self.assertEqual(b.protected(h,phase,False),{0,1,2})
            self.assertEqual(b.pick(h,phase,False,True),(3,'roxy1',1) if phase in (1,2) else None)
            self.assertIsNone(b.pick(h[:3],phase,False,True))

    def test_duplicate_heal_and_donar_may_be_used_without_spending_reserved_copy(self):
        b=self.bot();h=[(0,'nas2',3),(1,'nas2',1),(2,'donar2',3),(3,'donar2',2)]
        self.assertEqual(b.protected(h,2,False),{0,2})
        self.assertEqual({c[0] for c in b.candidates(h,2,False)},{1,3})

    def test_mael_gauge_reduction_never_delays_phase_three_unlock(self):
        b=self.bot()
        self.assertIsNone(b.pick([(0,'mael1',3),(1,'donar2',3)],3,False,True))
        self.assertIsNone(b.pick([(0,'mael1',3)],3,True,True))

    def test_ultimate_cleanse_is_preferred_but_disabled_ultimate_is_not_selected(self):
        b=self.bot();h=[(0,'nas2',2),(1,'ult_nas','U')]
        self.assertEqual(b.cleanse_card(h),(1,'ult_nas','U'))
        h[1]=(1,'ult_nas','u')
        self.assertEqual(b.cleanse_card(h),(0,'nas2',2))

    def test_same_turn_cleanse_then_thunderclap(self):
        b=self.bot();h=[(0,'nas2',2),(1,'donar2',3)]
        self.assertTrue(b.unlock_step(h,[3,5]))
        self.assertTrue(b.mem['cleanse_queued']);self.assertNotIn('lifted',b.mem)
        self.assertTrue(b.unlock_step([(1,'donar2',3)],[3,5]))
        self.assertTrue(b.mem['lifted'])
        self.assertEqual([c.args[0] for c in b.play.call_args_list],[0,1])

    def test_failed_cleanse_or_thunderclap_never_marks_unlock(self):
        b=self.bot();b.play.return_value=False
        self.assertFalse(b.unlock_step([(0,'nas2',3),(1,'donar2',3)],[3,4]))
        self.assertNotIn('cleanse_queued',b.mem);self.assertNotIn('lifted',b.mem)
        b.mem['cleanse_queued']=True
        self.assertFalse(b.unlock_step([(1,'donar2',3)],[3,4]))
        self.assertNotIn('lifted',b.mem)

    def test_unknown_or_low_gauge_does_not_spend_cleanse(self):
        for gauges in ([None,3],[2,7],[7,0]):
            b=self.bot();self.assertFalse(b.unlock_step([(0,'nas2',3),(1,'donar2',3)],gauges))
            b.play.assert_not_called()

    def test_grey_donar_allows_cleanse_but_cannot_fake_gold_unlock(self):
        b=self.bot();self.assertTrue(b.unlock_step([(0,'nas2',3),(1,'donar2',0)],[3,3]))
        self.assertFalse(b.unlock_step([(1,'donar2',0)],[3,3]));self.assertNotIn('lifted',b.mem)

    def test_unknown_cards_and_damage_ults_are_not_fallback_before_unlock(self):
        b=self.bot();h=[(0,'?',3),(1,'ult','U'),(2,'donar2',3),(3,'nas2',1)]
        self.assertIsNone(b.pick(h,3,False,False))

    def test_actual_attack_sealed_gold_and_support_ultimate_are_identified(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata/blocked_donar_hand.png'))
        h=b.hand()
        self.assertIn((6,'donar2',3),h);self.assertIn(6,b.blocked_donar)
        self.assertIn((2,'ult_nas','U'),h);self.assertIn((1,'ult_duo','U'),h)
        self.assertEqual(b.cleanse_card(h),(2,'ult_nas','U'))

    def test_real_cracked_gold_after_heal_and_empty_left_slots(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        for file,pos,empty in [('sealed_donar_heal_hand',6,{0}),('cracked_donar_hand',7,{0,1})]:
            b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata'/(file+'.png')))
            h=b.hand()
            self.assertIn((pos,'donar2',3),h)
            self.assertTrue(empty.isdisjoint(c[0] for c in h))
        b.mem['cleanse_queued']=True;b.mem['thunderclap_pending']=True
        b.play=Mock(return_value=True);b.snap=Mock()
        self.assertTrue(b.unlock_step(h,[3,5]))
        b.play.assert_called_once_with(7,'3성 천벌 강타 → 정화 뒤 두 적 게이지 3칸 감소')
        self.assertNotIn('thunderclap_pending',b.mem)

    def test_move_skips_empty_left_and_pending_unlock_never_swipes(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata/cracked_donar_hand.png'))
        b.grab=Mock();b.slots=Mock(return_value='ceee');b.my_turn=Mock(return_value=True)
        b.check_stop=Mock();b.log=Mock()
        with patch.object(module,'adb') as adb,patch.object(module.time,'sleep'):
            b.move()
            args=adb.call_args.args
            self.assertEqual((args[3],args[5]),(str(module.HAND_X[2]),str(module.HAND_X[3])))
            adb.reset_mock();b.mem['thunderclap_pending']=True
            self.assertFalse(b.move());adb.assert_not_called()

    def test_pending_unlock_cannot_fall_through_to_moves_or_slot_closing(self):
        b=self.bot();b.mem={'thunderclap_pending':True,'g_turn':[3,4],'cleanse_queued':True}
        b.grab=Mock();b.my_turn=Mock(return_value=True);b.phase=Mock(return_value=3)
        b.slots=Mock(return_value='ceee');b.hand=Mock(return_value=[]);b.move_prompt=Mock(return_value=False)
        b.pick=Mock();b.move=Mock();b.tap=Mock()
        with patch.object(module.time,'sleep'):
            with self.assertRaises(module.Stop):b.turn(3)
        b.pick.assert_not_called();b.move.assert_not_called();b.tap.assert_not_called()
        for recovery in (b.fill_rest,b.unstick):
            with self.assertRaises(module.Stop):recovery()
        b.tap.assert_not_called()

    def test_attack_sealed_gold_requires_queued_cleanse_before_selection(self):
        b=self.bot();b.blocked_donar={1}
        self.assertFalse(b.unlock_step([(1,'donar2',3)],[3,3]));b.play.assert_not_called()
        self.assertTrue(b.unlock_step([(0,'nas2',2),(1,'donar2',3)],[3,3]))
        self.assertTrue(b.unlock_step([(1,'donar2',3)],[3,3]))
        self.assertEqual([x.args[0] for x in b.play.call_args_list],[0,1])

    def test_duo_aoe_ultimate_is_prioritized_after_unlock(self):
        b=self.bot();h=[(0,'ult_donar','U'),(1,'ult_roxy','U'),(2,'ult_duo','U')]
        self.assertEqual(b.pick(h,3,True,True),(2,'ult_duo','U'))

    def scene(self, name, phase=2):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[900:1600]=np.asarray(Image.open(HERE/'testdata'/(name+'.png')))
        _,x,y,w,h=b.anchors['phase%d'%phase]
        b.scr[y:y+h,x:x+w]=b.tpl['phase%d'%phase]
        return b

    def test_bright_prompt_is_four_empty_slots_on_both_real_backgrounds(self):
        for name in ('prompt_bright','prompt_other'):
            b=self.scene(name)
            self.assertTrue(b.has('need_move'))
            self.assertEqual(b.slots(),'eeee')
            self.assertTrue(b.my_turn())

    def test_prompt_closes_only_verified_empty_slots_without_swiping(self):
        b=self.scene('prompt_bright');b.grab=Mock();b.snap=Mock();b.log=Mock();b.tap=Mock();b.move=Mock()
        b.result_screen=Mock(return_value=None)
        with patch.object(module.time,'sleep'):b.unstick()
        self.assertEqual([c.args[:2] for c in b.tap.call_args_list],[(340,1480),(470,1480),(605,1480),(740,1480)])
        b.move.assert_not_called()

    def test_prompt_after_ability_routes_straight_to_closing(self):
        b=self.scene('prompt_bright');b.unstick=Mock();b.move=Mock()
        b.fill_rest();b.unstick.assert_called_once();b.move.assert_not_called()

    def test_ability_attack_is_not_a_turn_or_another_red_button(self):
        b=self.scene('ability_damage',3)
        self.assertFalse(b.has('need_move'));self.assertFalse(b.my_turn())
        self.assertIsNone(b.ability())
        b=self.scene('one_boss_remaining',3)
        self.assertFalse(b.has('need_move'));self.assertTrue(b.my_turn())

    def test_actual_red_ability_and_disabled_colour(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1240:1380,440:700]=np.asarray(Image.open(HERE/'testdata/escanor_ability.png'))
        hit=b.ability();self.assertIsNotNone(hit)
        self.assertLess(abs(hit[0]-540),6);self.assertLess(abs(hit[1]-1320),6)
        b.scr*=.25;self.assertIsNone(b.ability())

    def test_strong_aoe_is_saved_for_unlock_instead_of_single_target_finisher(self):
        b=self.bot();h=[(0,'donar2',3),(1,'nas2',3),(2,'mael2',3),(3,'roxy2',1),(4,'ult_duo','U'),(5,'ult_donar','U')]
        for phase in (2,3):self.assertIn(2,b.protected(h,phase,False))
        self.assertEqual(b.pick(h,3,False,True),(3,'roxy2',1))
        for name in ('ult_donar','ult_roxy','ult','escanor1','mael1','roxy1','donar1','nas1'):
            self.assertIsNone(b.pick([(0,name,'U' if name.startswith('ult') else 3)],3,True,True))

    def test_post_unlock_cleanse_makes_identified_dark_aoe_selectable(self):
        b=self.bot();b.blocked_donar=set();h=[(0,'escanor2',0),(1,'ult_duo','u'),(2,'nas2',3)]
        self.assertEqual(b.finish_cleanse_needed(h),(2,'nas2',3))
        self.assertEqual(b.pick(h,3,True,True),(2,'nas2',3))
        b.mem['cleanse_queued']=True
        self.assertEqual(b.pick(h,3,True,False),(1,'ult_duo','u'))
        self.assertIsNone(b.finish_cleanse_needed(h))

    def test_rank_one_misread_still_queues_nasiens_ultimate_before_donar(self):
        b=self.bot();h=[(0,'ult_nas','U'),(6,'donar2',1)]
        self.assertTrue(b.unlock_step(h,[5,3]))
        b.play.assert_called_once_with(0,'P3 정화 먼저: ult_nas')
        self.assertTrue(b.mem['thunderclap_pending'])
        self.assertTrue(b.unlock_step([(6,'donar2',3)],[5,3]))
        self.assertEqual([c.args[0] for c in b.play.call_args_list],[0,6])

    def test_current_dark_and_cracked_gold_are_not_rank_one_or_zero(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        for file in ('dark_gold_current','released_gold_current'):
            b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata'/(file+'.png')))
            self.assertIn((6,'donar2',3),b.hand())

    def test_ready_cleanse_blocks_slot_closing_before_rank_is_readable(self):
        b=self.bot();b.phase=Mock(return_value=3);b.mem={'g_turn':[5,3]}
        b.hand=Mock(return_value=[(0,'ult_nas','U'),(6,'donar2',1)])
        b.tap=Mock();b.move=Mock()
        for recovery in (b.fill_rest,b.unstick):
            with self.assertRaises(module.Stop):recovery()
        b.tap.assert_not_called();b.move.assert_not_called()

    def test_actual_boss_visibility_replaces_three_turn_assumption(self):
        b=self.bot();b.give_up=Mock();b.find=Mock(return_value=(198,578,.99));b.mem={'lift_turns':3}
        self.assertTrue(b.check_finish_progress());b.give_up.assert_not_called()
        b.find=Mock(side_effect=lambda name,*a,**k:(198,578,.99) if name=='badge_l' else None)
        self.assertTrue(b.check_finish_progress())
        self.assertFalse(b.check_finish_progress());b.give_up.assert_called_once()

    def test_real_blue_mael_ability_and_disabled_colour(self):
        b=Skoll(str(HERE));b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1240:1380,440:700]=np.asarray(Image.open(HERE/'testdata/mael_ability.png'))
        hit=b.ability();self.assertIsNotNone(hit)
        self.assertLess(abs(hit[0]-540),6);self.assertLess(abs(hit[1]-1310),6)
        b.scr*=.25
        self.assertIsNone(b.ability())

    def test_real_new_team_cards_in_both_forms(self):
        b=Skoll(str(HERE))
        for file,expected in [('mael_hand',('mael1','mael2')),('escanor_hand',('escanor1','escanor2'))]:
            b.scr=np.zeros((1920,1080,3),np.float32)
            b.scr[1630:1900]=np.asarray(Image.open(HERE/'testdata'/(file+'.png')))
            names=[c[1] for c in b.hand()]
            for name in expected:self.assertIn(name,names)
            if file == 'mael_hand': self.assertIn((1,'donar2',2),b.hand())

if __name__=='__main__':unittest.main()
