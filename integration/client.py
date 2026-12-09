"""Local companion config and authenticated HTTP client."""
import os,json,urllib.request,urllib.parse
from pathlib import Path
HOME=Path(os.getenv('LOCALAPPDATA',str(Path.home()/'.local/share')))/'AIReceipt'
CONFIG=HOME/'device.json'
def load(): return json.loads(CONFIG.read_text(encoding='utf-8'))
def save(d):
    HOME.mkdir(parents=True,exist_ok=True); tmp=CONFIG.with_suffix('.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(d,f)
    tmp.replace(CONFIG)
    try: CONFIG.chmod(0o600)
    except OSError: pass

def validate_url(url):
    p=urllib.parse.urlsplit(url)
    if p.username or p.password or p.query or p.fragment or p.path not in ('','/'): raise ValueError('Enter only the server origin')
    if p.scheme!='https' and not (p.scheme=='http' and p.hostname in ('localhost','127.0.0.1','::1')): raise ValueError('Use HTTPS for a hosted server')
    if not p.hostname: raise ValueError('Invalid server URL')
    return url.rstrip('/')
def request(path,data=None,config=None,timeout=5,method=None):
    config=config or load(); url=validate_url(config['url']); headers={'Content-Type':'application/json'}
    if config.get('token'): headers['Authorization']='Bearer '+config['token']
    req=urllib.request.Request(url+path,data=json.dumps(data).encode() if data is not None else None,headers=headers,method=method)
    # Never follow redirects with device credentials.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**k): return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=timeout) as r: return json.load(r)
