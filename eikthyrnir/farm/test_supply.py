"""No live game: resource proof, navigation, bounded handoff, AUTO-only policy."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import numpy as np
from PIL import Image
from pybattle.core import Stop
from eikthyrnir.supply import SupplyMixin,SupplyNeeded
from eikthyrnir.farm.bot import Farm
from eikthyrnir.farm.vision import read_quantity,river_drop,floor_position

ROOT=Path(__file__).parent


class Base:
    def __init__(self):
        self.scr=np.zeros((1920,1080,3),np.float32);self.freeze_mode='enter'
        self.actions=[];self.enter_calls=0;self.log=Mock();self.supply_event=Mock();self.here=str(ROOT.parent)
        self.max_potions=6;self.potions=0;self.stop_path='/unused-stop'
    def grab(self):return self.scr
    def has_any(self,names):return 'stage_list' in names
    def snap(self,name):return '/frames/'+name+'.png'
    def tap(self,x,y,why=''):self.actions.append((x,y,why))
    def enter(self,timeout=120):
        self.enter_calls+=1
        if self.enter_calls==1:raise SupplyNeeded()
        return True


class Harness(SupplyMixin,Base):pass


class SupplyTests(unittest.TestCase):
    def test_real_zero_requires_recognized_glyph_not_failed_ocr(self):
        a=np.zeros((1920,1080,3),np.uint8)
        a[730:820,400:760]=np.asarray(Image.open(ROOT/'testdata/quantity0.png'))
        self.assertEqual(read_quantity(a,ocr=Mock(side_effect=AssertionError('not needed'))),0)
        self.assertIsNone(read_quantity(np.zeros_like(a),ocr=Mock(return_value=[[]])))

    def test_positive_inventory_from_real_seven_item_dialog(self):
        a=np.zeros((1920,1080,3),np.uint8)
        a[730:820,400:760]=np.asarray(Image.open(ROOT/'testdata/quantity7.png'))
        self.assertEqual(read_quantity(a),7)

    def test_real_first_clear_resource_quantities(self):
        reference=Image.open(ROOT/'anchors/river_tile.png').convert('RGB')
        for floor in (1,2,3):
            path=ROOT/('testdata/first%d.png'%floor)
            if not path.exists():continue
            with self.subTest(floor=floor):
                a=np.zeros((1920,1080,3),np.uint8)
                a[600:1120,100:980]=np.asarray(Image.open(path))
                self.assertEqual(river_drop(a,reference)['quantity'],floor)
        self.assertIsNone(river_drop(np.zeros((1920,1080,3),np.uint8),reference))

    def test_floor_number_and_footer_are_checked(self):
        rows=[{'text':'에이크쉬르니르의 은신처 3층','box':[382,912,346,34]},
              {'text':'에이크쉬르니르의 은신처 2층','box':[382,1222,346,34]},
              {'text':'에이크쉬르니르의 은신처 1층','box':[385,1538,340,28]}]
        a=np.zeros((1920,1080,3),np.uint8)
        self.assertEqual(floor_position(a,2,ocr=lambda _:rows),(555,1369))
        self.assertIsNone(floor_position(a,1,ocr=lambda _:rows))

    def test_empty_inventory_cancels_instead_of_confirming(self):
        bot=Harness()
        with patch('eikthyrnir.supply.matches',return_value=True),patch('eikthyrnir.supply.read_quantity',return_value=0),patch('eikthyrnir.supply.time.sleep'):
            with self.assertRaises(SupplyNeeded):bot.grab()
        self.assertEqual([(x,y) for x,y,_ in bot.actions],[(365,1290)])

    def test_unknown_or_changing_inventory_never_triggers_farming_or_confirm(self):
        for readings in ((None,None),(0,1),(1,None)):
            bot=Harness()
            with patch('eikthyrnir.supply.matches',return_value=True),patch('eikthyrnir.supply.read_quantity',side_effect=readings),patch('eikthyrnir.supply.time.sleep'):
                with self.assertRaises(Stop):bot.grab()
            self.assertEqual(bot.actions,[])

    def test_positive_inventory_allows_existing_entry_without_extra_tap(self):
        bot=Harness()
        with patch('eikthyrnir.supply.matches',return_value=True),patch('eikthyrnir.supply.read_quantity',return_value=6),patch('eikthyrnir.supply.time.sleep'):
            bot.grab()
        self.assertEqual(bot.actions,[])

    def test_refill_handoff_returns_to_same_fourth_floor_attempt(self):
        bot=Harness();bot.prepare_four=Mock();bot.ensure_manual=Mock();farmer=Mock();farmer.run_cycle.return_value=6
        with patch('eikthyrnir.farm.bot.Farm',return_value=farmer),patch('eikthyrnir.farm.team.Team'),patch('eikthyrnir.supply.adb'),patch('eikthyrnir.supply.time.sleep'):
            self.assertTrue(bot.enter())
        farmer.run_cycle.assert_called_once_with();farmer.reset_progress.assert_called_once_with()
        self.assertEqual(bot.enter_calls,2);self.assertEqual(bot.supply_cycles,1)
        self.assertEqual(bot.actions,[])

    def test_fourth_floor_locked_auto_is_accepted_without_tapping(self):
        bot=Harness()
        bot.scr[15:105,790:880]=np.asarray(Image.open(ROOT/'teams/auto_locked.png').convert('RGB'))
        bot.ensure_manual()
        self.assertEqual(bot.actions,[])

    def test_unrecognized_fourth_floor_auto_is_not_tapped(self):
        bot=Harness()
        with self.assertRaises(Stop):bot.ensure_manual()
        self.assertEqual(bot.actions,[])

    def test_refills_are_bounded(self):
        bot=Harness();bot.prepare_four=Mock();bot.supply_cycles=bot.MAX_SUPPLY_CYCLES
        with patch('eikthyrnir.farm.bot.Farm') as farmer:
            with self.assertRaises(Stop):bot.enter()
            farmer.assert_not_called()

    def test_prior_three_losses_stop_before_supply_entry(self):
        bot=Farm.__new__(Farm);bot.owner=None
        bot.enter_floor=Mock()
        with tempfile.TemporaryDirectory() as folder:
            bot.here=folder
            Path(folder,'results.json').write_text(json.dumps([{'floor':1,'r':'lose'}]*3))
            with self.assertRaises(Stop):bot.run_cycle()
        bot.enter_floor.assert_not_called()

    def test_remaining_potion_budget_is_shared(self):
        owner=Mock();owner.stop_path='/shared-stop';owner.max_potions=6;owner.potions=5
        bot=Farm(owner=owner)
        self.assertEqual(bot.max_potions,1);self.assertEqual(bot.stop_path,owner.stop_path)

    def test_auto_only_farm_has_no_manual_card_or_ability_routine(self):
        self.assertNotIn('turn',Farm.__dict__)
        self.assertNotIn('use_sun_ability',Farm.__dict__)
        self.assertEqual(Farm().cards,[])

if __name__=='__main__':unittest.main()
