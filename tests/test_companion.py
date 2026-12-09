import sys,unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'integration'))
from client import validate_url
from features import features,shorten
from install_hooks import install
from companion import jsonc
import hook,local_cache

class CompanionTests(unittest.TestCase):
    def test_url_validation(self):
        self.assertEqual(validate_url('https://receipt.example.com/'),'https://receipt.example.com');self.assertEqual(validate_url('http://localhost:8000'),'http://localhost:8000')
        for u in ('http://receipt.example.com','https://receipt.example.com/path','https://user:pw@receipt.example.com','file:///tmp'):
            with self.assertRaises(ValueError):validate_url(u)
    def test_hook_install(self):
        with tempfile.TemporaryDirectory() as d:
            path=install(d);cfg=json.loads(path.read_text());self.assertIn('userPromptSubmitted',cfg['hooks']);self.assertIn('preToolUse',cfg['hooks']);self.assertEqual(install(d),path)
            with self.assertRaises(ValueError):install(d,True)
        with tempfile.TemporaryDirectory() as d:
            cfg=json.loads(install(d,False,True).read_text());self.assertIn('userPromptTransformed',cfg['hooks']);self.assertNotIn('userPromptSubmitted',cfg['hooks'])
    def test_jsonc(self):self.assertEqual(jsonc('{"url":"https://example.com",//comment\n"a":true,}'),{'url':'https://example.com','a':True})
    def test_no_raw_metadata(self):
        p='Can you please explain binary search';m,q=features(p,'session');self.assertNotIn(p,json.dumps(m));self.assertEqual(q,'explain binary search');self.assertEqual(len(m['embedding']),256)
    def test_cache_expiry_scope_and_eligibility(self):
        with tempfile.TemporaryDirectory() as d,patch.object(local_cache,'HOME',Path(d)):
            local_cache.remember('Explain binary search','m','Approved response','u')
            self.assertEqual(local_cache.lookup('Explain binary search','m','u'),('Approved response',None));self.assertEqual(local_cache.lookup('Explain binary search','m','other'),(None,None))
            with self.assertRaises(ValueError):local_cache.remember('What is today\'s weather','m','answer','u')
            with local_cache.closing(local_cache.db()) as c, c:c.execute('UPDATE approved_answers SET expiry=0')
            self.assertEqual(local_cache.lookup('Explain binary search','m','u'),(None,None))
    def test_hook_decision_paths(self):
        cfg={'user':{'id':'u'},'legacy':True};payload={'prompt':'Can you please explain binary search','session_id':'s'};calls=[]
        def req(path,data,config,timeout):
            calls.append((path,data));return {'findings':[{'id':'1','kind':'prompt_compression','reason':'test'}]} if path=='/api/analyse' else {'updated':1}
        with patch.object(hook,'request',side_effect=req),patch.object(hook,'popup',return_value={'status':'accepted_block_requested','kind':'prompt_compression'}):
            self.assertEqual(hook.main('prompt',payload,cfg)['decision'],'block')
        self.assertNotIn(payload['prompt'],json.dumps(calls));cfg['legacy']=False
        with patch.object(hook,'request',side_effect=req),patch.object(hook,'popup',return_value={'status':'accepted_transform_requested','kind':'prompt_compression'}):
            self.assertEqual(hook.main('transform',payload|{'transformedPrompt':payload['prompt']},cfg),{'modifiedTransformedPrompt':'explain binary search'})
            self.assertEqual(hook.main('transform',payload|{'transformedPrompt':'context + '+payload['prompt']},cfg),{})
        with patch.object(hook,'request',side_effect=req),patch.object(hook,'popup',return_value={'status':'accepted_manual','kind':'prompt_compression'}):self.assertEqual(hook.main('prompt',payload,cfg),{})

if __name__=='__main__':unittest.main()
