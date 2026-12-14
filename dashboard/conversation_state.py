"""Task-scoped conversation state derived from executed reports, not answer prose."""
import copy
from uuid import uuid4

def reference_request(report):
    p=report.get('request_plan')
    if p:return p
    return report.get('context_state',{}).get('analysis_reference',{}).get('request')

def latest_context(history):
    for m in reversed(history or []):
        if m.get('role')!='assistant' or not m.get('report'):continue
        r=m['report']
        if r.get('context_state'):return copy.deepcopy(r['context_state'])
        if r.get('status')=='answered':
            from profit_followup import comparison_context
            return dict(task_id=uuid4().hex,relation='new',source_questions=[r.get('question','')],analysis_reference=dict(origin='executed_tool',request=r.get('request_plan') or {},comparison=comparison_context(r),run_ids=r.get('evidence_run_ids',[])))
        return {}
    return {}

def planning_context(history):
    """Only the active task, with executed provenance separated from pending input.

    Prior unrelated tasks and their narrative answers are not model instructions.
    Keep small result identities for references such as 'the first of those'.
    """
    latest=next((m['report'] for m in reversed(history or [])
                 if m.get('role')=='assistant' and m.get('report')),None)
    if not latest:return {}
    context=latest_context(history)
    result={'task_id':context.get('task_id'),'status':latest.get('status'),
        'source_questions':list(context.get('source_questions') or [latest.get('question','')])[-6:],
        'pending_fields':list(context.get('pending_fields',[])),
        'cleared_scope_fields':list(context.get('cleared_scope_fields',[])),
        'analysis_reference':copy.deepcopy(context.get('analysis_reference',{})),
        'last_interpretation':copy.deepcopy(latest.get('dialogue_state',{}))}
    # A rejected plan is not a calculated result, but the original user's input
    # is still authoritative. Do not lose explicit IDs after a failed attempt.
    original=latest.get('question','')
    if original and original not in result['source_questions']:
        result['source_questions']=(result['source_questions']+[original])[-6:]
    from financial_request import explicit_ids,normalized
    from context_transitions import FIELDS
    pending={}
    for source in result['source_questions']:
        for field in ('product_ids','category_ids','province_ids','city_ids',
                      'customer_ids','brand_ids','supplier_ids','campaign_ids'):
            values=list(dict.fromkeys(v for word in FIELDS[field] for v in explicit_ids(normalized(source),word)))
            if values:pending[field]=values
    result['pending_inputs']={'origin':'original_user_input_not_calculated',
                              'entity_filters':pending}
    if latest.get('status')=='needs_clarification':
        result['pending_question']=latest.get('answer','')[:800]
    if latest.get('status')=='answered':
        result['executed_plan']=copy.deepcopy(latest.get('execution_plan'))
        result['result_identities']=[]
        for evidence in latest.get('evidence',[]):
            data=evidence.get('result',{})
            for row in data.get('rows',[])[:5]:
                result['result_identities'].append({k:copy.deepcopy(row[k]) for k in
                    ('key','group_values','previous_month','profit_change','sales_change') if k in row})
        from profit_followup import comparison_context
        result['executed_comparison']=comparison_context(latest)
    return result

def finalize_report(report,question,history):
    state=report.get('dialogue_state') or report.get('invalid_interpretation') or {}
    relation=state.get('relation') or ('continue' if report.get('memory_used') else 'new')
    previous=latest_context(history) if relation!='new' else {}
    task_id=previous.get('task_id') or uuid4().hex
    if report.get('status')=='answered':
        from profit_followup import comparison_context
        reference=dict(origin='executed_tool',request=copy.deepcopy(report.get('request_plan') or {}),comparison=comparison_context(report),run_ids=list(report.get('evidence_run_ids',[])))
    else:reference=previous.get('analysis_reference',{})
    sources=((previous.get('source_questions',[]) if relation!='new' else [])+[question])[-8:]
    result=copy.deepcopy(report)
    result['context_state']=dict(version='task_context_v1',task_id=task_id,relation=relation,source_questions=sources,analysis_reference=reference,pending_fields=list(state.get('missing_fields',[])),status=report.get('status'))
    result['context_state']['cleared_scope_fields']=list(state.get('cleared_scope_fields',
        previous.get('cleared_scope_fields',[]) if relation!='new' else []))
    result['request_understanding']=dict(relation=relation,answer_kind=state.get('answer_kind'),metric=(report.get('request_plan') or {}).get('metric'),scope=copy.deepcopy(report.get('request_plan') or {}),missing_fields=list(state.get('missing_fields',[])),validation='executed' if report.get('status')=='answered' else 'pending_or_failed')
    return result

def normalize_comparison_period(item,question,latest):
    """Use a verified pair only when no new temporal slot was supplied."""
    import re
    from financial_request import normalized
    from profit_followup import comparison_context
    from clarification_flow import MONTHS
    if item.get('relation')=='new' or item.get('answer_kind')!='diagnostic':return False
    if set(item.get('missing_fields',[]))-{'period','comparison_periods'}:return False
    text=normalized(question)
    if re.search(r'\d|سال قبل|سال گذشته|پارسال|امسال|ماه قبل|ماه گذشته|اخیر|آخرین|بعدی',text):return False
    if any(re.search(r'\b'+re.escape(name)+r'\b',text) for name in MONTHS):return False
    ref=comparison_context(latest or {})
    if not ref or len(ref.get('pairs',[]))!=1:return False
    item['period'].update(basis='inherit_comparison',count=None,years=[],
                          start_date=None,end_date=None,source_quote='')
    item['missing_fields']=[x for x in item['missing_fields'] if x not in ('period','comparison_periods')]
    return True


def compile_known_comparison(item,plan,latest,question=None):
    """Compile an already-model-classified diagnostic continuation, never classify text."""
    from profit_followup import comparison_context
    from financial_request import FinancialRequest
    if item['relation']=='new' or item['answer_kind']!='diagnostic':return
    import re
    from financial_request import normalized
    # A model's invented date is not a new user-supplied time boundary.
    no_new_period=question is not None and not re.search(r'\d|سال قبل|سال گذشته|پارسال|امسال|ماه قبل|ماه گذشته|اخیر|آخرین|بعدی',normalized(question))
    if no_new_period:
        from clarification_flow import MONTHS
        no_new_period=not any(re.search(r'\b'+re.escape(name)+r'\b',normalized(question)) for name in MONTHS)
    if item['period']['basis'] not in ('inherit','inherit_comparison','unspecified','default_full_dataset') and not no_new_period:return
    if not set(item['missing_fields'])<=set(('period','comparison_periods')):return
    if plan['status'] not in ('ready','clarify'):return
    if item['loss_basis'] not in ('profit_decline','not_applicable'):return
    ref=comparison_context(latest or {})
    if not ref or len(ref['pairs'])!=1:return
    prior=ref['scope'];supported=('category_ids','product_ids')
    unsupported=('province_ids','city_ids','customer_ids','brand_ids','supplier_ids','campaign_ids','genders','age_min','age_max','discount_min','discount_max')
    if any(prior.get(k) not in (None,[]) for k in unsupported):return
    if len(prior.get('category_ids',[]))>1:return
    if plan['status']=='ready':
        if not plan['steps']:return
        for step in plan['steps']:
            request=step['request']
            if step['tool']!='query' or request['operation'] not in ('report','explain_change') or request['metric'] not in ('profit','net_revenue'):return
            if set(request['conditions'])-{'sales_up_profit_down'}:return
            if request['discount_analysis'] or request.get('secondary_dimension'):return
            for key in ('category_ids','product_ids'):
                if request[key] and request[key]!=prior.get(key,[]):return
            if any(request.get(k) not in (None,[]) for k in unsupported):return
            for key,value in ref['pairs'][0].items():
                if request.get(key) not in (None,value) and not no_new_period:return
    p=FinancialRequest(operation='explain_change',dimension='product' if prior.get('product_ids') else 'category' if prior.get('category_ids') else 'store',metric='profit',category_ids=prior.get('category_ids',[]),product_ids=prior.get('product_ids',[])).as_dict()
    plan.update(status='ready',clarification='',use_previous=False,steps=[dict(tool='query',request=p,years=[],percent=None,target_margin=None,bind_from=None,bind_entity='none')])
    item['period'].update(basis='inherit_comparison',count=None,years=[],source_quote='',start_date=None,end_date=None)
    item['missing_fields']=[]
    return True
