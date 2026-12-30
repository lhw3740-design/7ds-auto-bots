import argparse,importlib.util,sys
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import numpy as np
from PIL import Image
spec=importlib.util.spec_from_file_location('relic_bot',Path(__file__).with_name('bot.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class RelicTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_actual_relic_title_requires_larger_ocr(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1350:1435,350:825]=np.asarray(Image.open(Path(__file__).parent/'fixtures/meliodas_relic_title.png'))
        self.assertEqual(b.relic_identity(),'파프니르의마도갑')

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_real_stat_columns_keep_all_six_values(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1320:1500,555:870]=np.asarray(Image.open(Path(__file__).parent/'fixtures/gilthunder_stats.png'))
        self.assertEqual(b.enhancement_stats(),[480,700,2300,640,900,3200])

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_stat_ocr_retries_when_numeric_art_is_read_as_currency(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1320:1500,555:870]=np.asarray(Image.open(Path(__file__).parent/'fixtures/donar_stats.png'))
        self.assertEqual(b.enhancement_stats(),[510,350,3550,590,850,3650])

    def test_purple_background_does_not_win_over_real_stage_rings(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[970:1080]=np.asarray(Image.open(Path(__file__).parent/'fixtures/king_stage_icons.png'))
        self.assertEqual(b.stages_on_display(),(95,205,315))

    def test_hero_menu_does_not_depend_on_character_animation_ocr(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1700:1900]=np.asarray(Image.open(Path(__file__).parent/'fixtures/hero_bottom_meliodas.png'))
        self.assertTrue(b.hero_menu())
        b.scr[1740:1820,660:750]=0;self.assertFalse(b.hero_menu())

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_actual_sleep_message_is_distinct_from_regular_panels(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[870:923,265:820]=np.asarray(Image.open(Path(__file__).parent/'anchors/sleep_message.png'))
        self.assertTrue(b.sleeping())
        b.scr[:]=255;self.assertFalse(b.sleeping())

    def test_refresh_wakes_verified_sleep_overlay_and_recaptures(self):
        b=m.Relic.__new__(m.Relic);b.grab=Mock();b.image=Mock();b.sleeping=Mock(return_value=True)
        b.tap=Mock();b.snap=Mock()
        with patch.object(m.time,'sleep'):b.refresh()
        b.tap.assert_called_once_with(540,650,'호크 절전 화면 해제')
        self.assertEqual(b.grab.call_count,2)

    def test_return_waits_through_transition_without_extra_back(self):
        b=m.Relic.__new__(m.Relic);b.refresh=Mock();b.page=Mock(side_effect=['unknown','hero']);b.back=Mock()
        with patch.object(m.time,'sleep'):b.return_hero()
        b.back.assert_not_called()

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_real_enhancement_result_matches_name_and_exact_stat_changes(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[120:1810,300:930]=np.asarray(Image.open(Path(__file__).parent/'fixtures/enhance_result.png'))
        before={'relic':'파프니르의마도갑','stats':[980,900,4000,1140,1100,4900]}
        self.assertEqual(b.page(),'enhance_result');self.assertTrue(b.result_matches(before))
        self.assertFalse(b.result_matches({**before,'stats':[980,900,4000,1140,1100,4901]}))
        self.assertFalse(b.result_matches({**before,'relic':'다른성물'}))

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_thor_name_is_recovered_from_the_actual_2x_crop(self):
        im=Image.new('RGB',(1080,1920))
        im.paste(Image.open(Path(__file__).parent/'fixtures/thor_enhancement_name.png'),(260,860))
        self.assertEqual(m.enhancement_name(im,'요르드의고대도끼'),'요르드의고대도끼')
        self.assertEqual(m.enhancement_name(im,'다른성물'),'')

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_thor_success_result_matches_the_recorded_six_stats(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1010:1510,300:930]=np.asarray(Image.open(Path(__file__).parent/'fixtures/thor_result_panel.png'))
        self.assertTrue(b.result_matches({'relic':'요르드의고대도끼','stats':[640,350,2900,720,850,3000]}))

    def test_blank_wrong_name_or_incomplete_stats_never_spend(self):
        for bad in ({'relic':''},{'relic':'other'},{'stats':[1,2,3]}):
            b,state=self.fake();b.context={'relic':'test'};state.update(bad)
            b.upgrade('hero',1);b.tap.assert_not_called()
            self.assertEqual(b.event.call_args.kwargs['before']['status'],'unreadable')

    def test_resume_after_dismissed_result_selects_original_info_tab_only(self):
        b,_=self.fake();b.page=Mock(return_value='enhance');b.ensure=Mock();b.image=Mock()
        b.finish_upgrade=Mock()
        pending={'hero':'hero','relic':'test','stage':2,'before':{'relic':'test'}}
        with patch.object(m,'enhancement_name',return_value='test'):b.resume_upgrade(pending)
        b.tap.assert_called_once_with(540,780,'미확인 강화의 원래 항목 선택(소비 없음)')
        b.finish_upgrade.assert_called_once_with({'relic':'test'},'hero',2)

    def test_legacy_blank_name_without_saved_proof_cannot_be_recovered(self):
        b,_=self.fake();b.finish_upgrade=Mock()
        with self.assertRaises(RuntimeError):
            b.resume_upgrade({'hero':'hero','relic':'test','stage':2,'before':{'relic':''}})
        b.tap.assert_not_called();b.finish_upgrade.assert_not_called()

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_growth_point_overlay_is_still_the_enhancement_result(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[120:1810,300:930]=np.asarray(Image.open(Path(__file__).parent/'fixtures/thor_growth_result.png'))
        self.assertEqual(b.page(),'enhance_result')
        self.assertTrue(b.result_matches({'relic':'요르드의고대도끼','stats':[720,850,3000,1120,900,3300]}))

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_unregistered_relic_entry_and_uncrafted_preview_are_recognized(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1570:1780,250:850]=np.asarray(Image.open(Path(__file__).parent/'fixtures/no_registered_relic.png'))
        self.assertEqual(b.page(),'relic_empty')
        b.scr[:]=0
        b.scr[1330:1900,280:820]=np.asarray(Image.open(Path(__file__).parent/'fixtures/escanor_unowned.png'))
        self.assertEqual(b.page(),'unowned')
        self.assertEqual(b.relic_identity(),'프레이의룬스톤건틀릿')

    def test_return_from_unregistered_relic_uses_known_back_navigation(self):
        b=m.Relic.__new__(m.Relic);b.refresh=Mock();b.page=Mock(side_effect=['relic_empty','hero']);b.back=Mock()
        with patch.object(m.time,'sleep'):b.return_hero()
        b.back.assert_called_once()

    def test_unregistered_entry_does_not_require_owned_relic_page(self):
        b=m.Relic.__new__(m.Relic);b.navigate_to=Mock();b.read=Mock(return_value=[{'text':'성물'}])
        b.tap=Mock();b.refresh=Mock();b.page=Mock(return_value='relic_empty');b.ensure=Mock()
        self.assertTrue(b.open_relic());b.ensure.assert_not_called()

    def test_material_ratios_never_guess_unknown_digits(self):
        self.assertEqual(m.ratio([{'text':'1,234/80','confidence':1}]),(1234,80))
        for rows in ([],[{'text':'?2/80','confidence':1}],[{'text':'42/80','confidence':.5}],
                     [{'text':'42/80','confidence':1},{'text':'42/80','confidence':1}]):self.assertIsNone(m.ratio(rows))

    def test_affordability_respects_all_four_materials_and_gold_limits(self):
        c=[(55,3),(265,10),(335,5),(42,80)]
        self.assertFalse(m.affordable(c,380_000_000,5_000_000,False,10_000_000,100_000_000))
        c[-1]=(90,80);self.assertTrue(m.affordable(c,380_000_000,5_000_000,True,10_000_000,100_000_000))
        for counts,gold,cost,enabled,reserve,budget in [(c,6_000_000,5_000_000,True,2_000_000,10_000_000),
                (c,20_000_000,5_000_000,True,0,4_000_000),(c,None,5_000_000,True,0,10_000_000),
                (c,20_000_000,None,True,0,10_000_000),(c,20_000_000,5_000_000,False,0,10_000_000),
                ([(1,1),None,(9,1),(9,1)],20_000_000,5_000_000,True,0,10_000_000)]:
            self.assertFalse(m.affordable(counts,gold,cost,enabled,reserve,budget))

    def test_actual_locked_and_max_icons_on_both_sides(self):
        b=m.Relic(argparse.Namespace())
        for name,expected in [('locked_icons',(755,865,975)),('max_icons',(95,205,315))]:
            b.scr=np.zeros((1920,1080,3),np.float32)
            b.scr[970:1080]=np.asarray(Image.open(Path(__file__).parent/'fixtures'/(name+'.png')))
            self.assertEqual(b.stages_on_display(),expected)
            for x in expected:
                if name=='locked_icons':self.assertTrue(b.locked_icon(x));self.assertFalse(b.max_icon(x))
                else:self.assertTrue(b.max_icon(x));self.assertFalse(b.locked_icon(x))

    def test_lock_icon_animation_drift_is_not_an_unknown_stage(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        a=np.asarray(Image.open(Path(__file__).parent/'fixtures/locked_icons.png'))
        b.scr[965:1075]=a  # actual animation can shift the row by five pixels
        self.assertTrue(b.locked_icon(975))

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_actual_material_panel_ocr_rejects_shortage(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1300:1870,280:810]=np.asarray(Image.open(Path(__file__).parent/'fixtures/insufficient.png'))
        b.ensure=Mock();b.read=Mock(return_value=[{'text':'필요 재료','confidence':1}])
        state=b.enhance_state()
        self.assertEqual(state['counts'][0],(55,3));self.assertEqual(state['counts'][3],(42,80))
        self.assertEqual(state['status'],'insufficient');self.assertFalse(state['enabled'])
        self.assertEqual(state['cost'],5000000)

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_red_material_art_does_not_mark_sufficient_counts_as_short(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1300:1870,280:928]=np.asarray(Image.open(Path(__file__).parent/'fixtures/ready_panel.png'))
        b.ensure=Mock();b.read=Mock(return_value=[{'text':'필요 재료','confidence':1}])
        with patch.object(m,'enhancement_name',return_value='test'):state=b.enhance_state()
        self.assertEqual(state['status'],'ready');self.assertTrue(state['enabled'])
        self.assertEqual(state['stats'],[480,700,2300,880,750,2600])
        self.assertEqual(state['counts'][-1],(1125,80))

    @unittest.skipUnless(sys.platform=='darwin','macOS Vision OCR integration')
    def test_missing_material_separator_is_read_at_another_scale(self):
        b=m.Relic(argparse.Namespace());b.scr=np.zeros((1920,1080,3),np.float32)
        b.scr[1624:1674,308:777]=np.asarray(Image.open(Path(__file__).parent/'fixtures/elizabeth_counts.png'))
        b.ensure=Mock();b.read=Mock(return_value=[{'text':'필요 재료','confidence':1}])
        self.assertEqual(b.enhance_state()['counts'][1],(669,10))

    def fake(self,status='ready'):
        b=m.Relic.__new__(m.Relic);b.args=argparse.Namespace(command='run',max_upgrades=5,reserve_gold=0,gold_budget=10_000_000)
        b.spent=0;b.upgrades=0;b.save_checkpoint=Mock();b.snap=Mock(return_value='proof.png');b.event=Mock();b.tap=Mock();b.refresh=Mock()
        state={'status':status,'counts':[(3,1)]*4,'gold':20_000_000,'cost':1_000_000,'stats':[1,2,3,4,5,6],'relic':'test','enabled':True}
        b.enhance_state=Mock(return_value=state)
        return b,state

    def test_dry_scan_and_insufficient_resources_never_spend(self):
        b,state=self.fake();b.args.command='scan';b.upgrade('hero',1);b.tap.assert_not_called()
        b,state=self.fake('insufficient');b.upgrade('hero',1);b.tap.assert_not_called()
        b,state=self.fake();state['counts']=[(0,1)]*4;b.upgrade('hero',1);b.tap.assert_not_called()

    def test_unstable_pre_spend_snapshot_stops(self):
        b,state=self.fake();b.enhance_state.side_effect=[state,{**state,'gold':19_000_000}]
        with self.assertRaises(m.Stop):b.upgrade('hero',1)
        b.tap.assert_not_called()

    def test_verified_gold_deduction_records_one_success(self):
        b,state=self.fake();b.page=Mock(return_value='enhance')
        b.enhance_state.side_effect=[state,state,{'status':'max'},{'status':'max'}]
        b.read=Mock(return_value=[{'text':'19,000,000','confidence':1}])
        b.upgrade('hero',1)
        b.tap.assert_called_once();self.assertEqual(b.upgrades,1);self.assertEqual(b.spent,1000000)
        self.assertEqual(sum(c.args[0]=='upgraded' for c in b.event.call_args_list),1)

    def test_unconfirmed_spend_is_not_retried(self):
        b,state=self.fake();b.page=Mock(return_value='unknown')
        with self.assertRaises(m.Stop):b.upgrade('hero',1)
        b.tap.assert_called_once();self.assertEqual(b.spent,0)

    def test_resume_keeps_completed_heroes_and_runs_only_unfinished(self):
        b=m.Relic.__new__(m.Relic);b.args=argparse.Namespace(resume=True,max_minutes=10,max_heroes=100,max_upgrades=300,
            gold_budget=100000000,reserve_gold=10000000,command='run')
        b.visited={'A'};b.visited_relics=set();b.completed_relics=set();b.context={};b.next_pending=False
        b.upgrades=2;b.spent=10000000;b.ensure=Mock();b.return_hero=Mock();b.check_stop=Mock()
        b.event=Mock();b.save_checkpoint=Mock();b.inspect_hero=Mock();b.hero_identity=Mock(side_effect=['B','B','A'])
        b.next_hero=Mock(return_value=True);b.pending_upgrade=Mock(return_value=None)
        b.run_batch();b.inspect_hero.assert_called_once_with('B')
        self.assertEqual(b.visited,{'A','B'});self.assertEqual(b.spent,10000000)
        self.assertEqual(b.event.call_args.args[0],'finished')

    def test_other_bots_prevent_adb_access(self):
        with patch.object(m.subprocess,'check_output',return_value='123 python daily_bot.py run\n124 python hraesvelgr/bot.py run 100\n'):
            self.assertEqual(len(m.other_bots()),2)

if __name__=='__main__':unittest.main()
