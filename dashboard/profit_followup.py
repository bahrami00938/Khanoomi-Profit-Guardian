"""Resolve short causal follow-ups from executed monthly comparison evidence."""
import re,time
from financial_request import FinancialRequest,normalized

def is_causal_followup(question):
    text=normalized(question)
    # Normalize grammatical connectors, not financial intent or new entities.
    text=re.sub(r'\bاینکه\b','این که',text)
    text=re.sub(r'\bابن(?=\s+(?:دوره|ماه|مقایسه)\b)','این',text)
    # Deictic period references reuse the selected evidence; an explicit new
    # month/year or relative shift remains outside this bounded resolver.
    text=re.sub(r'(?:در\s+)?(?:همان|همون|همین|این|آن|اون)\s+(?:ماه(?:\s+ها(?:یی|ی)?)?|دوره|مقایسه)(?:\s+ها)?\b','این',text)
    text=re.sub(r'[^\w\s]',' ',text)
    words=text.split()
    if not words or len(words)>28 or re.search(r'\d',text):return False
    marker=re.search(r'چرا|علت|علل|دلیل|دلایل|چطور|از چی|(?:چی|چه چیزی|چه عواملی) باعث',text)
    if not marker:return False
    allowed=set('چرا چراش چرایی علت علل علتی علتش دلیل دلیلش دلایل دلیلی چطور چگونه از چی چیه چیست چه چیزی باعث باعثش عواملی عوامل این اتفاق افتاده افتاد افتاده‌است شده شد شدن می شده‌است بوده بود هست است باشه باشد شده‌بود نتیجه موضوع ماجرا همین همون همان اون آن اینطوری اینجوری سود سودش فروش کمتر کمتره کم کاهش افت کرده داشت داشته داشته‌اند داشته‌است بیشتر زیاد بوده‌اند بوده‌است را رو پس خب اوکی لطفا لطفاً بگو توضیح بدی بده میشه بررسی کنی میتونی تونی پیدا واقعا واقعاً به خاطر ناشی شمسی میلادی و ولی اما با وجود که بوده'.replace('\u200c',' ').split())
    # Possessive suffixes preserve the same subject (دلایلش، افتش، کاهشش).
    for word in words:
        if word in allowed:continue
        if not any(word.endswith(suffix) and word[:-len(suffix)] in allowed for suffix in ('شون','شو','ش')):return False
    if any(w in words for w in ('فروش','فروشش')) and not any(w in words for w in ('سود','سودش')):return False
    if re.search(r'سود(?:ش)?\s+(?:بیشتر|زیاد)',text):return False
    return True

def comparison_context(report):
    p=report.get('request_plan') or {}
    if report.get('status')!='answered':
        state=report.get('context_state',{})
        reference=state.get('analysis_reference',{})
        if state.get('relation')!='new' and reference.get('origin')=='executed_tool' and reference.get('run_ids'):return reference.get('comparison')
        return None
    if p.get('operation')=='explain_change' and p.get('before_month') and p.get('after_month'):
        if report.get('comparison_context'):
            return report['comparison_context']
        negative=any(e.get('result',{}).get('changes',{}).get('profit',e.get('result',{}).get('profit_change',0))<0 for e in report.get('evidence',[]))
        if p.get('comparison_calendar')=='gregorian' and negative:
            return dict(pairs=[dict(before_month=p['before_month'],after_month=p['after_month'])],scope=p)
        return None
    if p.get('dimension')!='month' or 'sales_up_profit_down' not in p.get('conditions',[]):return None
    if p.get('comparison_calendar')!='gregorian':return None
    if any(p.get(k) for k in ('province_ids','city_ids','customer_ids','brand_ids','supplier_ids','campaign_ids','genders')) or p.get('age_min') is not None or p.get('age_max') is not None:return None
    rows=next((e['result'].get('rows',[]) for e in report.get('evidence',[]) if e.get('result',{}).get('conditions')==p['conditions']),[])
    pairs=[]
    for r in rows:
        after=r.get('group_values',{}).get('month',r.get('key'));before=r.get('previous_month')
        if not all(isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}',v) for v in (before,after)):return None
        pairs.append(dict(before_month=before,after_month=after))
    return dict(pairs=pairs,scope=p) if pairs else None

def run_profit_followup(assistant,question,history):
    text=normalized(question)
    if not is_causal_followup(question):return None
    previous=None
    for message in reversed(history or []):
        if message.get('role')!='assistant':continue
        r=message.get('report') or {}
        # A redundant clarification must not erase the still-active comparison.
        if r.get('status') in ('needs_clarification','planning_failed'):
            if r.get('question') and not is_causal_followup(r['question']):return None
            continue
        previous=r;break
    correction=None
    if previous and previous.get('status')=='answered':
        from financial_request import parse_clear_request
        from dataclasses import replace
        p=previous.get('request_plan') or {}
        original=previous.get('question','')
        source=parse_clear_request(original) if original else None
        if source is not None and source.dimension=='month' and 'sales_up_profit_down' in source.conditions and p.get('dimension')=='month' and p.get('operation') in ('report','rank') and 'sales_up_profit_down' not in p.get('conditions',[]):
            # Older reports could omit the profit condition. Re-run the source
            # request under its exact executed scope, never infer from old prose.
            if p.get('comparison_calendar')!='gregorian':return None
            repaired=replace(FinancialRequest(**p),conditions=list(source.conditions),operation='report',limit=50).checked()
            correction=assistant.execute_request(repaired,original,'repaired_previous_population_contract',validate_alignment=False)
            from execution_contract import checked_tool_report
            checked_tool_report(correction)
            if correction.get('status')!='answered':return None
            previous=correction
    context=comparison_context(previous or {})
    if not context or len(context['pairs'])>5:return None
    reports=[];traces=[]
    from execution_contract import checked_tool_report,attach_authority,trace_step
    for pair in context['pairs']:
        scope=context['scope']
        plan=FinancialRequest(operation='explain_change',dimension='product' if scope.get('product_ids') else 'category' if scope.get('category_ids') else 'store',metric='profit',category_ids=scope.get('category_ids',[]),product_ids=scope.get('product_ids',[]),comparison_calendar='gregorian',display_calendar='gregorian' if 'میلادی' in text else 'jalali' if 'شمسی' in text else scope.get('display_calendar','jalali'),**pair).checked()
        started=time.perf_counter()
        r=assistant.execute_request(plan,question,'resolved_comparison_followup',validate_alignment=False)
        checked_tool_report(r)
        if r['status']!='answered':return r
        reports.append(r);traces.append(trace_step(len(traces),'explain_change',r,started))
    report=dict(reports[0]);evidence=[e for r in reports for e in r['evidence']]
    report.update(question=question,answer='بررسی علت کاهش سود در همان مقایسهٔ قبلی:\n\n'+'\n\n'.join(r['answer'] for r in reports),evidence=evidence,evidence_run_ids=[e['run_id'] for e in evidence],verified_facts=[f for r in reports for f in r['verified_facts']],execution_trace=traces,memory_used=True,comparison_context=context,agent_mode='bounded_comparison_followup',narrative_status='verified_tool_answer',notice='دوره‌ها و فیلترها از نتیجهٔ محاسبه‌شدهٔ قبلی گرفته شدند؛ علت‌یابی با اجرای تازهٔ ابزار پایتون انجام شد، بدون درخواست مدل.')
    if correction:
        report['evidence']+=correction['evidence']
        report['evidence_run_ids']=[e['run_id'] for e in report['evidence']]
        report['context_repair']={'reason':'previous_profit_condition_missing','source_question':original,'run_ids':correction['evidence_run_ids']}
        report['answer']='در پاسخ قبلی، شرط کاهش سود کامل اعمال نشده بود؛ ابتدا همان پرسش را دوباره محاسبه کردم.\n\n'+report['answer']
    checked_tool_report(report)
    return attach_authority(report,'resolved_comparison_followup')


def run_comparison_with_causes(assistant,question):
    """Compose existing validated tools for a comparison plus explanation."""
    text=normalized(question)
    match=re.search(r'(?:همراه(?:\s+با)?|با)\s+(?:بیان\s+|توضیح\s+|ذکر\s+)?(?:علت|علل|دلیل|دلایل)(?:\s+کاهش\s+سود)?\s*[؟?.!]*$',text)
    if not match:return None
    base=text[:match.start()].rstrip(' ؟?.!،؛')
    from reliable_query import clear_plan,run_clear_query
    plan=clear_plan(base)
    if plan is None or plan.dimension!='month' or 'sales_up_profit_down' not in plan.conditions:return None
    initial=run_clear_query(assistant,base)
    if not initial or initial.get('status')!='answered':return None
    if not comparison_context(initial):
        initial.update(question=question)
        return initial
    result=run_profit_followup(assistant,'علت کاهش سود چی بوده',[{'role':'assistant','report':initial}])
    if result is None:return None
    result.update(question=question,answer=initial['answer']+'\n\n'+result['answer'],agent_mode='bounded_comparison_and_causes')
    return result
