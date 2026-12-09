"""Metadata-only recommendation calculations; estimates are never booked as realised savings."""
import math

def compare(before, after, settings):
    # Input estimates only; output is null if not defensible. Rates in USD / million tokens.
    rates=settings.get('rates',{})
    def money(x):
        rate=rates.get(x.get('model'))
        if rate is None or x.get('input') is None: return None
        if x.get('output') is None: return x['input']*rate['input']/1e6
        return (x['input']*rate['input']+x['output']*rate['output'])/1e6
    def carbon(x):
        energy=settings.get('kwh_per_million_tokens'); grid=settings.get('kg_co2_per_kwh')
        if energy is None or grid is None or x.get('input') is None: return None
        return (x['input']+(x.get('output') or 0))*energy*grid/1000
    def delta(a,b): return round(a-b,10) if a is not None and b is not None else None
    b,a=money(before),money(after); bc,ac=carbon(before),carbon(after)
    bt,at=before.get('input'),after.get('input')
    return {'before':{**before,'usd':b,'co2_g':bc},'after':{**after,'usd':a,'co2_g':ac},'potential_input_tokens_saved':delta(bt,at),'potential_usd_saved':delta(b,a),'potential_co2_g_saved':delta(bc,ac),'basis':'Prompt input only; not an invoice or total request prediction'}

def cosine(a,b):
    if len(a)!=len(b) or not a: return 0.0
    na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(x*x for x in b))
    return sum(x*y for x,y in zip(a,b))/(na*nb) if na and nb else 0.0

def recommendations(meta, exact, similarity, settings, budget_exceeded=False):
    n=meta['tokens']; m=meta.get('model'); base={'model':m,'input':n,'output':None}
    out=[]
    def add(kind,reason,after=None,mode='advisory'):
        item={'kind':kind,'reason':reason,'mode':mode}
        if after is not None: item['comparison']=compare(base,after,settings)
        out.append(item)
    if exact:
        add('exact_repetition','An identical prompt was seen before. Check the earlier answer; context and freshness may differ.')
    elif similarity is not None:
        add('semantic_similarity' if meta['embedding_kind']=='minilm-v2' else 'lexical_similarity',f'Previous prompt similarity: {similarity:.2f}. Review before reuse; similarity is not answer equivalence.')
    if meta.get('cache_hit') and meta.get('cache_eligible'):
        add('exact_response_cache','An opted-in, local, unexpired response is available. Reuse only if still appropriate.',{'model':m,'input':0,'output':None},'manual_local_reuse')
    if meta.get('semantic_cache_score') is not None and meta.get('cache_eligible') and not meta.get('cache_hit'):
        add('semantic_response_cache',f'An approved local answer has semantic similarity {meta["semantic_cache_score"]:.2f}. Review its relevance; never automatically reuse it.',{'model':m,'input':0,'output':None},'manual_local_reuse')
    if meta.get('compressed_tokens',n)<n:
        add('prompt_compression','A shorter prompt is available locally; review meaning before resubmitting.',{'model':m,'input':meta['compressed_tokens'],'output':None},'manual_resubmit')
    if meta.get('sensitive'): add('redaction','Possible credential or personal data detected. Review and redact locally before sending.')
    if meta.get('tier')=='simple' and meta.get('cache_eligible') and m in settings.get('rates',{}):
        rates=settings['rates']; p=rates[m]; allowed=settings.get('available_models',[])
        alternatives=[k for k in allowed if k in rates and k!=m and rates[k]['input']<=p['input'] and rates[k]['output']<=p['output'] and (rates[k]['input']<p['input'] or rates[k]['output']<p['output'])]
        if alternatives:
            cheaper=min(alternatives,key=lambda k:rates[k]['input']+rates[k]['output'])
            add('model_switch','Simple standalone task; consider the configured cheaper model. Quality is not guaranteed.',{'model':cheaper,'input':n,'output':None},'manual_model_selection')
    if meta.get('tier') in ('complex','advanced'):
        add('model_escalation','Complex task: consider a stronger model if the current one is inadequate. Do not escalate automatically.')
        add('reasoning_budget','Define a stopping condition and reasoning/tool budget if the platform supports it.')
    if meta.get('context_heavy'): add('context_optimisation','Prompt references context or is long; review unnecessary history or attachments. Do not remove needed context.')
    if meta.get('attachment_hint'): add('attachment_optimisation','Review whether all referenced attachments are required. Attachment contents are not inspected.')
    if meta.get('output_hint'): add('output_optimisation','Consider specifying an appropriate output length. Output savings cannot be predicted reliably.')
    if budget_exceeded: add('budget_optimisation','The configured monthly consumption budget has been reached. Consider a lower-cost model or deferring nonessential work.')
    return out
