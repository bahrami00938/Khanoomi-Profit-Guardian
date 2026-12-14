"""Meaning extraction, separate from executable tool planning.

No financial arithmetic, executable code, or tool names belong in this contract.
The production API enables this bounded contract explicitly.
"""
import copy
from financial_request import DIMENSIONS, METRICS, CONDITIONS

GOALS = ('total', 'ranking', 'breakdown', 'comparison', 'diagnostic',
         'association', 'scenario', 'recommendation', 'data_quality', 'unsupported')
FAMILIES = ('general', 'shipping', 'returns', 'discount', 'customers',
            'basket', 'scenario', 'data_quality', 'mixed')

INSTRUCTIONS = '''Extract the meaning of the CURRENT user message, not a tool plan.
Use previous executed context only for an actual continuation. A new question must
not inherit an unrelated grouping, ranking, or period. Preserve ALL conjunctions.
Do not invent a time range: an ordinary lookup without a period uses the whole
dataset. Default display calendar is jalali. Lower profit is not negative profit;
low margin is not low profit. A why-question needs a comparison reference, which
may already exist in executed conversation context. Describe each requested
condition independently in the user's language. Never calculate financial results.
source_quote must be copied literally from the current message (or be empty for
an inherited slot). Unknown semantics must remain explicit rather than guessed.
Also encode the same meaning in contract. Use null for unknown dimension,
threshold, direction or display count. A missing period means all dataset, not
an invented recent period. A total across the shop has dimension=store, never
order. A ranking of products has dimension=product. sales_up_profit_down means
month-on-month sales increase AND profit decrease, not high sales and low margin.
sales_above_average is the disclosed default for 'high sales'. profit_negative
requires actually negative profit; profit_below_average does not. margin below
an explicit percentage uses margin_below_target with margin_threshold. Copy all
conjoined supported predicates to contract.conditions. Do not select tools.
Use empty contract.metrics for specialist metrics that have no matching enum;
do not substitute an unrelated metric. Seasonal groupings use dimension=null.
all_entities means no entity filter requested or inherited; filtered means an
explicit entity selection, inherit means the user refers to the previous result.
An ordinary new question does not inherit filters. Missing_information must not
include period solely because an ordinary whole-dataset lookup omitted it.'''

def schema():
    slot = {'type':'object', 'additionalProperties':False, 'properties':{
        'meaning':{'type':'string'}, 'source_quote':{'type':'string'}},
        'required':['meaning','source_quote']}
    contract_props={
        'dimension':{'type':['string','null'],'enum':[*DIMENSIONS,None]},
        'metrics':{'type':'array','items':{'type':'string','enum':list(METRICS)}},
        'conditions':{'type':'array','items':{'type':'string','enum':list(CONDITIONS)}},
        'margin_threshold':{'type':['number','null']},
        'direction':{'type':['string','null'],'enum':['asc','desc',None]},
        'limit':{'type':['integer','null']},
        'scope_mode':{'type':'string','enum':['all_entities','filtered','inherit','unresolved']},
    }
    props = {
        'relation':{'type':'string','enum':['new','continue','refine','answer_clarification']},
        'goal':{'type':'string','enum':list(GOALS)},
        'family':{'type':'string','enum':list(FAMILIES)},
        'metrics':{'type':'array','items':slot},
        'grouping':slot,
        'conditions':{'type':'array','items':slot},
        'period':slot,
        'scope':slot,
        'missing_information':{'type':'array','items':{'type':'string'}},
        'contract':{'type':'object','additionalProperties':False,
                    'properties':contract_props,'required':list(contract_props)},
    }
    return {'type':'object','additionalProperties':False,'properties':props,'required':list(props)}

def validate(value, question):
    if not isinstance(value,dict) or set(value)!=set(schema()['properties']):
        raise ValueError('Semantic intent fields do not match the contract.')
    for key, values in [('goal',GOALS),('family',FAMILIES),
                        ('relation',('new','continue','refine','answer_clarification'))]:
        if value[key] not in values: raise ValueError('Invalid semantic '+key)
    slots=[]
    for key in ('metrics','conditions'):
        if not isinstance(value[key],list): raise ValueError('Invalid semantic slots.')
        slots.extend(value[key])
    slots.extend(value[key] for key in ('grouping','period','scope'))
    for slot in slots:
        if not isinstance(slot,dict) or set(slot)!={'meaning','source_quote'}:
            raise ValueError('Invalid semantic slot.')
        if not all(isinstance(v,str) for v in slot.values()):
            raise ValueError('Semantic slots must contain text.')
        if slot['source_quote'] and slot['source_quote'] not in question:
            raise ValueError('Semantic source quote is not grounded in the question.')
    if not isinstance(value['missing_information'],list) or not all(
            isinstance(v,str) for v in value['missing_information']):
        raise ValueError('Invalid missing information.')
    validate_contract(value['contract'])
    return copy.deepcopy(value)

def validate_contract(contract, integrated=False):
    """Local validation shared by legacy and single-call planners.

    A provider's strict JSON schema is useful but never our only type boundary.
    """
    allowed=set(schema()['properties']['contract']['properties'])
    if integrated:allowed.add('aggregation')
    if not isinstance(contract,dict) or set(contract)!=allowed:
        raise ValueError('Invalid semantic contract.')
    if contract['dimension'] not in (*DIMENSIONS,None):raise ValueError('Invalid semantic dimension.')
    for key,allowed in [('metrics',METRICS),('conditions',CONDITIONS)]:
        if not isinstance(contract[key],list) or any(x not in allowed for x in contract[key]):
            raise ValueError('Invalid semantic '+key)
    threshold=contract['margin_threshold']
    if threshold is not None and (type(threshold) not in (int,float) or not 0<=threshold<=100):
        raise ValueError('Invalid semantic margin threshold.')
    if contract['direction'] not in ('asc','desc',None):raise ValueError('Invalid semantic direction.')
    limit=contract['limit']
    if limit is not None and (type(limit) is not int or not 1<=limit<=50):
        raise ValueError('Display count must be 1..50, not a financial result.')
    if contract['scope_mode'] not in ('all_entities','filtered','inherit','unresolved'):
        raise ValueError('Invalid semantic scope.')
    if integrated and contract['aggregation'] not in ('sum','count','mean','ratio','ranking','comparison',
            'diagnostic','association','scenario','quality','unknown'):
        raise ValueError('Invalid semantic aggregation.')
    return copy.deepcopy(contract)

def extract(agent, question, turns, caller):
    # Scope the cache to this exact conversation as well as the current message.
    import json
    key=json.dumps([question,turns],ensure_ascii=False,sort_keys=True)
    cached=getattr(agent,'_semantic_intent_cache',None)
    if cached and cached[0]==key: return copy.deepcopy(cached[1])
    result=validate(caller(agent,INSTRUCTIONS,{
        'current_message':question,'conversation':turns[-16:]},schema(),
        'financial_request_meaning',tokens=2200),question)
    agent._semantic_intent_cache=(key,result)
    return copy.deepcopy(result)
