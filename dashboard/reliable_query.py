"""Conservative, fresh-query route for unambiguous bounded analytics.

No saved answers, no conversation carry-over, no model-generated arithmetic.
Unknown, temporal, causal, scenario, and follow-up requests go to dialogue.
"""
import re
import time
from dataclasses import replace
from financial_request import normalized,parse_clear_request

def clear_plan(question):
    from clarification_flow import full_period,total_metrics,MONTHS
    text=normalized(question)
    from analysis_contract import needs_orchestration,requested_jobs
    if needs_orchestration(question) or requested_jobs(question)['discount_relation']:return None
    # A report parser can recognize the entity yet miss the requested order,
    # returning its first IDs instead of the bottom/top groups. Route richer
    # ordering language to semantic planning rather than accepting a partial parse.
    if re.search(r'رتبه\s*بندی|مرتب|از\s+(?:کم\s+به\s+زیاد|زیاد\s+به\s+کم)|(?:ابتدای|انتهای|صدر|ته|پایین)\s+(?:فهرست|جدول|لیست)',text):return None
    # Never erase a temporal modifier, relation, scenario, or genuine ambiguity.
    blocked=('پیشنهاد','اقدام','راهکار','اولویت','اصلاح','سیاست','چرا','علت','باعث','اگر','فرض','پیش بینی','رابطه','همبستگی','نسبت به سال','سال قبل',
        'آخر','اخیر','امروز','دیروز','امسال','پارسال','فصل','هفته','روزانه','سالانه','ماهانه سال',
        'همین','همان','قبلی','اون','اولی','دومی','این کالا','این دسته','زیان کل','ضرر','سود خالص',
        'میانگین','متوسط','تأثیر','اثر','پتانسیل','مقایسه','درصد سفارش','چن تا','چند تا','چند سفارش','مرجوع','بازپرداخت','کنسل')
    if any(word in text for word in blocked):return None
    if re.search(r'\b(?:فروش|سود|هزینه)(?:ش|شون|شان)\b',text):return None
    if re.search(r'\b(?:سال|روز)\b|\b[12]\d{3}\b|\d{4}[-/]|\d+\s*ماهه?\b',text):return None
    if any(re.search(r'\b'+re.escape(word)+r'\b',text) for word in MONTHS):return None
    # Multiple requested metrics are not a single-measure report. A typed
    # sales/profit condition is supported separately by the existing parser.
    if len(total_metrics(text))>1:return None
    if not any(word in text for word in ('فروش','خرید','سود','حاشیه','زیان','تخفیف','سفارش')):return None
    try:plan=parse_clear_request(question)
    except (ValueError,TypeError):return None
    if plan is None or plan.operation not in ('report','rank'):return None
    if plan.dimension=='store' and not full_period(question):
        # A self-contained aggregate without a period uses the documented full
        # dataset default; a short contextual metric fragment is not promoted.
        explicit_total=bool(re.search(r'\b(?:مجموع|جمع|کل)\b',text))
        if not (explicit_total and total_metrics(text)):return None
    if plan.dimension=='order' and plan.metric in ('order_count','customer_count'):return None
    # Extra measurements must not be silently reduced to one metric.
    sales=any(word in text for word in ('فروش','خرید'))
    profit='سود' in text or 'حاشیه' in text
    if sales and profit and not plan.conditions:return None
    if 'تخفیف' in text and profit and not plan.conditions:return None
    if 'تخفیف' in text and sales and not plan.conditions:return None
    if re.search(r'\b(?:چند|چن)\b',text) and not (plan.metric=='margin_percent' and plan.dimension=='store'):return None
    if plan.start_date or plan.end_date or plan.reference_date:return None
    calendar='gregorian' if 'میلادی' in text else 'jalali'
    # Explicit rank counts stay intact; a report lists all matching groups.
    if 'sales_up_profit_down' in plan.conditions:plan=replace(plan,operation='report',limit=50)
    return replace(plan,comparison_calendar='gregorian' if plan.dimension=='month' else calendar,display_calendar=calendar).checked()

def run_clear_query(assistant,question):
    if not hasattr(assistant,'finance'):return None
    plan=clear_plan(question)
    if plan is None:return None
    from conversation_memory import remember
    from clarification_flow import full_period
    start,end=[str(assistant.finance.manifest[k])[:10] for k in ('date_min','date_max')]
    plan=replace(plan,start_date=start,end_date=end)
    # The plan is the parser's own result, with only coverage/calendar compiled
    # above. Re-parsing here would compare its null dates to these valid bounds.
    # Calculator checks and result/evidence verification still execute normally.
    started_at=time.perf_counter()
    report=assistant.execute_request(plan,question,'rules',validate_alignment=False)
    if report['status']!='answered':return None
    from execution_contract import checked_tool_report,trace_step,attach_authority
    checked_tool_report(report)
    period=dict(basis='full_dataset' if full_period(question) else 'default_full_dataset',
        calendar=plan.display_calendar,count=None,years=[],start_date=None,end_date=None,
        source_quote=question if full_period(question) else '')
    state=dict(version='bounded_query_first_v2',resolved_question=question,relation='new',
        answer_kind='scalar' if plan.dimension=='store' else 'ranking' if plan.operation=='rank' else 'breakdown',
        missing_fields=[],loss_basis='not_applicable',period=period,
        period_scope=dict(start_date=start,end_date=end),status='ready',clarification=None,source_questions=[question],entities=[])
    report.update(agent_mode='bounded_query_first_v2',dialogue_state=state,narrative_status='verified_tool_answer',
        execution_trace=[trace_step(0,'query',report,started_at)],
        notice='این سؤال روشن با قرارداد محدود تفسیر و روی داده محاسبه شد؛ درخواست مدل و مصرف اعتبار نداشت.')
    return remember(attach_authority(report,'deterministic_clear_query'))
