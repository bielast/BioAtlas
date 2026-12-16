"""Synthetic regression tests. No user photos, label shortcuts or network."""
import unittest
from unittest.mock import patch
from review import review_queue, summarize
from evidence import matrix
from server import call

class ReviewTests(unittest.TestCase):
    def test_coverage_gap(self):
        label=dict(name='A a',order='O',family='F')
        other=dict(name='C c',order='O',family='F')
        refs=[dict(name='B b',order='O',family='F'),dict(name='D d',order='X',family='F')]
        models={'m1':[label,other],'m2':[other,label]}
        queue=review_queue(models,[label],{},refs,[{'A':2,'C':1}])
        self.assertEqual([q['name'] for q in queue],['B','C c'])
        self.assertEqual(queue[0]['rank'],'genus')
        self.assertFalse(review_queue({'m1':[label]},[label],{},refs,[{'B':1}]))

    def test_sparse_gallery(self):
        hits=[dict(name='A',source=str(i),cosine=s) for i,s in enumerate([.95,.2,.3])]
        a,b=summarize(hits+hits,['A','B'])
        self.assertEqual((a['n'],a['median'],b['n'],b['sparse']),(3,.3,0,True))

    @patch('evidence.read',return_value=({},[('1','','example phrase')]))
    def test_comparison(self,_):
        def row(n,c,v):
            return dict(name=n,character=c,state=v,context='female adult',source='X',locator='1',quote='example')
        records=[row('A','hair','red'),row('B','hair','red'),row('A','tip','round'),row('B','tip','flat')]
        def compare(obs,ctx='female adult'):
            return matrix(records,obs,ctx)['pairwise'][0]
        self.assertEqual(compare([])['needed'],['tip'])
        self.assertEqual(compare([])['shared'],['hair'])
        self.assertTrue(compare([])['retain_both'])
        obs=[dict(character='tip',state='flat')]
        self.assertFalse(compare(obs)['retain_both'])
        self.assertTrue(compare(obs,'')['retain_both'])
        records[-1]['context']='male adult'
        self.assertTrue(compare(obs)['retain_both'])
        records[-1]['context']='female adult'
        records[-1]['quote']='invalid'
        self.assertTrue(compare(obs)['retain_both'])
        self.assertTrue(call('matrix',dict(records=records,observed=[]))['pairwise'][0]['retain_both'])

if __name__=='__main__':
    unittest.main()
