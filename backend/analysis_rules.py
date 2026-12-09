"""Deterministic helpers. No inference model or network access."""
import hashlib, json, math, re
from collections import Counter

WEIGHTS = {'reasoning':25,'technical':20,'task_type':15,'steps':15,'length':10,'constraints':10,'context':5}
WORDS = re.compile(r"[\w'-]+", re.UNICODE)

def words(s): return WORDS.findall(s.lower())
def fingerprint(obj): return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',',':')).encode()).hexdigest()
def token_estimate(s): return math.ceil(len(s.encode('utf-8'))/4) if s else 0

def classify(s):
    t=s.lower(); n=len(words(s))
    hits=lambda p: len(re.findall(p,t))
    reasoning=hits(r'\b(prove|derive|reason|diagnose|debug|optimi[sz]e|trade.?off|analy[sz]e|evaluate)\b')
    tech=hits(r'\b(concurrency|distributed|cryptograph\w*|security|architecture|algorithm|database|code|python|sql|thread\w*|memory)\b')
    simple=bool(re.match(r'^\s*(define|what is|explain|describe|list|convert|translate)\b',t))
    complex_task=bool(re.search(r'\b(proof|implement|debug|design|architecture|audit|diagnose)\b',t))
    factors={'reasoning':min(10,reasoning*3),'technical':min(10,tech*2),'task_type':8 if complex_task else 2 if simple else 5,'steps':min(10,hits(r'\b(first|then|next|finally|after that)\b')*2+max(0,t.count('?')-1)*2),'length':min(10,n//80),'constraints':min(10,hits(r'\b(must|only|without|never|exactly|require|do not|at least|at most)\b')*2),'context':8 if re.search(r'\b(attached|previous|above|below|this file|our project|my code)\b',t) else 0}
    score=round(sum(WEIGHTS[k]*v/10 for k,v in factors.items()),1)
    tier='simple' if score<30 else 'moderate' if score<60 else 'complex' if score<80 else 'advanced'
    return {'score':score,'tier':tier,'factors':factors,'weights':WEIGHTS,'validated':False}

def cache_eligibility(s):
    t=s.strip().lower()
    if len(t)>1500 or '\n' in t: return False,'Long or multiline context'
    if re.search(r'\b(today|yesterday|tomorrow|current|latest|now|recent|live|price|weather|news|ceo|president|version|attached|file|previous|above|below|this|my|our|unique|random|personal|account|password|secret|medical|legal|stock|investment)\b',t): return False,'Potentially dynamic, private or context-dependent'
    # Deliberately narrow prototype allowlist: stable, independent computing concepts.
    if not re.match(r'^(explain|describe|define|what is|what are|difference between|compare)\b',t): return False,'Not in stable-concept allowlist'
    if not re.search(r'\b(bubble sort|insertion sort|selection sort|quick sort|merge sort|binary search|linear search|stack|queue|linked list|binary tree|hash table|recursion|polymorphism|inheritance|encapsulation|database normalization|primary key|foreign key|candidate key|super key|breadth.first search|depth.first search|time complexity|space complexity)\b',t): return False,'Outside validated prototype topic scope'
    return True,'Stable computing concept; only cache with explicit user opt-in'

def compress_runs(s):
    """Proposal only; count consecutive identical lines, never silently remove details."""
    lines=s.splitlines(); out=[]; i=0
    while i<len(lines):
        j=i+1
        while j<len(lines) and lines[j]==lines[i]: j+=1
        out.append(lines[i]+f' [identical consecutive lines: {j-i}]' if j-i>=3 and lines[i].strip() else '\n'.join(lines[i:j]))
        i=j
    result='\n'.join(out)
    return result if len(result)<len(s) else s

def vector(s):
    """Fixed-size hashed word-frequency vector, not an embedding or TF-IDF."""
    v=[0.0]*256
    for w,c in Counter(words(s)).items():
        i=int(hashlib.sha256(w.encode()).hexdigest()[:8],16)%256
        v[i]+=1+math.log(c)
    norm=math.sqrt(sum(x*x for x in v)) or 1
    return '['+','.join(f'{x/norm:.8f}' for x in v)+']'

def tfidf_scores(query, candidates):
    """Rerank small retrieved candidate set with shared-corpus TF-IDF cosine."""
    docs=[Counter(words(x)) for x in [query]+candidates]; n=len(docs)
    df=Counter(w for d in docs for w in d)
    vs=[{w:(1+math.log(c))*(1+math.log((n+1)/(df[w]+1))) for w,c in d.items()} for d in docs]
    norms=[math.sqrt(sum(x*x for x in v.values())) or 1 for v in vs]
    return [sum(x*v.get(w,0) for w,x in vs[0].items())/(norms[0]*norms[i]) for i,v in enumerate(vs[1:],1)]
