"""Install dedicated workspace hooks, with explicit user consent."""
import argparse,json,sys,shlex
from pathlib import Path

def install(workspace,legacy=False,transform=False):
    root=Path(workspace).resolve()
    if not root.is_dir(): raise ValueError('Choose an existing workspace folder')
    path=root/'.github'/'hooks'/'ai-receipt.json';path.parent.mkdir(parents=True,exist_ok=True)
    script=Path(__file__).resolve().with_name('hook.py');python=Path(sys.executable)
    def ps(s): return "'"+str(s).replace("'","''")+"'"
    events={'UserPromptSubmit':'prompt','PreToolUse':'tool_pre','PostToolUse':'tool_post','Stop':'stop','PreCompact':'precompact'} if legacy else {'userPromptSubmitted':'prompt','preToolUse':'tool_pre','postToolUse':'tool_post','postToolUseFailure':'tool_failure','agentStop':'stop','preCompact':'precompact'}
    if transform and not legacy:
        events.pop('userPromptSubmitted');events['userPromptTransformed']='transform'
    config={'version':1,'hooks':{event:[{'type':'command','powershell':f'& {ps(python)} {ps(script)} {kind}','bash':f'{shlex.quote(str(python))} {shlex.quote(str(script))} {kind}',**({'timeout':60} if legacy else {'timeoutSec':60})}] for event,kind in events.items()}}
    if path.exists():
        old=json.loads(path.read_text(encoding='utf-8-sig'))
        if old!=config: raise ValueError(f'Existing hook differs: {path}. Remove/review old file before replacing.')
    path.write_text(json.dumps(config,indent=2),encoding='utf-8')
    exclude=root/'.git'/'info'/'exclude'
    if exclude.exists():
        data=exclude.read_text(encoding='utf-8')
        if '/.github/hooks/ai-receipt.json' not in data: exclude.write_text(data+'\n/.github/hooks/ai-receipt.json\n',encoding='utf-8')
    return path
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('workspace');p.add_argument('--legacy',action='store_true');p.add_argument('--transform',action='store_true');a=p.parse_args();print('Installed:',install(a.workspace,a.legacy,a.transform))
