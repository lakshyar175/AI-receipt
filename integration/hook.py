"""Native Copilot hook; local review popup and metadata only. Always fail open on integration errors."""
import json,sys,os
from client import load,request
from features import features,redact
from analysis_rules import fingerprint
from local_cache import lookup

def popup(items,original=None,proposal=None,answer=None,legacy=False,tool=False,currency=None,transform=False):
    import tkinter as tk
    from tkinter import ttk
    root=tk.Tk(); root.title('AI Receipt | Optimisation opportunity');root.geometry('760x720' if answer else '720x620');root.attributes('-topmost',True)
    root.configure(bg='#f3f6f8'); choice={'status':'expired','kind':None};frame=ttk.Frame(root,padding=16);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='AI Receipt · Review before continuing',font=('Segoe UI',15,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Estimates only. Copilot controls execution; no savings booked until verified.',wraplength=660).pack(anchor='w',pady=8)
    selected=tk.StringVar(value=items[0]['kind'])
    area=tk.Text(frame,height=13,wrap='word');area.pack(fill='both',expand=True)
    for item in items:
        area.insert('end',item['kind'].replace('_',' ').title()+'\n'+item['reason']+'\n')
        c=item.get('comparison')
        if c:
            b,a=c['before'],c['after']; money=c['potential_usd_saved'];
            money_label='Unknown' if money is None else (f'₹{money*currency:.6f}' if currency else f'${money:.6f}')
            carbon=c['potential_co2_g_saved'];carbon_label='Unknown' if carbon is None else f'{carbon:.6f} g'
            area.insert('end',f"Input tokens: {b['input']} → {a['input']} | Potential money saved: {money_label} | CO₂e saved: {carbon_label}\n")
            if a.get('model')!=b.get('model'): area.insert('end',f"Model: {b.get('model')} → {a.get('model')}\n")
        area.insert('end','\n')
    area.configure(state='disabled')
    if proposal and original!=proposal:
        ttk.Label(frame,text='Local suggested prompt (review before using):').pack(anchor='w',pady=(8,2)); t=tk.Text(frame,height=4,wrap='word');t.insert('1.0',proposal);t.pack(fill='x');t.configure(state='disabled')
    if answer:
        ttk.Label(frame,text='Approved local answer (review before reuse):').pack(anchor='w',pady=(8,2)); t=tk.Text(frame,height=5,wrap='word');t.insert('1.0',answer);t.pack(fill='x');t.configure(state='disabled')
    ttk.Label(frame,text='Choose recommendation:').pack(anchor='w',pady=(8,2));ttk.Combobox(frame,textvariable=selected,values=[i['kind'] for i in items],state='readonly').pack(fill='x')
    def close(status):
        k=selected.get();choice.update(status=status,kind=k)
        if status=='accepted_manual':
            if k in ('prompt_compression','redaction') and proposal:
                root.clipboard_clear();root.clipboard_append(proposal);root.update()
            if k in ('exact_response_cache','semantic_response_cache') and answer:
                root.clipboard_clear();root.clipboard_append(answer);root.update();choice['status']='accepted_local_reuse'
            if tool and k=='redundant_tool': choice['status']='accepted_block_requested'
            elif legacy: choice['status']='accepted_block_requested'
            elif transform and k in ('prompt_compression','redaction'): choice['status']='accepted_transform_requested'
        root.destroy()
    text='Accept and request rewrite / review' if transform else ('Review / accept (copy suggestion where available)' if not legacy and not tool else 'Accept and request stop / denial')
    ttk.Button(frame,text=text,command=lambda:close('accepted_manual')).pack(fill='x',pady=(10,4))
    ttk.Button(frame,text='Continue with original',command=lambda:close('rejected')).pack(fill='x')
    root.protocol('WM_DELETE_WINDOW',lambda:close('rejected'));root.after(22000,lambda:close('expired'));root.mainloop();return choice

def main(kind,payload,config=None):
    config=config or load();session=str(payload.get('sessionId') or payload.get('session_id') or 'unknown');legacy=config.get('legacy',False)
    if kind in ('prompt','transform'):
        prompt=payload.get('prompt','');
        if not isinstance(prompt,str) or not prompt.strip(): return {}
        model=payload.get('model') or config.get('selected_model') or None
        model=model if isinstance(model,str) else None
        meta,proposal=features(prompt,session,model,config.get('semantic',False))
        if config.get('cache_enabled'):
            answer,score=lookup(prompt,model,config['user']['id'],meta['embedding'] if meta['embedding_kind']=='minilm-v2' else None)
            meta['cache_hit']=answer is not None and score is None
            meta['semantic_cache_score']=score
        else: answer=None
        can_transform=kind=='transform' and payload.get('transformedPrompt')==prompt and proposal!=prompt
        result=request('/api/analyse',meta,config,timeout=4);items=result.get('findings',[])
        if not items: return {}
        choice=popup(items,prompt,proposal,answer,legacy=legacy,currency=result.get('currency_inr'),transform=can_transform)
    else:
        name=payload.get('toolName') or payload.get('tool_name') or 'unknown';args=payload.get('toolArgs',payload.get('tool_input'));result_value=payload.get('toolResult',payload.get('tool_response',payload.get('error')))
        meta={'kind':kind,'session':fingerprint(session),'tool':str(name)[:180] if kind.startswith('tool_') else None,'hash':fingerprint([name,args]) if kind.startswith('tool_') else None,'result_hash':fingerprint(result_value) if result_value is not None else None}
        result=request('/api/tool',meta,config,timeout=4);items=result.get('findings',[])
        if not items: return {}
        choice=popup(items,tool=kind=='tool_pre')
    try:
        selected=[i['id'] for i in items if i['kind']==choice['kind']]
        if choice['status'] in ('rejected','expired'): request('/api/decision',{'ids':[i['id'] for i in items],'decision':choice['status']},config,timeout=2)
        else:
            if selected: request('/api/decision',{'ids':selected,'decision':choice['status']},config,timeout=2)
            rest=[i['id'] for i in items if i['id'] not in selected]
            if rest: request('/api/decision',{'ids':rest,'decision':'rejected'},config,timeout=2)
    except Exception: pass
    if kind=='transform' and choice['status']=='accepted_transform_requested' and can_transform: return {'modifiedTransformedPrompt':proposal}
    if choice['status']=='accepted_block_requested':
        if kind=='prompt' and legacy: return {'decision':'block','reason':'AI Receipt: user requested optimisation. Review and resubmit manually.'}
        if kind=='tool_pre' and choice['kind']=='redundant_tool':
            if legacy: return {'hookSpecificOutput':{'hookEventName':'PreToolUse','permissionDecision':'deny','permissionDecisionReason':'User declined repeated operation'}}
            return {'permissionDecision':'deny','permissionDecisionReason':'User declined repeated operation'}
    return {}
if __name__=='__main__':
    try: output=main(sys.argv[1],json.load(sys.stdin))
    except Exception: output={}; print('AI Receipt could not process hook; continuing.',file=sys.stderr)
    print(json.dumps(output))
