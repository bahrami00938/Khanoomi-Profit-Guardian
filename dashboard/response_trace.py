"""Readable execution receipts, built only from returned metadata/evidence.

No model calls, financial arithmetic, or hidden model reasoning is used here.
Planned tools are never presented as executed tools without evidence run IDs.
"""
from datetime import date
import html

METRICS={'profit':'سود مشارکتی','net_revenue':'فروش خالص پس از بازپرداخت',
 'revenue':'فروش پیش از بازپرداخت','margin_percent':'حاشیهٔ سود مشارکتی',
 'order_count':'تعداد سفارش یکتا','quantity':'تعداد واحد کالا','net_quantity':'تعداد خالص کالا',
 'refund':'بازپرداخت مرجوعی','cogs':'بهای کالا','operating_cost':'هزینه‌های عملیاتی',
 'shipping_charge':'ارسال دریافتی مشتری','discount_amount':'مبلغ تخفیف',
 'weighted_discount_percent':'نرخ وزنی تخفیف','loss_amount':'مبلغ زیان',
 'returned_quantity':'تعداد کالای مرجوعی','recovered_cost':'بهای بازیافتی مرجوعی',
 'customer_count':'تعداد مشتری یکتا'}
DIMENSIONS={'store':'کل فروشگاه','month':'به تفکیک ماه','product':'به تفکیک کالا',
 'category':'به تفکیک دسته','order':'به تفکیک سفارش','province':'به تفکیک استان',
 'city':'به تفکیک شهر','customer':'به تفکیک مشتری','brand':'به تفکیک برند',
 'supplier':'به تفکیک تأمین‌کننده','campaign':'به تفکیک کمپین'}
FILTER_LABELS={'product_ids':'کالا','category_ids':'دسته','province_ids':'استان',
 'city_ids':'شهر','customer_ids':'مشتری','brand_ids':'برند','supplier_ids':'تأمین‌کننده',
 'campaign_ids':'کمپین','age_min':'حداقل سن','age_max':'حداکثر سن','genders':'جنسیت',
 'conditions':'شرط‌های محاسبه','margin_threshold':'آستانهٔ حاشیه سود',
 'discount_min':'حداقل تخفیف','discount_max':'حداکثر تخفیف'}
SAFE_FILTERS=set(FILTER_LABELS)|{'start_date','end_date','before_month','after_month',
 'before_start','before_end','after_start','after_end','category_id','month',
 'dimension','metric','operation','limit','direction','comparison_calendar','display_calendar'}
CONDITIONS={'profit_negative':'سود مشارکتی منفی','profit_nonnegative':'سود مشارکتی غیرمنفی',
 'sales_above_average':'فروش بالاتر از میانگین گروه‌ها','margin_below_target':'حاشیه سود زیر آستانه',
 'sales_up_profit_down':'افزایش فروش و کاهش سود نسبت به ماه قبل',
 'profit_change_negative':'کاهش سود بین دو دوره','sales_change_positive':'رشد فروش بین دو دوره'}
TOOL_LABELS={'shipping_cost':'مجموع هزینهٔ واقعی ارسال','shipping_paid':'ارسال دریافتی مشتری',
 'shipping_gap':'کسری پوشش هزینهٔ ارسال','order_loss_summary':'شمار و زیان سفارش‌های زیان‌ده',
 'order_status':'سهم سفارش‌های سودده و زیان‌ده','return_orders':'شمار سفارش‌های دارای مرجوعی',
 'return_refund':'بازپرداخت مرجوعی','return_impact':'اثر مستقیم مرجوعی بر سود',
 'average_order':'میانگین ارزش سفارش','annual':'فروش و سود سالانه',
 'annual_growth':'رشد سالانهٔ فروش و سود','monthly_peaks':'اوج فروش و سود ماهانه',
 'count_groups':'شمار گروه‌های منطبق با شرط‌ها'}

def display_date(value,calendar):
    if not value:return None
    try:
        d=date.fromisoformat(str(value)[:10])
        if calendar!='gregorian' and d.year>=1700:
            from calendar_utils import to_jalali
            return to_jalali(d)
    except (ValueError,TypeError):pass
    return str(value)

def build_trace(report):
    from financial_orchestrator import CATALOG
    r=report or {};usage=r.get('model_usage') or {};request=r.get('request_plan') or {}
    state=r.get('dialogue_state') or {};period=state.get('period_scope') or {}
    calendar=request.get('display_calendar') or (state.get('period') or {}).get('calendar') or 'jalali'
    start=display_date(request.get('start_date') or period.get('start_date'),calendar)
    end=display_date(request.get('end_date') or period.get('end_date'),calendar)
    dates=(start+' تا '+end+' · '+('میلادی' if calendar=='gregorian' else 'شمسی')) if start and end else 'بازه در گزارش اجرایی ثبت نشده است.'
    evidence=[e for e in r.get('evidence',[]) if isinstance(e,dict)]
    by_id={e['run_id']:e for e in evidence if e.get('run_id')}
    tools=[];seen=set()
    for step in r.get('execution_trace',[]):
        ids=[x for x in step.get('evidence_run_ids',[]) if x in by_id]
        seen.update(ids);name=step.get('tool','')
        tools.append({'name':name,'description':CATALOG.get(name,'ابزار ثبت‌شده در مسیر اجرا'),
            'executed':bool(ids),'status':step.get('status'),
            'duration_ms':step.get('duration_ms'),'run_ids':ids,
            'calculator_tools':list(dict.fromkeys(by_id[x].get('tool','') for x in ids))})
    for identifier,e in by_id.items():
        if identifier in seen:continue
        name=e.get('tool','')
        tools.append({'name':name,'description':CATALOG.get(name,'ابزار محاسباتی ثبت‌شده در شاهد'),
            'executed':True,'status':'answered','duration_ms':None,'run_ids':[identifier],
            'calculator_tools':[name]})
    # Keep planned but unexecuted steps visibly separate from actual calls.
    if not tools:
        for step in (r.get('execution_plan') or {}).get('steps',[]):
            name=step.get('tool','')
            tools.append({'name':name,'description':CATALOG.get(name,'ابزار برنامه‌ریزی‌شده'),
                'executed':False,'status':'not_recorded','duration_ms':None,'run_ids':[],
                'calculator_tools':[]})
    receipts=[]
    for e in evidence:
        p=e.get('provenance') or {};f=e.get('filters') or {}
        receipts.append({'tool':e.get('tool'),'run_id':e.get('run_id'),
            'calculation_id':e.get('calculation_id'),'executed_at_utc':e.get('executed_at_utc'),
            'table':p.get('table'),'calculator_version':p.get('calculator_version'),
            'formula_version':p.get('formula_version'),
            'filters':{k:v for k,v in f.items() if k in SAFE_FILTERS}})
    calls=usage.get('model_calls')
    model_label=('مدل فراخوانی نشد؛ مسیر محاسباتی محلی اجرا شد.' if calls==0 else
        'تعداد فراخوانی سرویس مدل: '+str(calls) if isinstance(calls,int) else 'اطلاعات مصرف مدل در این گزارش موجود نیست.')
    narrative=r.get('narrative_status')
    output=('توضیح با مدل بازنویسی و به شواهد محاسبات متصل شد.' if narrative=='grounded_model_answer' else
            'پاسخ از گزارش و عددهای ابزارهای پایتون تهیه شد.' if r.get('status')=='answered' and evidence else
            'پاسخ عددی کامل دریافت یا تأیید نشده است؛ مرحلهٔ اجرا را بررسی کنید.')
    purpose=METRICS.get(request.get('metric'),'نوع شاخص در گزارش اجرایی ثبت نشده است.')
    if request.get('operation')=='explain_change':purpose='تجزیهٔ عوامل تغییر '+purpose
    if tools:purpose=TOOL_LABELS.get(tools[0]['name'],purpose)
    filters={}
    for k,v in request.items():
        if k not in FILTER_LABELS or v in (None,[]):continue
        if k=='margin_threshold' and 'margin_below_target' not in request.get('conditions',[]):continue
        if k=='conditions':v=[CONDITIONS.get(x,x) for x in v]
        filters[FILTER_LABELS[k]]=v
    formulas=list(dict.fromkeys(e.get('provenance',{}).get('profit_formula') for e in evidence
                               if isinstance(e.get('provenance',{}).get('profit_formula'),str)))
    return {'status':r.get('status'),'question':r.get('question',''),
        'metric':purpose,'dimension':DIMENSIONS.get(request.get('dimension'),'سطح گزارش ثبت نشده است.'),
        'dates':dates,'filters':filters,'formulas':formulas,
        'model':model_label,'tools':tools,'evidence_count':len(by_id),'receipts':receipts,
        'output':output,'coverage_error':bool(r.get('coverage_error')),
        'queue_wait_ms':(usage.get('provider_queue') or {}).get('wait_ms'),
        'planning_attempts':r.get('planner_attempts')}

def render(report,expanded=True):
    import streamlit as st
    view=build_trace(report)
    with st.expander('مسیر تولید این پاسخ · برداشت، ابزار و محاسبات',expanded=expanded):
        caption=html.escape(view['metric']+' · '+view['dimension'])
        st.markdown('<div style="direction:rtl;text-align:right;background:linear-gradient(115deg,#edf8f3,#f1effc);border:1px solid #d6e5e0;border-radius:12px;padding:12px 16px;margin:4px 0 12px;color:#213b40"><b>درخواست محاسباتی ثبت‌شده</b><br>'+caption+'</div>',unsafe_allow_html=True)
        st.markdown('**۱. دامنه و پارامترها**')
        st.write(view['dates'])
        for label,value in view['filters'].items():st.write(label+' : '+str(value))
        st.markdown('**۲. مسیر درک سؤال**')
        st.write(view['model'])
        if view['planning_attempts']:st.caption('تعداد تلاش برای ساخت برنامهٔ معتبر: '+str(view['planning_attempts']))
        if view['queue_wait_ms'] is not None:st.caption('انتظار ثبت‌شده در صف مدل: '+f"{view['queue_wait_ms']/1000:.2f}"+' ثانیه')
        st.markdown('**۳. ابزارهای مالی و اجرای پایتون**')
        if not view['tools']:st.write('اجرای ابزار محاسباتی در گزارش دریافتی ثبت نشده است.')
        for index,tool in enumerate(view['tools'],1):
            state='اجرا با شاهد ثبت شده' if tool['executed'] else 'برنامه‌ریزی شده؛ اجرای تأییدشده ثبت نشده'
            st.markdown(str(index)+'. **'+state+'** — `'+tool['name']+'`')
            st.caption(tool['description'])
            if tool['calculator_tools']:st.caption('تابع‌های محاسباتی واقعی: '+ '، '.join(tool['calculator_tools']))
            if tool['duration_ms'] is not None:st.caption('زمان ثبت‌شدهٔ گام: '+str(tool['duration_ms'])+' میلی‌ثانیه')
        st.markdown('**۴. اتصال نتیجه به شواهد**')
        st.write('تعداد شاهد دارای شناسهٔ اجرا: '+str(view['evidence_count']))
        for table in dict.fromkeys(x['table'] for x in view['receipts'] if x.get('table')):st.caption('منبع محاسبه: '+str(table))
        if view['formulas']:
            with st.expander('فرمول سود ثبت‌شده در شواهد'):
                for formula in view['formulas']:st.code(formula,language=None)
        if view['coverage_error']:st.warning('پوشش کامل سؤال تأیید نشده است؛ این گزارش پاسخ کامل محسوب نمی‌شود.')
        st.markdown('**۵. تهیهٔ پاسخ**')
        st.write(view['output'])
        st.caption('این بخش گزارش مراحل قابل‌ردیابی اجراست؛ بازکردن آن درخواست تازه‌ای به مدل نمی‌فرستد.')
        if view['receipts']:
            with st.expander('شناسهٔ اجرا، منبع جدول و پارامترهای واقعی'):
                for receipt in view['receipts']:st.json(receipt,expanded=False)
