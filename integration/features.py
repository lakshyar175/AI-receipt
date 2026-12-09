"""Local feature generation: no prompt text leaves this module in metadata."""
import re, os, json, secrets
from analysis_rules import fingerprint, classify, cache_eligibility, compress_runs, token_estimate, vector
from client import HOME
SECRET=re.compile(r'(?i)(?:\b(?:api[_ -]?key|password|secret|token)\s*[:=]\s*[\w/+.-]{6,}|\bsk-[A-Za-z0-9_-]{12,}|\bgh[pousr]_[A-Za-z0-9_]{16,}|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})')
def shorten(prompt):
    # Conservative, opt-in suggestions; never blindly strip constraints or quoted text.
    p=compress_runs(prompt)
    if '\n' not in p and not any(x in p for x in ['"','`',"'",':']):
        p=re.sub(r'^\s*(?:could you please|can you please|please)\s+', '',p,flags=re.I)
        p=re.sub(r'\s+(?:please|thank you)\s*[.!]?\s*$', '',p,flags=re.I)
    return p if p.strip() and len(p)<len(prompt) else prompt

def redact(p): return SECRET.sub('[REDACTED]',p)
def features(p,session,model=None,semantic=False,cache_hit=False):
    clean=redact(p); sensitive=clean!=p; compressed=shorten(clean)
    kind='none'; embedding=[]
    if not sensitive:
        kind='lexical-v1'; embedding=json.loads(vector(clean))
        if semantic:
            try:
                from sentence_transformers import SentenceTransformer
                model_dir=HOME/'embedding-model'
                if model_dir.is_dir():
                    enc=SentenceTransformer(str(model_dir),local_files_only=True)
                    embedding=enc.encode(clean,normalize_embeddings=True).tolist();kind='minilm-v2'
            except Exception: pass
    eligible=cache_eligibility(compressed)[0] and not sensitive
    n=token_estimate(p); cn=min(n,token_estimate(compressed)) if not sensitive else n
    return {'hash':secrets.token_hex(32) if sensitive else fingerprint(p),'embedding_kind':kind,'embedding':embedding,'tokens':n,'compressed_tokens':cn,'tier':classify(compressed)['tier'],'model':model,'cache_eligible':eligible,'cache_hit':bool(cache_hit and eligible),'sensitive':sensitive,'context_heavy':len(p)>1200 or bool(re.search(r'\b(previous|above|conversation|history|attached)\b',p,re.I)),'attachment_hint':bool(re.search(r'\b(attach\w*|document|pdf|file)\b',p,re.I)),'output_hint':len(p)>400 and not bool(re.search(r'\b(short|concise|words|lines|brief)\b',p,re.I)),'session':fingerprint(session)},compressed
