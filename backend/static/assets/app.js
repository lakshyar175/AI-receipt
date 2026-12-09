/* No external dependencies. All untrusted values are inserted via textContent. */
const root=document.querySelector('#root');
let user=null,
    tab='Overview',
    dashboard=null,
    filter={dept:'',team:'',member:''},
    timer=null,viewEpoch=0;
const fmt=v=>v==null?'Unknown':
    Number(v).toLocaleString('en-IN',
        {maximumFractionDigits:4});
        const cash=(v,fx)=>v==null?'Unknown':
            fx?`₹${(v*fx).toFixed(4)}`:`$${v.toFixed(6)}`;
        const pretty=v=>String(v??'—').replaceAll('_',' ');
function el(tag,text,cls){
    const n=document.createElement(tag);
    if(text!==undefined&&text!==null)
        n.textContent=String(text);
    if(cls)n.className=cls;
        return n
    }
function add(parent,...nodes)
    {for(const n of nodes)
        if(n)parent.append(n);
            return parent
    }
function button(text,fn,cls='secondary')
{   const b=el('button',text,cls);
    b.type='button';b.onclick=fn;
    return b
}
function field(label,value='',type='text')
{   let l=el('label',label),
    i=el('input');
    i.type=type;
    i.value=value??'';
    i.required=true;
    add(l,i);
    return [l,i]
}
function section(title,description){
    const s=el('section',null,'panel');
    add(s,el('h2',title),description?el('p',description):null);
    return s
    }
function table(rows,cols){
    if(!rows?.length)
        return 
    el('div','No reported activity yet.','empty');
    const w=el('div',null,'tablewrap'),
    t=el('table'),
    head=el('thead'),
    hr=el('tr');
    for(const c of cols)
        hr.append(el('th',Array.isArray(c)?c[1]:pretty(c)));
    head.append(hr);const body=el('tbody');for(const r of rows){const tr=el('tr');for(const c of cols){const k=Array.isArray(c)?c[0]:c;let v=r[k];if(k==='at')v=new Date(v).toLocaleString();else if(k==='estimated_usd')v=cash(v,dashboard?.summary?.currency_inr);else if(typeof v==='number')v=fmt(v);else if(typeof v==='boolean')v=v?'Yes':'No';tr.append(el('td',v??'—'))}body.append(tr)}add(t,head,body);return add(w,t)}
async function api(path,method='GET',body){const tok=sessionStorage.getItem('receipt_token');const r=await fetch(path,{method,headers:{...(tok?{'Authorization':'Bearer '+tok}:{}),...(body!==undefined?{'Content-Type':'application/json'}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});let data;try{data=await r.json()}catch{data={detail:'Unexpected server response'}}if(!r.ok){const e=new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));e.status=r.status;throw e}return data}
function message(target,text,ok=false){target.replaceChildren(el('div',text,ok?'success':'alert'))}
async function copy(value,target){try{await navigator.clipboard.writeText(value);message(target,'Copied.',true)}catch{message(target,'Copy the displayed value manually.')}}
function signout(){viewEpoch++;clearInterval(timer);sessionStorage.removeItem('receipt_token');user=null;dashboard=null;filter={dept:'',team:'',member:''};tab='Overview';login()}
function login(mode='login',code=''){
    root.replaceChildren();
    const wrap=el('div',null,'auth'),
    card=el('section',null,'panel authcard');
    add(wrap,card);
    root.append(wrap);
    add(card,add(el('div',null,'brand'),
        el('span','R','mark'),
        el('span','AI Receipt')),
        el('h1',mode==='login'?'Welcome back':mode==='create'?'Create your organisation':'Join your team'),
        el('p','Track AI usage and optimisation while keeping your original AI application.'));
        const switcher=el('div',null,'switcher');
        for(const [id,txt] of [['login','Sign in'],['create','New organisation'],['join','Join with invite']])
            switcher.append(button(txt,()=>login(id),id===mode?'primary':'secondary'));
        card.append(switcher);
        const form=el('form',null,'formstack'),
                fields={};
                function f(k,l,t='text',v='')
                {const [label,input]=field(l,v,t);
                    fields[k]=input;
                    form.append(label)}
                    if(mode!=='login')
                        f('name','Full name');
                    f('email','Email','email');
                    f('password','Password (3+ characters for new accounts)','password');if(mode==='create')f('organisation','Organisation name');if(mode==='join')f('invite','Invitation code','text',code);const note=el('div');const submit=el('button',mode==='login'?'Sign in':'Create account','primary');submit.type='submit';add(form,note,submit);card.append(form);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{const body=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.value]));const r=await api(mode==='login'?'/api/login':'/api/register','POST',body);sessionStorage.setItem('receipt_token',r.token);user=r.user;start()}catch(e){message(note,e.message)}finally{submit.disabled=false}}}
function start(){viewEpoch++;clearInterval(timer);draw();refresh();timer=setInterval(refresh,4000)}
async function refresh(){const epoch=viewEpoch, f=JSON.stringify(filter);try{const d=await api('/api/dashboard?'+new URLSearchParams(filter));if(!user||epoch!==viewEpoch||f!==JSON.stringify(filter))return;dashboard=d;const live=document.querySelector('#live');if(live)live.textContent='● Connected';if(['Overview','Organisation','Optimisation','Receipts'].includes(tab))renderData()}catch(e){if(!user||epoch!==viewEpoch)return;if(e.status===401)signout();else{const live=document.querySelector('#live');if(live)live.textContent='Disconnected: '+e.message}}}
function draw(){root.replaceChildren();const shell=el('div',null,'shell'),aside=el('aside'),main=el('main');root.append(add(shell,aside,main));const brand=add(el('div',null,'brand'),el('span','R','mark'),add(el('div','AI Receipt'),el('small','ORGANISATION / CONTROL')));add(aside,brand,el('p','WORKSPACE','navlabel'));const tabs=['Overview','Receipts','Optimisation','Organisation','Devices',...(user.role==='admin'?['Members','Configuration']:[])];for(const t of tabs)aside.append(button(t,()=>{tab=t;draw()},'nav'+(tab===t?' active':'')));const foot=el('div',null,'foot');add(foot,el('b',user.name),el('div',user.organisation),el('div',user.department+' / '+user.team),button('Sign out',async()=>{try{await api('/api/logout','POST',{})}catch{}signout()}));aside.append(foot);const live=el('div',dashboard?'● Connected':'Connecting…','live');live.id='live';add(main,add(el('header'),add(el('div'),el('div','AI EFFICIENCY / '+user.role.toUpperCase(),'eyebrow'),el('h1',tab),el('p',user.organisation+' · Current calendar month (UTC) · '+(user.role==='admin'?'Organisation view':'Your usage'))),live));const holder=el('div');holder.id='content';main.append(holder);if(['Overview','Receipts','Organisation','Optimisation'].includes(tab)){const f=el('div',null,'filters');f.id='filters';main.insertBefore(f,holder);renderFilters();renderData()}else if(tab==='Members')members(holder);else if(tab==='Devices')devices(holder);else if(tab==='Configuration')configuration(holder)}
function renderFilters(){const target=document.querySelector('#filters');if(!target)return;const opts=dashboard?.options||[];const entries=[['dept','Department',[...new Set(opts.map(o=>o.department))].map(v=>[v,v])],['team','Team',[...new Set(opts.filter(o=>!filter.dept||o.department===filter.dept).map(o=>o.team))].map(v=>[v,v])],['member','Member',opts.filter(o=>(!filter.dept||o.department===filter.dept)&&(!filter.team||o.team===filter.team)).map(o=>[o.id,o.name])]];target.replaceChildren();for(const [k,name,choices] of entries){const l=el('label',name),s=el('select');for(const [v,t] of [['','All'],...choices]){const o=el('option',t);o.value=v;s.append(o)}s.value=filter[k];s.onchange=()=>{filter[k]=s.value;if(k==='dept'){filter.team='';filter.member=''}if(k==='team')filter.member='';renderFilters();refresh()};target.append(add(l,s))}target.append(button('Clear filters',()=>{filter={dept:'',team:'',member:''};renderFilters();refresh()}))}
function metricGrid(items){const g=el('div',null,'metrics');for(const [name,v,note] of items)g.append(add(el('article',null,'metric'),el('div',name),el('strong',v),el('small',note)));return g}
let lastTrace='';
function renderData(){const target=document.querySelector('#content');if(!target||!dashboard)return;const d=dashboard,s=d.summary,fx=s.currency_inr;renderFilters();target.replaceChildren();if(tab==='Overview'){target.append(metricGrid([['Model calls',fmt(s.calls),'Reported usage records'],['Reported tokens',fmt(s.tokens),`${fmt(s.token_coverage)} complete calls`],['Estimated bill',cash(s.estimated_usd,fx),`${s.priced_calls} priced calls`],['Carbon estimate',s.co2_g==null?'Unknown':fmt(s.co2_g)+' g',`${s.carbon_coverage} calls estimated`],['Agent tool calls',fmt(s.telemetry_tool_calls),'Reported actions'],['Failed model calls',fmt(s.failed_calls),'Reported failures']]));const budget=section('Budget outlook','Calendar-month run-rate forecast, not provider billing. Forecast requires all reported calls to have prices.');budget.append(metricGrid([['Budget',cash(s.budget,fx),'Monthly configuration'],['Forecast',cash(s.forecast,fx),'Estimated month end'],['Energy',s.energy_kwh==null?'Unknown':fmt(s.energy_kwh)+' kWh','Configured assumption']]));add(target,budget,add(section('Platform activity'),table(d.platforms,['source','model_calls','tool_calls'])),add(section('Model consumption'),table(d.models,['model','calls','tokens','estimated_usd'])))}else if(tab==='Organisation'){target.append(add(section('Department / team / individual allocation','Usage is attributed to authenticated accounts. Members only see their own records.'),table(d.groups,['dept','team','member','calls','tokens','estimated_usd','co2_g'])))}else if(tab==='Receipts'){const rows=d.events.filter(x=>x.kind==='inference'),cols=['at','member','dept','team','model','input_tokens','output_tokens','cached_tokens','estimated_usd','co2_g','source'];const bill=section('Latest AI usage receipts','Up to 200 recent events. Costs and carbon are estimates; unknown values are not zero.');bill.append(button('Export receipts CSV',()=>{const csvSafe=v=>{let t=String(v??'');if(/^[=+\-@\t\r]/.test(t))t="'"+t;return '"'+t.replaceAll('"','""')+'"'};const text=[cols.join(','),...rows.map(x=>cols.map(c=>csvSafe(x[c])).join(','))].join('\n');const u=URL.createObjectURL(new Blob([text],{type:'text/csv'}));const a=el('a');a.href=u;a.download='ai-receipts.csv';a.click();URL.revokeObjectURL(u)}));add(bill,table(rows,cols));const timeline=section('Trace timeline'),select=el('select');for(const t of ['',...new Set(d.events.map(x=>x.trace).filter(Boolean))]){const o=el('option',t||'Choose a trace');o.value=t;select.append(o)}select.value=lastTrace;select.onchange=()=>{lastTrace=select.value;renderData()};add(timeline,select,table(d.events.filter(x=>lastTrace&&x.trace===lastTrace).map(x=>({...x,tool:x.details?.tool})).sort((a,b)=>new Date(a.at)-new Date(b.at)),['at','kind','model','tool','duration_ms','failed']));add(target,bill,timeline)}else if(tab==='Optimisation'){const a=section('Optimisation comparison bills','Potential prompt-input savings only. Offers may overlap; an acceptance is not verified execution or provider billing.');if(!d.findings.length)a.append(el('div','No recommendations yet. Connect a workspace and submit a prompt.','empty'));for(const f of d.findings){const card=el('article',null,'compare');add(card,add(el('div',null,'comparehead'),add(el('div'),el('h3',pretty(f.kind)),el('small',f.member+' · '+new Date(f.at).toLocaleString())),el('span',pretty(f.status),'status')),el('p',f.reason));const c=f.comparison;if(c){const rows=[{metric:'Model',before:c.before.model,after:c.after.model,saved:'—'},{metric:'Input tokens',before:fmt(c.before.input),after:fmt(c.after.input),saved:fmt(c.potential_input_tokens_saved)},{metric:'Input cost',before:cash(c.before.usd,fx),after:cash(c.after.usd,fx),saved:cash(c.potential_usd_saved,fx)},{metric:'Input CO₂e (g)',before:fmt(c.before.co2_g),after:fmt(c.after.co2_g),saved:fmt(c.potential_co2_g_saved)}];add(card,table(rows,['metric',['before','Original'],['after','Proposed'],['saved','Potential savings']]),el('small',c.basis))}else card.append(el('small','Numerical savings cannot be estimated reliably.'));a.append(card)}add(target,a,add(section('Decision history','Confirmed savings are not yet verified by the native integration.'),table(d.finding_counts,['kind','status','count'])))}}
async function members(target){const inv=section('Invite a member','Share a one-time invitation code privately. Members register their own account.'),form=el('form',null,'formrow'),[elab,email]=field('Member email','','email'),[dlab,dep]=field('Department','Engineering'),[tlab,team]=field('Team','Backend'),submit=el('button','Create invitation','primary'),note=el('div'),out=el('div');add(form,elab,dlab,tlab,submit);add(inv,form,note,out);const list=section('Organisation members');add(target,inv,list);form.onsubmit=async e=>{e.preventDefault();try{const r=await api('/api/invitations','POST',{email:email.value,department:dep.value,team:team.value});message(note,'Invitation created. Expires in 7 days.',true);const input=el('input');input.readOnly=true;input.value=r.invite;out.replaceChildren(add(el('div',null,'invite'),input,button('Copy code',()=>copy(r.invite,note)),button('Copy invite link',()=>copy(location.origin+'/#invite='+encodeURIComponent(r.invite),note))))}catch(e){message(note,e.message)}};try{const rows=await api('/api/members');for(const m of rows){const row=el('div',null,'memberrow'),[d,di]=field('Department',m.department),[t,ti]=field('Team',m.team),active=el('input');active.type='checkbox';active.checked=m.active;active.disabled=m.role==='admin';const n=el('div');add(row,add(el('div'),el('b',m.name),el('small',m.email+' · '+m.role)),d,t,add(el('label','Active','check'),active),button('Save',async()=>{try{await api('/api/members/'+m.id,'PATCH',{department:di.value,team:ti.value,active:active.checked});message(n,'Saved.',true)}catch(e){message(n,e.message)}}));add(list,row,n)}}catch(e){list.append(el('div',e.message,'alert'))}}
async function devices(target){const s=section('Connect your laptop','Extract the project on the member’s laptop, open Start-Companion.bat, sign in and select the Copilot workspace. Keep the companion open. For hosted access use HTTPS.');const input=el('input');input.readOnly=true;input.value=location.origin;const note=el('div');add(s,add(el('div',null,'invite'),input,button('Copy server address',()=>copy(location.origin,note))),note);const list=section('Connected devices');add(target,s,list);try{const rows=await api('/api/devices');if(!rows.length)list.append(el('div','No device sessions yet.','empty'));for(const d of rows){const n=el('div');const row=add(el('div',null,'memberrow'),add(el('div'),el('b',d.label),el('small','Expires '+new Date(d.expires*1000).toLocaleString())),button('Revoke',async()=>{try{await api('/api/devices/'+d.id,'DELETE');row.remove();message(n,'Device revoked.',true)}catch(e){message(n,e.message)}}));add(list,row,n)}}catch(e){list.append(el('div',e.message,'alert'))}}
async function configuration(target){const panel=section('Organisation assumptions','Configure verified prices per million tokens and optional carbon coefficients. Existing receipts keep their original estimates. Copilot subscription invoices are separate.');target.append(panel);try{const conf=await api('/api/settings'),fields={},grid=el('div',null,'settinggrid');for(const [k,label] of [['budget_usd','Monthly budget (USD)'],['usd_to_inr','USD to INR (manual)'],['kwh_per_million_tokens','kWh per million tokens'],['kg_co2_per_kwh','kg CO₂e per kWh']]){const [l,i]=field(label,conf[k],'number');i.required=false;i.step='any';fields[k]=i;grid.append(l)}const rates=el('textarea');rates.rows=10;rates.value=JSON.stringify(conf.rates||{},null,2);const [ml,mi]=field('Available model IDs (comma-separated)',conf.available_models.join(', '));mi.required=false;const cross=el('input');cross.type='checkbox';cross.checked=conf.cross_user_repetition;const note=el('div');add(panel,grid,add(el('label','Rates (JSON)'),rates),el('p','Example schema only: {"model-id":{"input":1,"output":3}}. Supply verified actual rates.','hint'),ml,add(el('label','Enable organisation-wide exact fingerprint matching','check'),cross),button('Save settings',async()=>{try{const body={rates:JSON.parse(rates.value),available_models:mi.value.split(',').map(x=>x.trim()).filter(Boolean),cross_user_repetition:cross.checked};for(const [k,i] of Object.entries(fields))body[k]=i.value===''?null:Number(i.value);await api('/api/settings','PUT',body);message(note,'Settings saved.',true)}catch(e){message(note,e.message)}},'primary'),note)}catch(e){panel.append(el('div',e.message,'alert'))}}
(async()=>{if(sessionStorage.getItem('receipt_token')){try{user=await api('/api/me');start();return}catch{sessionStorage.removeItem('receipt_token')}}const code=new URLSearchParams(location.hash.slice(1)).get('invite')||new URLSearchParams(location.search).get('invite');if(code)history.replaceState({},'',location.pathname);login(code?'join':'login',code||'')})();
