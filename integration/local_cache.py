"""Explicit local-only answer cache. No raw prompts are persisted; never share responses across accounts."""
import sqlite3,time,json,math
from contextlib import closing
from features import shorten
from client import HOME
from analysis_rules import fingerprint,cache_eligibility
from features import SECRET,features

def db():
    HOME.mkdir(parents=True,exist_ok=True); c=sqlite3.connect(HOME/'answers.sqlite3');c.execute('CREATE TABLE IF NOT EXISTS approved_answers (scope TEXT, hash TEXT, model TEXT, response TEXT, expiry REAL, semantic_vec TEXT, PRIMARY KEY(scope,hash,model))');return c

def lookup(prompt,model,scope,embedding=None):
    if not cache_eligibility(shorten(prompt))[0] or SECRET.search(prompt): return None,None
    with closing(db()) as c, c:
        c.execute('DELETE FROM approved_answers WHERE expiry<=?',(time.time(),));r=c.execute('SELECT response FROM approved_answers WHERE scope=? AND hash=? AND model=? AND expiry>?',(scope,fingerprint(prompt),model or '',time.time())).fetchone()
        if r:return r[0],None
        if embedding and len(embedding)==384:
            candidates=c.execute('SELECT response,semantic_vec FROM approved_answers WHERE scope=? AND model=? AND expiry>? AND semantic_vec IS NOT NULL ORDER BY expiry DESC LIMIT 500',(scope,model or '',time.time())).fetchall()
            best=None;score=.88
            for response,vec in candidates:
                v=json.loads(vec)
                if len(v)!=384:continue
                # Both are normalised by the same local embedding model.
                sim=min(1.,sum(a*b for a,b in zip(embedding,v)))
                if sim>=score:best=response;score=sim
            if best:return best,score
    return None,None

def remember(prompt,model,response,scope,semantic=False):
    if not cache_eligibility(shorten(prompt))[0] or SECRET.search(prompt) or SECRET.search(response): raise ValueError('Not eligible for local cache')
    if not response.strip() or len(response)>100000: raise ValueError('Invalid answer')
    vec=None
    if semantic:
        meta,_=features(prompt,'cache',model,True)
        if meta['embedding_kind']=='minilm-v2':vec=json.dumps(meta['embedding'])
    with closing(db()) as c, c: c.execute('INSERT OR REPLACE INTO approved_answers VALUES(?,?,?,?,?,?)',(scope,fingerprint(prompt),model or '',response,time.time()+7*86400,vec))
