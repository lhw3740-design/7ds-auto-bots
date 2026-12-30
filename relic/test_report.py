import importlib.util
from pathlib import Path
import unittest
import tempfile,json
from concurrent.futures import ThreadPoolExecutor
spec=importlib.util.spec_from_file_location('test_relic_report',Path(__file__).with_name('report.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def ev(kind,**kw):return dict(event=kind,session='s',time='now',**kw)

class ReportTests(unittest.TestCase):
    def test_title_decoration_noise_does_not_double_count_hero(self):
        d=m.build([ev('hero',hero='[정의의/망치]천둥의신토르'),ev('hero',hero='[정의의망치]천둥의신토르')])
        self.assertEqual(d['summary']['heroes_checked'],1)

    def test_shared_relic_is_not_counted_twice(self):
        rows=[ev('relic_observed',hero='A',relic='R',side='ordinary',crafted=True)]
        rows += [ev('max',hero='A',relic='R',stage=i) for i in (1,2,3)]
        rows += [ev('shared_relic_already_checked',hero='B',relic='R',side='ordinary')]
        d=m.build(rows)
        self.assertEqual(d['summary']['crafted'],1);self.assertEqual(d['summary']['fully_enhanced'],1)
        self.assertEqual(d['relics'][0]['heroes'],['A','B'])

    def test_ornament_ocr_noise_does_not_duplicate_the_same_relic(self):
        rows=[ev('relic_observed',hero='A',relic='바니르의양날창',side='ordinary',crafted=True),
              ev('relic_observed',hero='A',relic='_@바니르의양날창',side='ordinary',crafted=True),
              ev('max',hero='A',relic='_@바니르의양날창',stage=1),
              ev('relic_observed',hero='A',relic='바니르의양날창',side='ancient',crafted=True)]
        d=m.build(rows)
        self.assertEqual(d['summary']['crafted'],1)
        self.assertEqual(d['relics'][0]['stages']['1']['status'],'max')
        self.assertEqual(d['relics'][0]['side'],'ordinary')

    def test_live_report_and_cli_query_can_write_concurrently(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'events.jsonl').write_text(json.dumps(ev('no_relic_feature',hero='A'))+'\n')
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda _:m.generate(p),range(40)))
            self.assertEqual(json.loads((p/'report.json').read_text())['summary']['no_feature'],1)
            self.assertIn('성물 제작·강화 현황',(p/'report.md').read_text())
            self.assertFalse(list(p.glob('.*.tmp')))

    def test_uncrafted_missing_feature_and_locked_are_different(self):
        d=m.build([ev('unowned_relic',hero='A',relic='R',side='ordinary'),ev('no_relic_feature',hero='B'),
                   ev('relic_observed',hero='C',relic='ancient',side='ancient',crafted=True),
                   ev('enhancement_not_open',hero='C',relic='ancient',stage=1)])
        self.assertEqual(d['summary']['uncrafted'],1);self.assertEqual(d['summary']['no_feature'],1)
        self.assertEqual(d['summary']['locked_enhancement'],1);self.assertEqual(d['summary']['crafted'],1)

    def test_shortage_and_unconfirmed_spend_are_shown(self):
        before={'counts':[(42,80),None,(1,1),(1,1)],'cost':5000000,'relic':'R'}
        rows=[ev('skip_materials_or_budget',hero='A',relic='R',stage=1,before=before),
              ev('upgrade_pending',hero='A',relic='R',stage=2,before=before),
              ev('upgrade_unconfirmed',hero='A',relic='R',stage=2)]
        d=m.build(rows);self.assertEqual(d['summary']['blocked_materials'],1)
        self.assertEqual(d['summary']['unconfirmed_spends'],1)
        self.assertIn('부족 38',m.markdown(d));self.assertEqual(d['summary']['gold_spent'],0)
        rows += [ev('upgraded',hero='A',relic='R',stage=2,before=before,after={'status':'max'})]
        d=m.build(rows);self.assertEqual(d['summary']['unconfirmed_spends'],0)
        self.assertEqual(d['summary']['gold_spent'],5000000)

    def test_progress_does_not_claim_complete_inventory_early(self):
        d=m.build([ev('run_started',mode='run'),ev('hero',hero='A',index=1),ev('hero_complete',hero='A',completed=1)])
        text=m.markdown(d);self.assertIn('전체 보유 현황이 아닙니다',text)
        self.assertIn('이번 실행 완료 1명',text);self.assertIn('진행 중',text)

    def test_resuming_clears_previous_error_reason(self):
        d=m.build([ev('error',message='old error'),ev('run_started',mode='run',resume=True)])
        self.assertIsNone(d['progress']['reason']);self.assertNotIn('old error',m.markdown(d))

if __name__=='__main__':unittest.main()
