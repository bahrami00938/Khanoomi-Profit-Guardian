"""Optional existing LLM narrator over verified calculator facts, never arithmetic."""
import hashlib,json,math
from leakage_engine import recommendations,profit_bridge

def evidence_report(report,previous=None):
    t=report['totals'];f=report['filters']
    if any(report['checks'].values()) or t['profit_residual'] or t['revenue_residual']:raise ValueError('شواهد مالی معتبر نیستند.')
    labels={'loss_orders':'تعداد سفارش زیان‌ده','loss_amount':'زیان ثبت‌شده','discount_amount':'تخفیف اعطاشده','shipping_cost':'هزینه ارسال','shipping_gap':'کسری پوشش ارسال','return_pressure':'فشار خالص مرجوعی','target_opportunity':'افزایش فرضی سود تا هدف','profit':'سود مشارکتی','net_revenue':'فروش خالص'}
    facts=[{'شاخص':label,'مقدار':t[key]} for key,label in labels.items()]
    facts.append({'هدف حاشیه سود درصد':f['target']})
    for row in report['products'].sort_values('target_gap',ascending=False).head(8).itertuples():
        facts.append({'کالا':int(row.product_id),'سود مشارکتی':int(row.profit),'شکاف تا هدف':int(row.target_gap),'حاشیه سود درصد':row.margin_percent if math.isfinite(row.margin_percent) else None,'تخفیف وزنی درصد':row.discount_percent if math.isfinite(row.discount_percent) else None})
    for row in report['orders'].loc[report['orders'].profit.lt(0)].nsmallest(5,'profit').itertuples():facts.append({'سفارش':int(row.order_id),'زیان ثبت‌شده':int(-row.profit)})
    if previous:
        facts.extend([{'شاخص':'تغییر سود','مقدار':t['profit']-previous['totals']['profit']},{'شاخص':'تغییر فروش','مقدار':t['net_revenue']-previous['totals']['net_revenue']}])
        facts.extend({'عامل':row.factor,'اثر بر تغییر سود':int(row.effect)} for row in profit_bridge(t,previous['totals']).itertuples())
    actions=recommendations(report,previous)
    note='سود مشارکتی با سود خالص شرکت فرق دارد. فرصت، سناریوی کاهش هزینه با فروش خالص و تعداد و مرجوعی ثابت است، نه پول قابل‌بازیابی؛ با زیان، تخفیف یا ارسال جمع نمی‌شود. مغایرت داخلی یافت نشد؛ نشت وجه بدون اسناد پرداخت قابل تأیید نیست. علت مرجوعی و هزینهٔ مستقل حمل برگشت نامعلوم‌اند. مبالغ اسمی و مقایسه بدون کنترل تورم و فصل است. '
    note+=' دامنه، سهم منتخب سفارش است؛ ارسال با سهم هزینهٔ عملیاتی تسهیم شده. ' if report['partial'] else ' دامنه تمام اقلام سفارش‌هاست. '
    note+=json.dumps(actions,ensure_ascii=False)
    prior=previous['totals'] if previous else None
    run_id=hashlib.sha256(json.dumps([f,t,prior],sort_keys=True,default=str).encode()).hexdigest()
    return dict(answer=note,request_plan={'operation':'leakage_workbench','dimension':'store','start_date':f['start'],'end_date':f['end'],'comparison_calendar':'jalali','category_ids':f['categories'],'product_ids':f['products']},verified_facts=facts,evidence=[{'run_id':run_id,'tool':'leakage_workbench_v1','result':{'totals':t,'filters':f,'comparison_totals':prior}}])

def explain(question,report,previous=None):
    from avalai_agent import local_settings
    from financial_assistant import FinancialAssistant
    from dialogue_agent import explain_evidence
    cfg=local_settings()
    if not cfg['api_key']:raise ValueError('کلید مدل تنظیم نشده؛ گزارش محاسباتی همچنان در دسترس است.')
    agent=FinancialAssistant(finance=object(),api_key=cfg['api_key'],model=cfg['model'],base_url=cfg['base_url'])
    agent.transport.set_queue_wait_budget(25)
    item={'resolved_question':question,'loss_basis':'negative_orders' if 'سفارش' in question else 'net_store','period':{'start':report['filters']['start'],'end':report['filters']['end']}}
    from uuid import uuid4
    import sqlite3
    request_id=str(uuid4());outcome='failed'
    try:
        answer=explain_evidence(agent,question,item,[evidence_report(report,previous)])
        outcome='answered'
        return dict(answer=answer,model_usage=agent.usage_meter.summary(),request_id=request_id)
    finally:
        if agent.usage_meter.calls:
            from usage_meter import ledger
            try:ledger.save(request_id,agent.usage_meter.summary(),outcome)
            except (OSError,sqlite3.Error):pass
