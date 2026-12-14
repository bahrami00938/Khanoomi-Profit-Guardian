"""Compile literal numeric slots; never infer an intent, entity or financial result."""
import re
from financial_request import normalized,margin_literal,parse_clear_request

def compile_literals(plan,question):
    t=normalized(question)
    threshold=margin_literal(t)
    queries=[s['request'] for s in plan.get('steps',[]) if s.get('tool')=='query' and s.get('request',{}).get('operation')=='rank']
    if threshold and len(queries)>1 and len({q.get('dimension') for q in queries})==1 and not re.search(r'\bیا\b|جداگانه|مستقل',t):
        raise ValueError('شرط‌های همان گروه باید در یک query و یک conditions مشترک اجرا شوند؛ دو رتبه‌بندی مستقل، اشتراک شرط‌ها نیست.')
    notes=[]
    for step in plan.get('steps',[]):
        q=step.get('request',{})
        if step.get('tool') not in ('query','batch_margin_scenario') or q.get('operation') not in ('report','rank'):continue
        parsed=parse_clear_request(question)
        if step.get('tool')=='query' and parsed is not None and parsed.dimension==q.get('dimension')=='month' and 'sales_up_profit_down' in parsed.conditions:
            # A temporal change predicate cannot be replaced by a level filter.
            incompatible={'sales_above_average','profit_below_average','margin_below_scope'} if 'میانگین' not in t else set()
            q['conditions']=list(dict.fromkeys([c for c in q.get('conditions',[]) if c not in incompatible]+['sales_up_profit_down']))
            notes.append('source-grounded monthly change predicate preserved; absolute-level substitute removed')
        if threshold:
            value=float(threshold[1])
            if not 0<=value<=100:raise ValueError('آستانه حاشیه خارج از محدوده است.')
            q['margin_threshold']=value
            q['conditions']=list(dict.fromkeys(q.get('conditions',[])+['margin_below_target']))
            if parsed is not None and parsed.dimension==q.get('dimension') and 'sales_above_average' in parsed.conditions:
                q['conditions']=list(dict.fromkeys(q['conditions']+['sales_above_average']))
            notes.append('literal margin predicate compiled after aggregation')
    return notes

INTRINSIC_CONDITIONS={
 'loss_concentration':{'profit_negative'},
 'order_loss_summary':{'profit_negative'},
 'discounted_order_loss_summary':{'profit_negative'},
}

def compile_intrinsic_conditions(plan):
    notes=[]
    for step in plan.get('steps',[]):
        intrinsic=INTRINSIC_CONDITIONS.get(step.get('tool'),set())
        q=step.get('request',{});conditions=q.get('conditions',[])
        redundant=set(conditions)&intrinsic
        if redundant:
            q['conditions']=[condition for condition in conditions if condition not in intrinsic]
            notes.append('tool-owned whole-order negative population: duplicate intrinsic predicate canonicalized')
    return notes
