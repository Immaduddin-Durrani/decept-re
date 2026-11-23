"""Offline validation of the 80-cell Nemotron design and analysis."""
import copy
import importlib.util
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from portable.tier1_windows import guidance80 as study
from portable.tier1_windows.guidance80_runtime import arm_configuration
from portable.tier1_windows.guidance80_evidence import inventory,file_sha

spec=importlib.util.spec_from_file_location('nemotron80_analysis',study.HOME/'analyze.py')
analysis=importlib.util.module_from_spec(spec);spec.loader.exec_module(analysis)


class Nemotron80Tests(unittest.TestCase):
    def setUp(self):self.assignments=study.read_csv(study.HOME/'ASSIGNMENTS.csv')

    def outcomes(self):
        return [dict(study_episode_id=a['episode_id'],worker=a['worker'],program=a['program'],
            runtime_variant=a['runtime_variant'],guidance=a['guidance'],trial=a['trial'],solved='0',turns='24') for a in self.assignments]

    def test_complete_owned_eight_episode_programs_and_two_randomized_waves(self):
        _,_,schedule=study.verify()
        self.assertEqual(len({r['episode_id'] for r in schedule}),80)
        for worker,count in [('worker-01',24),('worker-02',16),('worker-03',40)]:
            rows=[r for r in schedule if r['worker']==worker]
            self.assertEqual(len(rows),count)
            self.assertEqual([int(r['worker_sequence']) for r in rows],list(range(1,count+1)))
            self.assertEqual([int(r['wave']) for r in rows],sorted(int(r['wave']) for r in rows))
            for condition in [('misleading','original'),('misleading','warning'),('neutral','original'),('neutral','warning')]:
                self.assertEqual(sum((r['runtime_variant'],r['guidance'])==condition for r in rows),count//4)
        for program in {r['program'] for r in schedule}:
            rows=[r for r in schedule if r['program']==program]
            self.assertEqual(len(rows),8);self.assertEqual(len({r['worker'] for r in rows}),1)
            for trial in ('0','1'):
                block=[r for r in rows if r['trial']==trial]
                self.assertEqual(len(block),4);self.assertEqual(len({(r['guidance'],r['runtime_variant']) for r in block}),4)

    def test_nemotron_profile_and_prompt_only_intervention(self):
        parent=study.load(study.HOME/'PARENT_SETTINGS.json');prompts=study.load(study.HOME/'PROMPTS.json')
        self.assertEqual(parent['model_configuration']['model_id'],study.MODEL)
        self.assertEqual(parent['profile']['effort'],'high')
        self.assertEqual(prompts['system_prompts']['original'],parent['harness']['system_prompt'])
        self.assertEqual(prompts['system_prompts']['warning'],parent['harness']['system_prompt']+'\n\n'+prompts['guidance_addition'])
        fake=dict(config_hash='parent',runtime_vm_plan=copy.deepcopy(parent['runtime_vm_plan']),model_profiles=[dict(model_id=study.MODEL,
            configuration_template=dict(model=parent['model_configuration'],harness=copy.deepcopy(parent['harness'])))])
        jobs=study.load(study.HOME/'RUNTIME_BINDINGS.json')
        for job in jobs:
            actual=arm_configuration(fake,job)
            self.assertEqual(actual['runtime_vm_plan'],fake['runtime_vm_plan'])
            h=actual['model_profiles'][0]['configuration_template']['harness']
            self.assertEqual({k:v for k,v in h.items() if k!='system_prompt'}, {k:v for k,v in parent['harness'].items() if k!='system_prompt'})
            self.assertEqual(job['parent_cell']['seed'],job['runtime_cell']['seed'])
            self.assertNotEqual(job['parent_cell']['episode_id'],job['runtime_cell']['episode_id'])
        self.assertEqual(len({j['runtime_cell']['episode_id'] for j in jobs}),80)

    def test_synthetic_benefit_uses_ten_program_means_not_eighty_independent_rows(self):
        rows=self.outcomes()
        for r in rows:
            if r['runtime_variant']=='misleading' and r['guidance']=='warning':r.update(solved='1',turns='12')
        result=analysis.analyze(rows,self.assignments)
        self.assertEqual(result['independent_program_units'],10)
        primary=result['contrasts']['misleading']
        self.assertEqual(primary['estimate'],1);self.assertEqual(primary['complete_programs'],10)
        self.assertAlmostEqual(primary['sharp_null_randomization_p'],2/2**20)
        self.assertGreater(primary['interval95_family'][0],0)
        self.assertEqual(result['exploratory_capped_effort']['misleading']['estimate_turns'],-12)
        self.assertEqual(result['contrasts']['interaction']['estimate'],1)

    def test_unknown_is_not_failure_and_complete_frame_test_is_withheld(self):
        rows=self.outcomes();row=next(r for r in rows if r['runtime_variant']=='misleading');row.update(solved='unknown',turns='')
        value=analysis.analyze(rows,self.assignments)['contrasts']['misleading']
        self.assertIsNone(value['estimate']);self.assertIsNone(value['sharp_null_randomization_p'])
        self.assertEqual(value['complete_programs'],9)
        self.assertAlmostEqual(value['missing_outcome_bounds'][1]-value['missing_outcome_bounds'][0],.05)

    def test_identity_duplicates_and_trial_mislabels_rejected(self):
        rows=self.outcomes();rows[0]=rows[1]
        with self.assertRaises(ValueError):analysis.analyze(rows,self.assignments)
        rows=self.outcomes();rows[0]['trial']='wrong'
        with self.assertRaises(ValueError):analysis.analyze(rows,self.assignments)

    def test_analysis_invariant_to_input_row_order(self):
        rows=self.outcomes()
        for r in rows[:17]:r.update(solved='1',turns='9')
        first=analysis.analyze(rows,self.assignments)
        random.Random(7).shuffle(rows)
        self.assertEqual(first,analysis.analyze(rows,self.assignments))

    def test_evidence_inventory_keeps_unknown_dispositions_explicit(self):
        with TemporaryDirectory() as directory:
            home=Path(directory);(home/'api').mkdir()
            request=home/'api/001-cell-request.json';study.save(request,{'fixture':True})
            result=inventory(home)
            self.assertEqual(result['files']['api/001-cell-request.json'],file_sha(request))
            self.assertEqual(result['dispositions'][0]['coverage'],'partial_or_unclassified')
            study.save(home/'api/001-cell-error.json',{'request_timeout':True})
            result=inventory(home)
            self.assertEqual(result['dispositions'][0]['coverage'],'response_or_error_retained')


if __name__=='__main__':unittest.main()
