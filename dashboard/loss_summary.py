"""Distinguish negative-order loss, net contribution result and profit decline."""
import re
from financial_request import normalized,FinancialRequest

def loss_amount_intent(question):
    t=normalized(question)
    return any(w in t for w in ('ضرر','زیان')) and any(w in t for w in ('چقدر','مجموع','جمع زیان','کل ضرر','کل زیان')) and not any(w in t for w in ('کدام','بیشترین','کمترین','چرا','درصد','اگر','سهم','چند سفارش','تعداد'))

def loss_basis(question):
    t=normalized(question);c=t.replace(' ','')
    if any(w in c for w in ('سفارشهایزیانده','سفارشزیانده','زیانسفارش','ضررسفارش')):return 'negative_orders'
    if any(w in c for w in ('زیانخالصکل','سودوزیانخالص','سود/زیانخالص','خالصکلفروشگاه','نتیجهخالص')):return 'net_store'
    if any(w in t for w in ('افت سود','کاهش سود')):return 'profit_decline'
    return None

def clarify_loss(question,history):
    if not loss_amount_intent(question):return None
    from financial_assistant import clarify
    from clarification_flow import full_period
    from conversation_memory import read_memory,is_followup
    basis=loss_basis(question);t=normalized(question)
    if basis is None:
        r=clarify(question,'منظورتان جمع مبلغ زیان سفارش‌های زیان‌ده است یا سود و زیان خالصِ مشارکتی کل فروشگاه؟ بازه را هم مشخص کنید؛ مثلاً کل دورهٔ دیتاست.')
        r['clarification_options']=[{'id':'negative_orders','text':'جمع مبلغ زیان سفارش های زیان ده'},{'id':'net_store','text':'سود و زیان خالص مشارکتی کل فروشگاه'}]
        return r
    if basis=='profit_decline':
        if not re.search(r'\d{4}[-/]|ماه|سال|دوره',t):return clarify(question,'منظورتان کاهش سود است؛ کدام دو دوره را مقایسه کنم؟ کاهش سود لزوماً به معنی زیان نیست.')
        return None
    anchored=full_period(question) or re.search(r'\b[12]\d{3}\b|ماه|سال|امروز|دیروز',t)
    if not anchored and not (is_followup(question) and read_memory(history)):
        return clarify(question,'این مبلغ را برای چه بازه‌ای حساب کنم؟ کل دورهٔ دیتاست، یک سال مشخص یا چند ماه خاص؟')
    return None

def run_loss_total(question,history,assistant):
    from clarification_flow import full_period
    if not loss_amount_intent(question) or not full_period(question):return None
    basis=loss_basis(question)
    if basis not in ('negative_orders','net_store'):return None
    from population_request import population_filters
    from financial_assistant import clarify
    t=normalized(question)
    if any(w in t for w in ('کالا','محصول','دسته','برند','تأمین')):return clarify(question,'برای جمع زیان سفارش‌ها باید تمام اقلام هر سفارش بررسی شوند؛ این مسیر فیلتر کالا یا دسته ندارد. کل فروشگاه یا استان/مشتری مدنظر را مشخص کنید.')
    filters=population_filters(t)
    if filters is None:return clarify(question,'کد واقعی استان، شهر یا مشتری را مشخص کنید؛ نام مکان در داده موجود نیست.')
    q=FinancialRequest(comparison_calendar='jalali' if 'شمسی' in t else 'gregorian',**filters).checked()
    from extended_analytics import run_extended
    report=run_extended(assistant,'profit_loss_offset',q,{'percent':None,'target_margin':None,'years':[]},question)
    v=report['evidence'][0]['result']['summary'];loss=v['negative_order_loss'];net=v['net_profit']
    if basis=='negative_orders':
        text='مجموع مبلغ زیان سفارش‌های زیان‌ده **'+f'{loss:,}'+' واحد** است. ابتدا سود تمام اقلام هر سفارش جمع شده و سپس فقط مبلغ سفارش‌های دارای سود منفی جمع شده است.'
        text+='\n\nاین عدد با زیان خالص کل فروشگاه فرق دارد؛ سود مشارکتی خالص همین دامنه **'+f'{net:,}'+' واحد** است.'
    else:
        text=('در این دامنه فروشگاه زیان مشارکتی خالص ندارد؛ سود مشارکتی آن **'+f'{net:,}'+' واحد** است.' if net>=0 else 'زیان مشارکتی خالص این دامنه **'+f'{-net:,}'+' واحد** است.')
        text+='\n\nجمع مبلغ زیان سفارش‌های زیان‌ده، جداگانه **'+f'{loss:,}'+' واحد** است؛ سود سفارش‌های مثبت آن را جبران کرده است.' if net>=0 else '\n\nاین نتیجه پس از جمع سود و زیان همهٔ سفارش‌هاست.'
    start,end=[str(assistant.finance.manifest[k])[:10] for k in ('date_min','date_max')];calendar='میلادی'
    if 'شمسی' in t:
        import pandas as pd
        from calendar_utils import to_jalali
        start,end=[to_jalali(pd.Timestamp(d).date()) for d in (start,end)];calendar='شمسی'
    report['answer']=text+'\n\nبازه: '+start+' تا '+end+' '+calendar+'؛ مبلغ‌ها به واحد. سود خالص پس از مالیات و هزینهٔ ثابت در این داده قابل محاسبه نیست.'
    report['loss_basis']=basis
    from conversation_memory import remember
    return remember(report)
