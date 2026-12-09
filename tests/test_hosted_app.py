"""Integration tests against a fresh SQLite database. No real AI traffic or production credentials."""
import os, sys, unittest, tempfile, time, json, hashlib
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'));sys.path.insert(0,str(ROOT/'integration'))
_TEMP=tempfile.TemporaryDirectory();os.environ['DATABASE_URL']='sqlite:///'+str(Path(_TEMP.name)/'test.db');os.environ.pop('REDIS_URL',None)
from fastapi.testclient import TestClient
from main import app
from store import engine,prompts,events
from sqlalchemy import select
from features import features
from analysis_rules import fingerprint
from telemetry import cost

class HostedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(app);cls.client.__enter__();cls.pw='test-long-password'
        def reg(email,name,org=None,invite=None):
            body={'email':email,'password':cls.pw,'name':name};body.update({'organisation':org} if org else {'invite':invite});r=cls.client.post('/api/register',json=body);assert r.status_code==200,r.text;return r.json()
        cls.admin=reg('owner@example.com','Owner','Team test');cls.other=reg('other@example.com','Other','Other company')
        cls.ah=cls.headers(cls.admin);cls.oh=cls.headers(cls.other)
        invite=cls.client.post('/api/invitations',headers=cls.ah,json={'email':'member@example.com','department':'Engineering','team':'Backend'});assert invite.status_code==200,invite.text
        cls.code=invite.json()['invite'];cls.member=reg('member@example.com','Member',invite=cls.code);cls.mh=cls.headers(cls.member)
        def dev(email):
            r=cls.client.post('/api/login',json={'email':email,'password':cls.pw,'kind':'device','label':'Test laptop'});assert r.status_code==200,r.text;return cls.headers(r.json())
        cls.dh=dev('member@example.com');cls.od=dev('other@example.com')
        cls.settings={'rates':{'expensive':{'input':10,'output':20},'cheap':{'input':2,'output':4}},'available_models':['expensive','cheap'],'budget_usd':100,'kwh_per_million_tokens':2,'kg_co2_per_kwh':.5,'usd_to_inr':80}
        r=cls.client.put('/api/settings',headers=cls.ah,json=cls.settings);assert r.status_code==200,r.text
    @classmethod
    def tearDownClass(cls):cls.client.__exit__(None,None,None)
    @staticmethod
    def headers(obj):return {'Authorization':'Bearer '+obj['token']}
    def test_01_registration_invite_and_isolation(self):
        self.assertEqual(self.client.get('/api/dashboard').status_code,401)
        self.assertEqual(self.client.get('/api/members',headers=self.mh).status_code,403)
        self.assertEqual(len(self.client.get('/api/members',headers=self.ah).json()),2)
        self.assertEqual(len(self.client.get('/api/members',headers=self.oh).json()),1)
        self.assertEqual(self.client.get('/api/me',headers=self.dh).json()['department'],'Engineering')
        self.assertEqual(self.client.post('/api/register',json={'name':'Third','email':'member@example.com','password':self.pw,'invite':self.code}).status_code,400)
        self.assertEqual(self.client.put('/api/settings',headers=self.mh,json={}).status_code,403)
        self.assertEqual(self.client.get('/api/dashboard',headers=self.dh).status_code,403)
        self.assertEqual(self.client.patch('/api/members/'+self.member['user']['id'],headers=self.oh,json={'department':'x','team':'x'}).status_code,404)
    def test_02_analyse_hash_comparison_and_decision(self):
        p='Can you please explain binary search in Python';meta,_=features(p,'session-a','expensive')
        r=self.client.post('/api/analyse',headers=self.dh,json=meta);self.assertEqual(r.status_code,200,r.text)
        found=r.json()['findings'];kinds={f['kind']:f for f in found};self.assertIn('model_switch',kinds);self.assertIn('prompt_compression',kinds)
        comp=kinds['model_switch']['comparison'];self.assertEqual(comp['potential_input_tokens_saved'],0);self.assertGreater(comp['potential_usd_saved'],0)
        fid=kinds['prompt_compression']['id'];self.assertEqual(self.client.post('/api/decision',headers=self.od,json={'ids':[fid],'decision':'accepted_manual'}).json()['updated'],0)
        self.assertEqual(self.client.post('/api/decision',headers=self.dh,json={'ids':[fid],'decision':'accepted_manual'}).json()['updated'],1)
        self.assertEqual(self.client.post('/api/decision',headers=self.dh,json={'ids':[fid],'decision':'rejected'}).json()['updated'],0)
        self.assertTrue(self.client.post('/api/analyse',headers=self.dh,json=meta).json()['exact'])
        self.assertFalse(self.client.post('/api/analyse',headers=self.od,json=meta).json()['exact'])
        self.assertNotIn(p,json.dumps(self.client.get('/api/dashboard',headers=self.ah).json()))
        self.assertNotIn(meta['hash'],json.dumps(self.client.get('/api/dashboard',headers=self.ah).json()))
        self.assertTrue(any(x['status']=='accepted_manual' for x in self.client.get('/api/dashboard',headers=self.mh).json()['findings']))
    def test_03_vector_similarity(self):
        meta,_=features('Explain bubble sort','semantic-session','expensive');meta.update(embedding_kind='minilm-v2',embedding=[1.0]+[0.0]*383)
        self.assertEqual(self.client.post('/api/analyse',headers=self.dh,json=meta).status_code,200)
        meta['hash']=fingerprint('Describe bubble sorting');meta['embedding']=[.95,.31225]+[0.0]*382
        r=self.client.post('/api/analyse',headers=self.dh,json=meta);self.assertEqual(r.status_code,200,r.text);self.assertIn('semantic_similarity',[x['kind'] for x in r.json()['findings']]);self.assertGreater(r.json()['similarity'],.9)
    def test_04_sensitive_and_strict_metadata(self):
        text='Explain the password: SuperSecret123';meta,_=features(text,'private-session','expensive');self.assertTrue(meta['sensitive']);self.assertEqual(meta['embedding'],[])
        r=self.client.post('/api/analyse',headers=self.dh,json=meta);self.assertEqual(r.status_code,200,r.text);self.assertIn('redaction',[x['kind'] for x in r.json()['findings']]);
        with engine.connect() as c:self.assertFalse(c.execute(select(prompts.c.id).where(prompts.c.hash==meta['hash'])).first())
        self.assertEqual(self.client.post('/api/analyse',headers=self.dh,json=meta|{'prompt':text}).status_code,422)
    def test_05_telemetry_identity_and_billing(self):
        def attr(k,v):return {'key':k,'value':{'intValue' if isinstance(v,int) else 'stringValue':v}}
        now=str(time.time_ns());span={'name':'chat model','traceId':'ab'*16,'spanId':'bc'*8,'startTimeUnixNano':now,'attributes':[attr('gen_ai.response.model','expensive'),attr('gen_ai.usage.input_tokens',1000),attr('gen_ai.usage.output_tokens',200),attr('gen_ai.usage.cache_read.input_tokens',0),attr('gen_ai.usage.cache_write.input_tokens',0),attr('receipt.member','Spoofed identity'),attr('gen_ai.prompt','Raw prompt should not persist')]}
        doc={'resourceSpans':[{'resource':{'attributes':[attr('service.name','copilot-chat'),attr('receipt.org','Other company')]},'scopeSpans':[{'spans':[span]}]}]}
        self.assertEqual(self.client.post('/otel/v1/traces',json=doc).status_code,401)
        self.assertEqual(self.client.post('/otel/v1/traces',headers=self.ah,json=doc).status_code,403)
        for _ in range(2):self.assertEqual(self.client.post('/otel/v1/traces',headers=self.dh,json=doc).status_code,200)
        r=self.client.get('/api/dashboard',headers=self.ah).json();self.assertEqual(r['summary']['calls'],1);self.assertEqual(r['summary']['tokens'],1200);self.assertAlmostEqual(r['summary']['estimated_usd'],.014);self.assertAlmostEqual(r['summary']['co2_g'],1.2);self.assertEqual(r['groups'][0]['member'],'Member');self.assertEqual(r['groups'][0]['dept'],'Engineering');self.assertNotIn('Spoofed identity',json.dumps(r));self.assertNotIn('Raw prompt should not persist',json.dumps(r));self.assertEqual(self.client.get('/api/dashboard',headers=self.oh).json()['summary']['calls'],0)
        self.assertEqual(self.client.get('/api/dashboard',headers=self.mh).json()['summary']['calls'],1)
        self.assertEqual(r['confirmed_savings']['status'],'not_verified')
    def test_06_tool_loops(self):
        data={'kind':'tool_post','session':fingerprint('loop-test'),'hash':fingerprint('tool'),'result_hash':fingerprint('result'),'tool':'Read'}
        for _ in range(3):r=self.client.post('/api/tool',headers=self.dh,json=data)
        self.assertIn('agent_loop',[x['kind'] for x in r.json()['findings']]);r=self.client.post('/api/tool',headers=self.dh,json=data|{'kind':'tool_pre','result_hash':None});self.assertIn('redundant_tool',[x['kind'] for x in r.json()['findings']])
    def test_07_device_revoke(self):
        r=self.client.get('/api/devices',headers=self.mh).json();self.assertEqual(len(r),1);did=r[0]['id'];self.assertEqual(self.client.delete('/api/devices/'+did,headers=self.oh).status_code,200);self.assertEqual(self.client.get('/api/me',headers=self.dh).status_code,200);self.client.delete('/api/devices/'+did,headers=self.mh);self.assertEqual(self.client.get('/api/me',headers=self.dh).status_code,401)
    def test_08_static_ui(self):
        self.assertEqual(self.client.get('/').status_code,200);self.assertEqual(self.client.get('/assets/app.js').status_code,200)
    def test_09_null_optional_price(self):
        self.assertAlmostEqual(cost({'model':'m','input_tokens':100,'output_tokens':100,'cached_tokens':None,'cache_write':None},{'m':{'input':1,'output':2,'cached':None,'write':None}}),.0003)

if __name__=='__main__':unittest.main()
