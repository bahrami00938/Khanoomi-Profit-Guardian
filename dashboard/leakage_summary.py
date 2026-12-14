"""Loss concentration and human review priorities; no financial actions."""
import math
import re
from hashlib import sha256
from financial_request import FinancialRequest,normalized

def leakage_kind(question):
    t=normalized(question)
    if 'سهم' in t and 'زیان' in t and 'درصد' in t and 'سفارش' in t:return 'loss_concentration'
    if any(w in t for w in ('عامل','عوامل')) and any(w in t for w in ('کاهش سود','افت سود')) and not re.search(r'\d{4}[-/]\d{2}|ماه|سال|ژانویه|فوریه|مارس|آوریل|ژوئن|ژوئیه|اوت|سپتامبر|اکتبر|نوامبر|دسامبر|فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|بهمن|اسفند',t):return 'missing_change_period'
    if 'بررسی فوری' in t and any(w in t for w in ('سفارش','محصول','کالا')):return 'urgent_review'
    return None

def loss_concentration(frame,percent):
    if not 0<percent<=100:raise ValueError('درصد انتخاب باید بیشتر از صفر و حداکثر صد باشد.')
    expected=frame.revenue-frame.cogs-frame.operating_cost-frame.refund+frame.recovered_cost+frame.allocated_shipping_charge
    if not frame.profit.eq(expected).all():raise ValueError('فرمول سود سفارش‌ها تطبیق ندارد.')
    losses=frame[frame.profit<0].sort_values(['profit','order_id'],kind='stable')
    n=len(losses);k=math.ceil(n*percent/100);total=int(-losses.profit.sum());top=int(-losses.head(k).profit.sum())
    return {'loss_orders':n,'selected_orders':k,'selected_percent':percent,'total_loss':total,'selected_loss':top,'loss_share_percent':100*top/total if total else None,'orders_checked':len(frame)}

def run_leakage_summary(assistant,question):
    kind=leakage_kind(question)
    if kind is None:return None
    from financial_assistant import clarify
    t=normalized(question)
    if kind=='missing_change_period':
        return clarify(question,'برای تعیین عوامل کاهش سود، دورهٔ مبنا و دورهٔ مقایسه را مشخص کنید؛ مثلاً 2025-10 و 2025-11. بدون این دو دوره نمی‌توانم کاهش سود را تأیید یا عواملش را رتبه‌بندی کنم. سپس اثر فروش، بهای کالا، هزینه‌های عملیاتی، مرجوعی و ارسال دریافتی را با هم تطبیق می‌دهم.')
    if any(w in t for w in ('دسته','استان','شهر','مشتری','سن','جنسیت')) or re.search(r'(?:کالا|محصول|سفارش)\s*\d+',t):
        return clarify(question,'گزارش تمرکز زیان و اولویت فوری فعلاً کل فروشگاه و کل دوره را پوشش می‌دهد؛ فیلتر موردی این مسیر هنوز فعال نیست.')
    if re.search(r'(?<!\d)(?:14|20)\d{2}(?!\d)|\b(?:ماه|سال|امروز|دیروز|هفته|فصل)\b',t):
        return clarify(question,'این گزارش فعلاً کل دوره را پوشش می‌دهد؛ تحلیل تمرکز زیان یا اولویت فوری در بازهٔ زمانی محدود هنوز در این ابزار فعال نیست.')
    start=str(assistant.finance.manifest['date_min'])[:10];end=str(assistant.finance.manifest['date_max'])[:10]
    plan=FinancialRequest(start_date=start,end_date=end)
    if kind=='loss_concentration':
        if re.search(r'\bده\s*درصد',t):percent=10.0
        else:
            match=re.search(r'(\d+(?:\.\d+)?)\s*(?:درصد|٪)',t)
            if not match:return clarify(question,'درصد گروه زیان‌ده‌ترین سفارش‌ها را عددی مشخص کنید؛ مثلاً ۱۰ درصد.')
            percent=float(match[1])
        if not 0<percent<=100:return clarify(question,'درصد باید بیشتر از صفر و حداکثر صد باشد.')
        frame,digest=assistant.finance._orders(None,5);v=loss_concentration(frame,percent)
        if not v['loss_orders']:answer='در کل دوره سفارش زیان‌ده وجود ندارد؛ سهم از زیان با مخرج صفر تعریف نمی‌شود.'
        else:
            answer='از **'+f"{v['loss_orders']:,}"+' سفارش زیان‌ده**، گروه '+f'{percent:g}٪'+' زیان‌ده‌ترین شامل **'+f"{v['selected_orders']:,}"+' سفارش** است. زیان این گروه **'+f"{v['selected_loss']:,}"+' واحد** از مجموع **'+f"{v['total_loss']:,}"+' واحد زیان سفارش‌های زیان‌ده** بوده؛ یعنی **'+f"{v['loss_share_percent']:.2f}٪"+' از کل زیان**.'
            answer+='\n\nابتدا سود تمام اقلام هر سفارش جمع شده؛ سپس فقط سفارش‌های با سود منفی، بر اساس مبلغ زیان نزولی مرتب شده‌اند. تعداد انتخاب به بالا گرد می‌شود و در تساوی زیان، شناسهٔ سفارش کوچک‌تر مقدم است. مبنا '+f'{percent:g}٪'+' از سفارش‌های زیان‌ده است، نه از همهٔ سفارش‌ها. سود سفارش‌های مثبت از مخرج زیان کسر نشده است.'
        facts=[{'شاخص':label,'مقدار':v[key]} for key,label in [('loss_orders','تعداد سفارش زیان‌ده'),('selected_orders','تعداد سفارش در گروه منتخب'),('total_loss','کل مبلغ زیان سفارش‌های زیان‌ده'),('selected_loss','زیان گروه منتخب')]]
        ev=assistant.finance._order_envelope('loss_concentration',None,5,{'derived':v,'facts':facts},digest)
        ev['filters'].update(percent=percent,calculator_version='loss_concentration_v1')
        ev['calculation_id']=sha256((ev['calculation_id']+str(percent)+'loss_concentration_v1').encode()).hexdigest()
        evidence=[ev]
    else:
        order_ev=assistant.finance.find_suspicious_orders(None,5)
        product_plan=FinancialRequest(operation='rank',dimension='product',metric='profit',conditions=['profit_negative'],direction='asc',limit=5)
        product_ev=assistant.engine.run(product_plan)
        facts=[]
        answer='**اولویت فوری بررسی انسانی** در این گزارش بر اساس بیشترین زیان مشارکتی خالص است؛ علامت‌های مالی سفارش هم کنار آن گزارش می‌شوند.\n\n**سفارش‌ها:**'
        for i,r in enumerate(order_ev['result']['orders'],1):
            from order_tools import RULES
            reason='؛ '.join(RULES[key][0] for key in r['rules'])
            answer+='\n\n'+str(i)+'. **سفارش '+str(r['order_id'])+'**: سود مشارکتی '+f"{r['profit']:,}"+' واحد. '+reason
            facts.append({'نوع مورد':'سفارش','شناسه':r['order_id'],'سود مشارکتی':r['profit'],'دلیل بررسی':reason})
        answer+='\n\n**کالاها بر اساس سود خالص کل فروش همان کالا:**'
        for i,r in enumerate(product_ev['result']['rows'],1):
            answer+='\n\n'+str(i)+'. **کالای '+str(r['key'])+'**: سود مشارکتی '+f"{r['profit']:,}"+' واحد.'
            facts.append({'نوع مورد':'کالا','شناسه':r['key'],'سود مشارکتی':r['profit'],'دلیل بررسی':'سود مشارکتی کل فروش کالا منفی است؛ اسناد بها، تخفیف، هزینه و مرجوعی بررسی شوند.'})
        answer+='\n\nاین دو فهرست هم‌پوشانی دارند و زیانشان نباید با هم جمع شود. نام خوانای کالا در داده نیست. «فوری» یک قاعدهٔ اولویت‌بندی برای بررسی است، نه اثبات خطا یا تقلب؛ هیچ پرداخت یا تغییر مالی انجام نمی‌شود.'
        answer+=' برای موارد اول، اسناد بها، تخفیف، هزینهٔ ارسال و مرجوعی با اجزای سود همان سفارش/کالا تطبیق داده شوند.'
        evidence=[order_ev,product_ev]
    answer+='\n\nدامنه: کل فروشگاه؛ '+start+' تا '+end+' میلادی؛ مبلغ‌ها به «واحد».'
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':plan.as_dict(),'interpreter':'rules','evidence':evidence,'evidence_run_ids':[x['run_id'] for x in evidence],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'محاسبات قطعی پایتون روی کل دامنه؛ نتایج قابل‌ردیابی؛ بدون مصرف API مدل.'}
