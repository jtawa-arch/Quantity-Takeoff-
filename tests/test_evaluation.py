"""Synthetic truths verify the evaluator; these are not accuracy claims on real drawings."""
import copy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from bauen.evaluation import evaluate, make_ground_truth, match_points

SHA='a'*64


def export(points):
    return {'schema_version':'1.0','application_version':'fixture',
        'files':[{'id':'file','sha256':SHA,'name':'synthetic.pdf','kind':'pdf','status':'ready',
                  'metadata':{'pages':[{'width':1000,'height':1000}]}}],
        'occurrences':[dict(id=str(i),file_id='file',page=0,category_id='TEST',
                            x=x,y=y,status='confirmed',source='manual') for i,(x,y) in enumerate(points)]}


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.export=export([(.1,.1),(.3,.3),(.5,.5)])
        self.gold=make_ground_truth(self.export,[('file',0,'TEST')],'Teste sintético',complete=True)

    def test_metrics_duplicates_omissions_and_scope(self):
        pred=export([(.101,.1),(.102,.1),(.3,.3),(.8,.8)])
        for mark in pred['occurrences']:mark.update(source='pdf-auto',status='pending')
        pred['occurrences'].append(dict(pred['occurrences'][0],id='other',category_id='OTHER'))
        pred['occurrences'].append(dict(pred['occurrences'][0],id='rejected',status='rejected'))
        result=evaluate(self.gold,pred)
        m=result['candidate_metrics'];self.assertEqual((m['tp'],m['fp'],m['fn']),(2,2,1))
        self.assertEqual(m['precision'],.5);self.assertAlmostEqual(m['recall'],2/3)
        self.assertAlmostEqual(m['f1'],4/7)
        self.assertEqual(result['confirmed_only_metrics']['tp'],0)
        self.assertEqual(result['ignored_predictions_outside_reviewed_scopes'],1)
        self.assertEqual(len(result['scopes'][0]['false_positive_ids']),2)
        self.assertEqual(len(result['scopes'][0]['missed_truth_ids']),1)

    def test_maximum_matching_beats_greedy_and_uses_page_dimensions(self):
        truth=[{'x':.100,'y':.1},{'x':.108,'y':.1}]
        pred=[{'x':.102,'y':.1},{'x':.097,'y':.1}]
        self.assertEqual(len(match_points(truth,pred,1000,1000,6)),2)
        self.assertEqual(len(match_points(truth,pred,10000,10000,6)),0)

    def test_matching_against_exhaustive_small_cases(self):
        rng=random.Random(17)
        def brute(truth,pred,i=0,used=frozenset()):
            if i==len(pred):return 0
            choices=[brute(truth,pred,i+1,used)]
            for j,t in enumerate(truth):
                if j not in used and abs(pred[i]['x']-t['x'])<=.006:
                    choices.append(1+brute(truth,pred,i+1,used|{j}))
            return max(choices)
        for _ in range(50):
            truth=[{'x':rng.random()*.03,'y':0} for _ in range(5)]
            pred=[{'x':rng.random()*.03,'y':0} for _ in range(5)]
            self.assertEqual(len(match_points(truth,pred,1000,1000,6)),brute(truth,pred))

    def test_reject_incomplete_self_labeled_and_mismatched_data(self):
        for complete,reviewer in ((False,'A'),(True,'')):
            with self.assertRaises(ValueError):make_ground_truth(self.export,[('file',0,'TEST')],reviewer,complete=complete)
        auto=copy.deepcopy(self.export);auto['occurrences'][0]['source']='pdf-auto'
        with self.assertRaises(ValueError):make_ground_truth(auto,[('file',0,'TEST')],'A',complete=True)
        auto['occurrences'][0]['status']='pending'
        with self.assertRaises(ValueError):make_ground_truth(auto,[('file',0,'TEST')],'A',complete=True,allow_reviewed_auto=True)
        for field,value in (('file_sha256','b'*64),('complete',False),('width',500),('page',1)):
            gold=copy.deepcopy(self.gold);gold['scopes'][0][field]=value
            with self.assertRaises(ValueError):evaluate(gold,self.export)
        for tolerance in (0,-1,float('nan'),True):
            with self.assertRaises(ValueError):evaluate(self.gold,self.export,tolerance)

    def test_empty_truth_and_no_predictions_are_not_perfect_scores(self):
        empty=export([])
        gold=make_ground_truth(empty,[('file',0,'TEST')],'Teste sintético',complete=True)
        metrics=evaluate(gold,empty)['candidate_metrics']
        self.assertIsNone(metrics['precision']);self.assertIsNone(metrics['recall']);self.assertIsNone(metrics['f1'])
        self.assertEqual(evaluate(self.gold,empty)['candidate_metrics']['fn'],3)

    def test_cli_uses_exports_and_never_overwrites_a_frozen_file(self):
        script=Path(__file__).resolve().parents[1]/'scripts'/'avaliar_precisao.py'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.json';gold=root/'gold.json';result=root/'result.json'
            source.write_text(json.dumps(self.export))
            command=[sys.executable,str(script),'gabarito',str(source),'--escopo','file:1:TEST',
                     '--revisor','Teste sintético','--confirmar-completo','--saida',str(gold)]
            self.assertEqual(subprocess.run(command,capture_output=True).returncode,0)
            self.assertEqual(subprocess.run(command,capture_output=True).returncode,2)
            run=subprocess.run([sys.executable,str(script),'avaliar',str(gold),str(source),
                                '--origens','manual','--saida',str(result)],capture_output=True)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertEqual(json.loads(result.read_text())['candidate_metrics']['tp'],3)


if __name__=='__main__':unittest.main()
