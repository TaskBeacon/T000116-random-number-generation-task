import unittest
import importlib.util
import sys
from pathlib import Path

spec=importlib.util.spec_from_file_location('rng_utils',Path(__file__).resolve().parents[1]/'src/utils.py')
u=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=u
spec.loader.exec_module(u)


class MetricsTests(unittest.TestCase):
    def test_profile_isolation(self):
        import yaml
        for suffix,mode in [('', 'human'),('_qa','qa'),('_scripted_sim','sim'),('_sampler_sim','sim')]:
            raw=yaml.safe_load((Path(__file__).resolve().parents[1]/'config'/f'config{suffix}.yaml').read_text('utf8'))
            u.validate_protocol(raw, mode)
            for other in {'human','qa','sim'}-{mode}:
                with self.assertRaises(ValueError):
                    u.validate_protocol(raw,other)
            raw['stimuli']['hollow']['fillColor']='#242424'
            with self.assertRaises(ValueError):
                u.validate_protocol(raw,mode)

    def test_zero_and_omitted_beats(self):
        s=u.sequence_metrics([0,0,None,1,0])
        self.assertEqual(s['digit_frequencies'][0],3)
        self.assertEqual(s['immediate_repeat_count'],1)
        self.assertEqual(s['eligible_paced_pairs'],2)
        self.assertEqual(s['ascending_count'],0)
        self.assertEqual(s['repetition_gap_beats'],[1,3])

    def test_counting_is_not_redundancy(self):
        s=u.sequence_metrics(list(range(10)))
        self.assertAlmostEqual(s['redundancy_pct'],0)
        self.assertEqual(s['counting_proportion'],1)
        self.assertEqual(s['eligible_paced_pairs'],9)
        self.assertEqual(s['transition_counts'][9][0],0)

    def test_omissions_break_pairs_but_not_repetition_history(self):
        s=u.sequence_metrics([1,None,2,2,None,1])
        self.assertEqual(s['eligible_paced_pairs'],1)
        self.assertEqual(s['counting_proportion'],0)
        self.assertEqual(s['immediate_repeat_proportion'],1)
        self.assertEqual(s['repetition_gap_beats'],[1,5])
        self.assertEqual(s['repetition_gap_valid_responses'],[1,3])
        self.assertEqual(s['transition_counts'][1][2],0)
        self.assertEqual(s['missed_beats'],2)

    def test_empty_and_complete_repetition(self):
        self.assertIsNone(u.sequence_metrics([None]*4)['redundancy_pct'])
        self.assertIsNone(u.sequence_metrics([5])['counting_proportion'])
        self.assertEqual(u.sequence_metrics([5]*4)['redundancy_pct'],100)
        self.assertEqual(u.sequence_metrics([9,0])['counting_proportion'],0)
        with self.assertRaises(ValueError):
            u.sequence_metrics([10])

    def test_record_plan_and_reset(self):
        plans=u.build_beats(3,['paced_rng'],beat_period_s=1)
        r=u.SequenceRecord()
        rows=[r.record(x,100+i,p,1) for i,(x,p) in enumerate(zip([1,None,1],plans))]
        self.assertEqual([p.cue_id for p in plans],['filled','hollow','filled'])
        self.assertEqual(rows[2]['repetition_gap_beats'],2)
        self.assertEqual(rows[2]['repetition_gap_valid_responses'],1)
        self.assertFalse(rows[2]['eligible_paced_pair'])
        self.assertEqual(rows[2]['onset_drift_s'],0)
        self.assertIsNone(u.SequenceRecord().record(1,500,plans[0],1)['repetition_gap_beats'])


if __name__=='__main__':
    unittest.main()
