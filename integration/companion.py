"""Graphical one-time setup and local metadata forwarder. Run on each employee laptop."""
import os,sys,json,threading,shutil,webbrowser,urllib.request,time,re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from tkinter import Tk,ttk,StringVar,BooleanVar,filedialog,messagebox,Toplevel,Text
from client import HOME,CONFIG,load,save,request,validate_url
from install_hooks import install
from local_agents import discover,files,parse,attr
from local_cache import remember

PORT=4319
class Forwarder(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        if self.path not in ('/v1/traces','/otel/v1/traces'):
            self.send_error(404);return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=16_000_000: self.send_error(413);return
            cfg=load();data=self.rfile.read(n)
            headers={'Content-Type':self.headers.get('Content-Type','application/x-protobuf'),'Authorization':'Bearer '+cfg['token']}
            if self.headers.get('Content-Encoding'): headers['Content-Encoding']=self.headers['Content-Encoding']
            url=validate_url(cfg['url'])+'/otel/v1/traces'
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self,*a,**k):return None
            req=urllib.request.Request(url,data=data,headers=headers)
            with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as r:
                output=r.read();ct=r.headers.get('Content-Type','application/x-protobuf')
            self.send_response(200);self.send_header('Content-Type',ct);self.send_header('Content-Length',str(len(output)));self.end_headers();self.wfile.write(output)
        except Exception: self.send_error(503,'AI Receipt telemetry unavailable')

def settings_path():
    if sys.platform=='win32': return Path(os.getenv('APPDATA',str(Path.home())))/'Code'/'User'/'settings.json'
    if sys.platform=='darwin': return Path.home()/'Library'/'Application Support'/'Code'/'User'/'settings.json'
    return Path(os.getenv('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'Code'/'User'/'settings.json'

def jsonc(s):
    # Strip comments and trailing commas outside quoted strings; preserve original as backup.
    pattern=r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/'
    s=re.sub(pattern,lambda m:m[0] if m[0].startswith('"') else '',s)
    s=re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])',lambda m:m[0] if m[0].startswith('"') else '',s)
    return json.loads(s or '{}')

def configure_vscode(legacy=False):
    p=settings_path();p.parent.mkdir(parents=True,exist_ok=True);old=p.read_text(encoding='utf-8-sig') if p.exists() else '{}'; d=jsonc(old)
    if not isinstance(d,dict): raise ValueError('VS Code settings are not a JSON object')
    additions={'chat.useHooks':True,'github.copilot.chat.otel.enabled':True,'github.copilot.chat.otel.exporterType':'otlp-http','github.copilot.chat.otel.otlpEndpoint':f'http://127.0.0.1:{PORT}','github.copilot.chat.otel.captureContent':False,'github.copilot.chat.otel.captureIdentity':False,'chat.agentHost.otel.enabled':True,'chat.agentHost.otel.exporterType':'otlp-http','chat.agentHost.otel.otlpEndpoint':f'http://127.0.0.1:{PORT}','chat.agentHost.otel.captureContent':False}
    # Availability of Agent Host settings depends on the installed version. Managed policy takes precedence.
    if p.exists():
        backup=p.with_name('settings.ai-receipt-backup-'+str(int(time.time()))+'.json');shutil.copy2(p,backup)
    d.update(additions);p.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');return p

class App:
    def __init__(self,root):
        self.root=root;root.title('AI Receipt · Desktop companion');root.geometry('760x735');self.f=ttk.Frame(root,padding=20);self.f.pack(fill='both',expand=True)
        self.cfg={};self.server=None;self.stop=threading.Event();self.watch_thread=None;self.generation=0
        try:self.cfg=load()
        except Exception:pass
        self.url=StringVar(value=self.cfg.get('url','http://localhost:8000'));self.email=StringVar();self.pw=StringVar();self.model=StringVar(value=self.cfg.get('selected_model',''));self.legacy=BooleanVar(value=self.cfg.get('legacy',False));self.transform=BooleanVar(value=self.cfg.get('transform',False));self.semantic=BooleanVar(value=self.cfg.get('semantic',False));self.cache=BooleanVar(value=self.cfg.get('cache_enabled',False));self.status=StringVar(value='Sign in with your AI Receipt account.');self.identity=StringVar(value='Not connected');self.workspace=StringVar(value='');self.use_logs={k:BooleanVar(value=False) for k in ('claude','codex','cursor','copilot')}
        ttk.Label(self.f,text='AI Receipt',font=('Segoe UI',22,'bold')).pack(anchor='w');ttk.Label(self.f,text='One device · One authenticated member · No AI gateway').pack(anchor='w',pady=(0,12))
        for title,var,show in [('Server address',self.url,''),('Email',self.email,''),('Password',self.pw,'*')]:
            ttk.Label(self.f,text=title).pack(anchor='w');ttk.Entry(self.f,textvariable=var,show=show).pack(fill='x',pady=(0,6))
        row=ttk.Frame(self.f);row.pack(fill='x');ttk.Button(row,text='Sign in / connect device',command=self.login).pack(side='left');ttk.Button(row,text='Sign out',command=self.logout).pack(side='left',padx=8);ttk.Button(row,text='Open dashboard',command=self.dashboard).pack(side='right')
        ttk.Label(self.f,textvariable=self.identity,font=('Segoe UI',11,'bold')).pack(anchor='w',pady=10)
        ttk.Separator(self.f).pack(fill='x',pady=4)
        ttk.Label(self.f,text='Copilot setup',font=('Segoe UI',13,'bold')).pack(anchor='w');ttk.Label(self.f,text='Choose the project folder you use in VS Code. Reload VS Code after connecting.',wraplength=660).pack(anchor='w')
        ttk.Checkbutton(self.f,text='Legacy Local harness (explicitly confirmed; blocking / resubmit)',variable=self.legacy).pack(anchor='w');ttk.Checkbutton(self.f,text='Modern transformed-prompt hook (experimental; review support)',variable=self.transform).pack(anchor='w');ttk.Label(self.f,text='Selected model ID (optional; leave blank if unknown)').pack(anchor='w');ttk.Entry(self.f,textvariable=self.model).pack(fill='x')
        ttk.Checkbutton(self.f,text='Use downloaded semantic embedding model (optional)',variable=self.semantic).pack(anchor='w');ttk.Checkbutton(self.f,text='Enable manually approved local response cache',variable=self.cache).pack(anchor='w')
        row=ttk.Frame(self.f);row.pack(fill='x',pady=6);ttk.Button(row,text='Connect Copilot workspace',command=self.connect).pack(side='left');ttk.Button(row,text='Save preferences',command=self.preferences).pack(side='left',padx=6);ttk.Button(row,text='Cache an answer',command=self.cache_answer).pack(side='right')
        ttk.Label(self.f,text='Discovered local agents (optional log import)',font=('Segoe UI',11,'bold')).pack(anchor='w',pady=(8,4));agents=ttk.Frame(self.f);agents.pack(fill='x')
        for agent,(roots,pattern,exe) in discover().items():
            present=any(p.is_dir() for p in roots) or shutil.which(exe) is not None
            if agent in self.use_logs: ttk.Checkbutton(agents,text=agent+(' ✓' if present else ''),variable=self.use_logs[agent]).pack(side='left')
            elif present: ttk.Label(agents,text=agent+' detected; no reader').pack(side='left')
        ttk.Label(self.f,text='Avoid importing Copilot logs while Copilot OTel is active. Only metadata is uploaded.',wraplength=650).pack(anchor='w');ttk.Button(self.f,text='Start selected log import',command=self.watch).pack(anchor='w',pady=4)
        ttk.Label(self.f,textvariable=self.status,wraplength=670,foreground='#12665e').pack(anchor='w',pady=8)
        if self.cfg.get('token'):
            try:self.connected(request('/api/me',config=self.cfg))
            except Exception:self.status.set('Saved session unavailable. Sign in again.')
        root.protocol('WM_DELETE_WINDOW',self.close)
    def connected(self,user):
        self.identity.set(f"{user['name']} · {user['organisation']} / {user['department']} / {user['team']}");self.status.set('Signed in. Connect a workspace; keep this window running for telemetry.')
        if not self.server:
            try:self.server=ThreadingHTTPServer(('127.0.0.1',PORT),Forwarder);threading.Thread(target=self.server.serve_forever,daemon=True).start()
            except OSError:self.status.set(f'Port {PORT} already in use. Close the other companion and restart.')
    def login(self):
        try:
            if self.cfg.get('token') and self.watch_thread and self.watch_thread.is_alive(): raise ValueError('Sign out before switching users while a log import runs.')
            url=validate_url(self.url.get().strip());data=request('/api/login',{'email':self.email.get(),'password':self.pw.get(),'kind':'device','label':os.environ.get('COMPUTERNAME','Desktop companion')[:120]},config={'url':url},timeout=10)
            # Remove previous credentials only after a new login succeeds.
            if self.cfg.get('token'):
                try:request('/api/logout',{},self.cfg)
                except Exception:pass
            self.cfg={'url':url,'token':data['token'],'user':data['user'],'legacy':self.legacy.get(),'transform':self.transform.get(),'semantic':self.semantic.get(),'cache_enabled':self.cache.get(),'selected_model':self.model.get().strip()};save(self.cfg);self.pw.set('');self.connected(data['user'])
        except Exception as e:messagebox.showerror('Login failed',str(e))
    def logout(self):
        self.generation+=1
        try:
            if self.cfg.get('token'): request('/api/logout',{},self.cfg)
        except Exception:pass
        self.cfg={};CONFIG.unlink(missing_ok=True);self.identity.set('Not connected');self.status.set('Signed out. Hooks fail open; no more upload. Revoke any unreachable device from the dashboard.')
    def preferences(self):
        if not self.cfg.get('token'):messagebox.showwarning('Sign in','Connect your device first.');return False
        self.cfg.update(legacy=self.legacy.get(),transform=self.transform.get(),semantic=self.semantic.get(),cache_enabled=self.cache.get(),selected_model=self.model.get().strip());save(self.cfg);self.status.set('Preferences saved.');return True
    def connect(self):
        if not self.cfg.get('token'):messagebox.showwarning('Sign in','Sign in first.');return
        workspace=filedialog.askdirectory(title='Choose your VS Code workspace')
        if not workspace:return
        if not messagebox.askyesno('Allow integration','Install a hook file in this workspace and back up/update VS Code telemetry settings? Prompt text stays local. Do not commit the generated hook file.'):return
        try:
            if not self.preferences():return
            path=install(workspace,self.legacy.get(),self.transform.get());p=configure_vscode(self.legacy.get());self.workspace.set(workspace)
            self.status.set('Connected. Reload VS Code and test Copilot Chat in this workspace. For Agent Host, follow README exporter configuration if telemetry is missing.')
            messagebox.showinfo('Connected',f'Hook: {path}\nVS Code settings: {p}\nReload VS Code. Keep companion open.')
        except Exception as e:messagebox.showerror('Setup failed',str(e))
    def dashboard(self):
        try:webbrowser.open(validate_url(self.url.get().strip()))
        except Exception as e:messagebox.showerror('Invalid URL',str(e))
    def cache_answer(self):
        if not self.cfg.get('token') or not self.cache.get():messagebox.showwarning('Cache','Sign in and enable local cache first.');return
        win=Toplevel(self.root);win.title('Approve a stable answer for local reuse');win.geometry('650x450');ttk.Label(win,text='Prompt (not stored)').pack(anchor='w');p=Text(win,height=5);p.pack(fill='x');ttk.Label(win,text='Response (saved locally for 7 days)').pack(anchor='w');a=Text(win,height=10);a.pack(fill='both',expand=True)
        def commit():
            try:remember(p.get('1.0','end-1c'),self.model.get().strip() or None,a.get('1.0','end-1c'),self.cfg['user']['id'],self.semantic.get());win.destroy();self.status.set('Answer stored locally. Only its prompt hash is retained.')
            except Exception as e:messagebox.showerror('Not cached',str(e))
        ttk.Button(win,text='Approve local cache',command=commit).pack(pady=6)
    def watch(self):
        if not self.cfg.get('token'):messagebox.showwarning('Sign in','Sign in first.');return
        if self.watch_thread and self.watch_thread.is_alive():self.status.set('Import already running. Sign out or restart to change selection.');return
        selected=[k for k,v in self.use_logs.items() if v.get()]
        if not selected:return
        if not messagebox.askyesno('Import metadata','Import supported local session logs under your account, including past sessions? Only do this for your own logs. Avoid duplicate OTel collection.'):return
        cfg=dict(self.cfg);registry=discover();gen=self.generation
        def run():
            state={}
            while not self.stop.is_set() and gen==self.generation:
                count=0
                for agent in selected:
                    for p in files(*registry[agent][:2]):
                        if gen!=self.generation or self.stop.is_set():return
                        try:
                            sig=(p.stat().st_size,p.stat().st_mtime_ns)
                            if state.get(p)==sig:continue
                            rows=parse(agent,p)
                            for i in range(0,len(rows),200):
                                body={'resourceSpans':[{'resource':{'attributes':[attr('service.name',agent+'-local-log')]},'scopeSpans':[{'spans':rows[i:i+200]}]}]}
                                request('/otel/v1/traces',body,cfg,timeout=15)
                            state[p]=sig;count+=len(rows)
                        except Exception:continue
                if count:self.root.after(0,lambda n=count:self.status.set(f'Imported {n} metadata records; watching for updates.'))
                self.stop.wait(10)
        self.watch_thread=threading.Thread(target=run,daemon=True);self.watch_thread.start();self.status.set('Log import running.')
    def close(self):
        self.stop.set()
        if self.server:self.server.shutdown();self.server.server_close()
        self.root.destroy()

if __name__=='__main__':
    root=Tk();app=App(root);root.mainloop()
