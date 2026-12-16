"""Offline checks of the museum image index and retrieval filters."""
import collections
import json
import unittest
import numpy as np
from museums import ROOT, catalog, museums, unique_taxa, local_preview
from gallery import references

class Museums(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(ROOT/'museum13.npz',allow_pickle=False) as z:
            cls.rows=json.loads(z['meta'].tobytes())
            cls.vectors=z['vectors']

    def test_provenance(self):
        from genus_index import catalog as labels
        targets={r['name']:r['key'] for r in labels()[0] if r['missing']}
        self.assertEqual(len(self.rows),len(self.vectors))
        self.assertTrue(np.allclose(np.linalg.norm(self.vectors,axis=1),1,atol=.001))
        actual=collections.Counter(r['dataset'] for r in self.rows)
        self.assertEqual(actual,collections.Counter({r['key']:r['images'] for r in catalog() if r['images']}))
        self.assertEqual(len(self.rows),len({r['name'] for r in self.rows}))
        for r in self.rows:
            self.assertEqual(r['gbif_genus'],targets[r['genus']])
            self.assertTrue(r['credit'] and 'creativecommons.org/' in r['license'])
            self.assertEqual(r['basis'],'PRESERVED_SPECIMEN')
            self.assertEqual(r['source'],'https://www.gbif.org/occurrence/'+r['catalog'])
            if (ROOT/'museum13-images').is_dir():
                self.assertIn('local_image',local_preview(r))
        old=references()[0][:-len(self.rows)]
        for field in ('source','sha'):
            self.assertFalse({r[field] for r in self.rows}.intersection(r[field] for r in old))

    def test_scoped(self):
        g,k=collections.Counter((r['genus'],r['dataset']) for r in self.rows if r['rank']=='species').most_common(1)[0][0]
        self.assertEqual(museums(dataset=k)['total'],1)
        result=museums('local',name=g,dataset=k,limit=2)
        self.assertEqual(len({r['name'] for r in result['records']}),2)
        for r in result['records']:
            self.assertEqual(r['dataset'],k)
            self.assertEqual(r['name'].split()[0],g)
        self.assertEqual(museums('local',dataset='not-a-dataset')['total'],0)
        with self.assertRaises(ValueError):museums('live',dataset='x',name=g)

    def test_diversity(self):
        records=[dict(name=n,link=i) for i,n in enumerate(['a','a','b'])]
        self.assertEqual([r['name'] for r in unique_taxa(records+records,2)],['a','b'])
        self.assertFalse(local_preview(dict(catalog='../a')))

if __name__=='__main__':unittest.main()
