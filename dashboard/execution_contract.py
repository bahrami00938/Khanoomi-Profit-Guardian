"""Execution boundary shared by dialogue and deterministic analytics.

This module validates Python tool reports; it never calculates financial values,
calls a model, changes source data, or approves an operational action.
"""
import copy
import time

PERMISSIONS={'read_financial_data':True,'write_financial_data':False,'make_payment':False,
    'execute_campaign':False,'generate_or_execute_arbitrary_code':False,
    'review_tracking':'human_ui_only','financial_action':'not_exposed'}

def checked_tool_report(report):
    if not isinstance(report,dict):raise ValueError('ابزار گزارش معتبر برنگرداند.')
    if report.get('status')!='answered':return report
    evidence=report.get('evidence')
    if not isinstance(evidence,list) or not evidence:raise ValueError('پاسخ عددی بدون شاهد ابزار قابل ارائه نیست.')
    identifiers=[]
    for item in evidence:
        if not isinstance(item,dict) or not isinstance(item.get('run_id'),str) or not item['run_id']:
            raise ValueError('شناسهٔ اجرای شاهد موجود نیست.')
        if not isinstance(item.get('tool'),str) or not isinstance(item.get('result'),dict):
            raise ValueError('منبع یا نتیجهٔ شاهد ابزار نامعتبر است.')
        identifiers.append(item['run_id'])
    if len(set(identifiers))!=len(identifiers) or report.get('evidence_run_ids')!=identifiers:
        raise ValueError('شناسه‌های شواهد با اجرای ابزار تطبیق ندارند.')
    return report

def trace_step(index,tool,report,started_at):
    evidence=report.get('evidence',[])
    return dict(step=index,tool=tool,status=report.get('status'),
        duration_ms=round((time.perf_counter()-started_at)*1000),
        evidence_run_ids=list(report.get('evidence_run_ids',[])),
        calculation_ids=[item['calculation_id'] for item in evidence if item.get('calculation_id')],
        effective_filters=[copy.deepcopy(item['filters']) for item in evidence if item.get('filters') is not None])

def attach_authority(report,route):
    report['execution_authority']={'route':route,'financial_calculator':'Python',
        'llm_may_supply_financial_values':False,'permissions':copy.deepcopy(PERMISSIONS)}
    return report
