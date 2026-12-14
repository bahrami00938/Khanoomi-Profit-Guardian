"""One model response for meaning, grounded slots and a bounded execution plan.

No hard tool pruning, model arithmetic, generated code, or financial writes.
The existing time compiler and calculator validators remain authoritative.
"""
import copy
from semantic_intent import schema as intent_schema

from planning_contract import POLICY

def ask(agent,question,history,error=None):
    from dialogue_agent import call_json,schema,conversation_context,source_questions
    from compact_dialogue import wire_schema,expand,CompactPlanError
    from financial_orchestrator import CATALOG
    from financial_request import request_schema
    from conversation_state import planning_context
    from temporal_request import today_tehran
    context=planning_context(history)
    contract=copy.deepcopy(intent_schema()['properties']['contract'])
    contract['properties']['aggregation']={'type':'string','enum':[
        'sum','count','mean','ratio','ranking','comparison','diagnostic',
        'association','scenario','quality','unknown']}
    contract['required'].append('aggregation')
    output=wire_schema(schema(),CATALOG,named_arguments=False)
    output['properties']['semantic_contract']=contract
    output['properties']['slot_sources']={'type':'array','maxItems':24,'items':{
        'type':'object','additionalProperties':False,'properties':{
            'slot':{'type':'string','enum':['metric','grouping','condition','period','filter','limit','direction']},
            'quote':{'type':'string'},'origin':{'type':'string','enum':['current','previous']}},
        'required':['slot','quote','origin']}}
    output['required']+=['semantic_contract','slot_sources']
    from context_transitions import FIELDS
    output['properties']['scope_changes']={'type':'array','maxItems':len(FIELDS),'items':{
        'type':'object','additionalProperties':False,'properties':{
            'field':{'type':'string','enum':list(FIELDS)},'quote':{'type':'string'}},
        'required':['field','quote']}}
    output['required'].append('scope_changes')
    payload={'current_message':question,'task_context':context,
        'tools':dict(CATALOG),'tool_access':'complete_catalog_no_family_pruning',
        'parameter_domains':{k:v['enum'] for k,v in request_schema()['properties'].items() if 'enum' in v},
        'data_coverage':[agent.finance.manifest['date_min'],agent.finance.manifest['date_max']],
        'today_tehran':today_tehran().isoformat(),'validation_error':error}
    result=call_json(agent,POLICY,payload,output,'financial_integrated_plan')
    # Capture valid JSON BEFORE grounding/expansion, so rejected source quotes
    # and contract errors remain reviewable rather than disappearing from audit.
    agent.integrated_raw_result=copy.deepcopy(result)
    from semantic_intent import validate_contract
    contract=validate_contract(result.pop('semantic_contract'),integrated=True)
    sources=result.pop('slot_sources')
    from context_transitions import compile_clears
    agent.scope_clears=compile_clears(result.pop('scope_changes'),question,history,result['relation'])
    sources=validate_sources(sources,question,context,result['relation'],period=result.get('period'))
    goals={'scalar':'total','ranking':'ranking','breakdown':'breakdown',
           'comparison':'comparison','diagnostic':'diagnostic'}
    agent.semantic_intent={'relation':result['relation'],'goal':goals[result['answer_kind']],
        'family':'mixed','contract':contract,'slot_sources':sources}
    agent.semantic_candidate_tools=list(CATALOG)
    agent.planning_strategy='integrated_single_call'
    agent.planning_context_snapshot=context
    # Keep meaning in the audit even if expansion fails before an item is returned.
    if any('request' in s for s in result.get('plan',{}).get('steps',[])):return result
    try:return expand(result)
    except (ValueError,TypeError,KeyError) as error:
        raise CompactPlanError(str(error),result) from None

def validate_sources(sources,question,context,relation,period=None):
    from financial_request import normalized
    if not isinstance(sources,list) or len(sources)>24:raise ValueError('فهرست شاهدهای معنایی معتبر نیست.')
    previous=context.get('source_questions',[])
    grounded=[]
    for source in sources:
        if not isinstance(source,dict) or set(source)!={'slot','quote','origin'} or source['origin'] not in ('current','previous'):
            raise ValueError('ساختار شاهد معنایی معتبر نیست.')
        if source['slot'] not in ('metric','grouping','condition','period','filter','limit','direction') or not isinstance(source['quote'],str):
            raise ValueError('نوع شاهد معنایی معتبر نیست.')
        quote=source['quote']
        if not quote.strip():
            # Optional annotation, never a calculator parameter. Dropping an
            # empty annotation does not erase any filter or loosen execution
            # validation; explicit nonempty fabricated quotes still fail.
            continue
        if source['origin']=='current':
            if normalized(quote) not in normalized(question):raise ValueError('شاهد معنایی در سؤال جاری وجود ندارد.')
        elif relation=='new' or not any(normalized(quote) in normalized(text) for text in previous):
            raise ValueError('سؤال جدید نباید شاهد یا فیلترِ موضوع قبلی را به ارث ببرد.')
        grounded.append(source)
    return grounded
