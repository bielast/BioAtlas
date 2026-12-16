"""Tests for the supplemental genus index. No network or model downloads."""
import unittest
import numpy as np
from genus_index import catalog,subset,rank,vectors,status

class GenusIndexTests(unittest.TestCase):
    def test_scope(self):
        rows,_,manifest=catalog()
        self.assertEqual(len(rows),manifest['count'])
        self.assertEqual(len({r['name'] for r in rows}),len(rows))
        self.assertFalse(len(subset('not-a-real-taxon')))
        ids=subset('hypochilidae')
        self.assertIn('Ectatosticta',{rows[i]['name'] for i in ids})
        self.assertTrue(status('Ectatosticta',[])['missing_both'])

    def test_fusion_and_integrity(self):
        rows=catalog()[0]
        sid=subset('Ectatosticta')[0]
        scores={}
        for model in ('B2','B25'):
            x,n=vectors(model)
            self.assertEqual(len(x),len(rows))
            scores[model]=(x@x[sid].astype('f4'))/n/n[sid]
        r=rank(scores,'Araneae',[],5)
        self.assertEqual(r['ranked'][0]['name'],'Ectatosticta')
        self.assertEqual(r['uncovered'][0]['rank'],'genus')
        self.assertEqual(rank(scores,'not-a-real-taxon',[])['compared'],0)

    def test_museum(self):
        import json
        from pathlib import Path
        with np.load(Path(__file__).with_name('museum12.npz'),allow_pickle=False) as d:
            rows=json.loads(d['meta'].tobytes())
            self.assertEqual(len(rows),len(d['vectors']))
            self.assertTrue(np.allclose(np.linalg.norm(d['vectors'],axis=1),1,atol=.001))
        self.assertEqual(len(rows),len({r['source'] for r in rows}))
        self.assertTrue(all(r['basis']=='PRESERVED_SPECIMEN' and r['credit'] and r['license'] for r in rows))
        self.assertTrue(any(r['missing'] for r in rows))

if __name__=='__main__':unittest.main()
