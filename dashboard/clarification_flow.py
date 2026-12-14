"""Keep an unfinished request only across explicit, short clarification replies.
Stores intent and constraints, never financial results. New questions stay independent.
"""
import re
from financial_request import normalized,explicit_ids

MONTHS=('ژانویه','فوریه','مارس','آوریل','مه','ژوئن','جولای','اوت','سپتامبر','اکتبر','نوامبر','دسامبر','فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند')

def total_metrics(question):
    """Ungrouped aggregate intent; a total must not become a list of entities."""
    t=normalized(question)
    if any(w in t for w in ('تفکیک','هر ','بیشترین','کمترین','کدام','چرا','درصد','حاشیه','اگر','تغییر','رابطه','مقایسه','سفارش','تخفیف')):return []
    if len(set(re.findall(r'\b[12]\d{3}\b',t)))>1:return []
    metrics=[metric for word,metric in [('سود','profit'),('فروش','net_revenue'),('بازپرداخت','refund')] if word in t]
    if not metrics:return []
    if any(w in t for w in ('مجموع','جمع کل','کل سود','کل فروش')) or ('چقدر' in t and len(t.split())<=12):return metrics
    return []

def full_period(question):
    t=normalized(question)
    if re.search(r'\b[12]\d{3}\b',t) or re.search(r'(?:\d+|یک|دو|سه|چهار|شش)\s*ماه',t):return False
    return any(w in t for w in ('کل دوره','تمام دوره','کل دیتاست','تمام دیتاست','همه داده','کل بازه','برحسب دیتاست','بر حسب دیتاست','براساس دیتاست','بر اساس دیتاست'))

def pending(history):
    for message in reversed(history or []):
        if message.get('role')=='user':continue
        report=message.get('report',{})
        if not report:return None
        if report.get('status')!='needs_clarification':return None
        return report.get('pending_clarification') or ({'original_question':report['question'],'clarification':report['answer']} if report.get('question') and report.get('answer') else None)
    return None

def short_reply(question,state):
    t=normalized(question)
    if not state or len(t)>240:return False
    if any(w in t for w in ('سوال جدید','سؤال جدید','بی خیال','بیخیال','لغو','فراموش کن')):return False
    # A new analytic question is not an answer to the unfinished one.
    if any(w in t for w in ('کدام','چه کالا','چه مشتری','چه استان','چرا','چقدر','چند درصد','نشان بده','محاسبه کن','بیشترین','کمترین')):return False
    if state.get('options'):
        from loss_summary import loss_basis
        if loss_basis(t):return True
    if any(w in t for w in ('فروش','سود')) and t not in ('سود مشارکتی','همان سود مشارکتی'):return False
    if re.search(r'\d{4}[-/]|\d{4}',t) or any(re.search(r'\b'+m+r'\b',t) for m in MONTHS):return True
    if explicit_ids(t,'(?:کالا|محصول)(?:ی)?') or explicit_ids(t,'دسته'):return True
    if re.fullmatch(r'(?:کد\s*)?\d{1,7}[ .؟?]*',t):return True
    if t in ('نسبی','به صورت نسبی'):return True
    return any(w in t for w in ('واحد درصد','درصد نسبی','کاهش نسبی','دیتاست','داده','فایل','منتهی به امروز','کل دوره','تمام دوره','کل بازه','کل فروشگاه','شمسی','میلادی','سود مشارکتی','اولی','دومی'))

def resolve(question,history):
    state=pending(history)
    t0=normalized(question)
    # Explicit scope/calendar refinements may repair the immediately preceding answer.
    # Never adopt its (possibly wrong) output grouping or financial numbers.
    refinement=not any(w in t0 for w in ('فروش','سود','چرا','کدام','سوال جدید','سؤال جدید')) and any(w in t0 for w in ('شمسی','میلادی','دیتاست','کل دوره'))
    if state is None and refinement:
        for message in reversed(history or []):
            if message.get('role')=='user':continue
            report=message.get('report',{})
            original=report.get('resolved_question') or report.get('question','')
            if report.get('status')=='answered' and total_metrics(original):state={'original_question':original,'clarification':''}
            break
    if not short_reply(question,state):return question,False
    reply=question.strip();t=normalized(reply);asked=normalized(state['clarification'])
    if state.get('options'):
        index=0 if 'اولی' in t else 1 if 'دومی' in t else None
        if index is not None:
            reply=state['options'][index]['text']+' '+reply.replace('اولی','').replace('دومی','')
    code=re.fullmatch(r'(?:کد\s*)?(\d{1,7})[ .؟?]*',t)
    if code and ('کد' in asked or 'کالا' in asked):reply='کالای '+code[1]
    if ('اولی' in t or 'دومی' in t) and 'ماه' in asked and 'دیتاست' in asked and 'امروز' in asked:
        reply='آخرین ماه های کامل موجود در دیتاست' if 'اولی' in t else 'ماه های کامل منتهی به امروز'
    return state['original_question']+'\nتکمیل درخواست: '+reply,True

def preflight(question,history=None):
    """Clarify essential missing scenario parameters before spending model credits."""
    from financial_assistant import clarify
    t=normalized(question)
    from loss_summary import clarify_loss
    loss=clarify_loss(question,history)
    if loss is not None:return loss
    if not any(w in t for w in ('فروش','سود','بازپرداخت','هزینه','تخفیف','مشتری','کالا','محصول','ضرر','زیان')) and any(w in t for w in ('دیتاست','شمسی','میلادی')):
        return clarify(question,'کدام گزارش را می‌خواهید بر اساس دیتاست و با تاریخ شمسی نمایش بدهم؟ مثلاً مجموع سود یا مجموع فروش.')
    if total_metrics(question):
        from conversation_memory import is_followup,read_memory
        anchored=full_period(question) or re.search(r'\b[12]\d{3}\b|\d{4}[-/]|ماه|سال|امروز|دیروز',t) or any(re.search(r'\b'+m+r'\b',t) for m in MONTHS)
        inherited=is_followup(question) and read_memory(history)
        if not anchored and not inherited:
            return clarify(question,'مجموع را برای چه بازه‌ای می‌خواهید؟ کل دورهٔ داده، یک سال مشخص یا چند ماه خاص؟ پیش‌فرض دامنه کل فروشگاه است؛ اگر کالا، دسته یا استان خاصی مدنظر است مشخص کنید.')
    if 'چرا' in t and 'سود' in t and any(w in t for w in ('کاهش','کم شده','افت')) and not (re.search(r'\d{4}[-/]|ماه|سال|دوره',t) or any(re.search(r'\b'+m+r'\b',t) for m in MONTHS)):
        return clarify(question,'برای بررسی تغییر سود، کدام دو دوره را مقایسه کنم؟ مثلاً اکتبر۲۰۲۵ و نوامبر۲۰۲۵. ابتدا بررسی می‌کنم که آیا واقعاً سود کاهش یافته است.')
    scenario='اگر' in t and any(w in t for w in ('کاهش','کم شود','کمتر','برسد','افزایش'))
    single_product=bool(re.search(r'(?:یک|این|همین)\s*(?:کالا|محصول)|(?:کالا|محصول)(?:ی)?\s*(?:به|را|10|5|15)',t))
    if scenario and single_product and not explicit_ids(t,'(?:کالا|محصول)(?:ی)?'):
        return clarify(question,'این سناریو را برای کدام کالا حساب کنم؟ کد کالا را بفرستید.')
    if scenario and 'تخفیف' in t and any(w in t for w in ('کاهش','کم شود','کمتر')) and 'واحد درصد' not in t and not any(w in t for w in ('نسبی','به نسبت')):
        return clarify(question,'منظور کاهش نسبی نرخ تخفیف است یا کاهش به میزان واحد درصد؟ مثلاً نرخ۲۰٪ با کاهش۵٪ نسبی به۱۹٪، و با کاهش۵واحد درصد به۱۵٪ می‌رسد.')
    return None

def attach(report,effective_question,current_question,resolved):
    # The UI must always bind the report to this submission, not the original turn.
    report['question']=current_question
    if resolved:report['resolved_question']=effective_question;report['clarification_resolved']=True
    if report.get('status')=='needs_clarification':
        report['pending_clarification']={'original_question':effective_question,'clarification':report['answer'],'options':report.get('clarification_options',[])}
    return report
