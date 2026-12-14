"""Traceable return accounting on all source lines, attributed to order date."""
import re
from functools import lru_cache
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from financial_request import FinancialRequest,normalized
from advanced_tools import COMPONENTS

def return_kind(question):
    t=normalized(question)
    if 'مرجوع' not in t and 'بازپرداخت' not in t:return None
    if any(w in t for w in ('علت','دلیل')) and any(w in t for w in ('اطلاعات','دیتاست','داده','ستون')):return 'data_availability'
    if any(w in t for w in ('علت','چرا','تقلب','اگر')):return None
    if any(w in t for w in ('فروش مجدد','بازیافت','بازگشت به انبار','انبار برگشت')):return 'restocking'
    if 'سود' in t and any(w in t for w in ('تاثیر','تأثیر','اثر')):return 'profit_impact'
    if any(w in t for w in ('کالا','محصول')) and any(w in t for w in ('بیشترین','بالاترین','کمترین','پایین ترین','پایینترین')):return 'product_rank'
    if 'سفارش' in t and any(w in t for w in ('تعداد','درصد','چند','چن تا')):return 'order_count'
    if 'مرجوع' in t and any(w in t for w in ('پول','مبلغ','وجه')) and any(w in t for w in ('پس داد','پس داده','برگرداند','برگردوند','مسترد')):return 'refund_total'
    if 'بازپرداخت' in t and any(w in t for w in ('کل','مجموع','چقدر','ارزش','مبلغ')):return 'refund_total'
    return None

def validate_returns(f):
    for col in ['quantity','returned_quantity','restocked_quantity',*COMPONENTS.values()]:
        if f[col].isna().any() or not pd.api.types.is_integer_dtype(f[col]):raise ValueError('تعداد و مبلغ مرجوعی باید صحیح و بدون مقدار خالی باشند.')
    if (f.returned_quantity.lt(0)|f.restocked_quantity.lt(0)|f.returned_quantity.gt(f.quantity)|f.restocked_quantity.gt(f.returned_quantity)).any():raise ValueError('تعداد مرجوعی یا بازگشت به انبار با تعداد فروش تطبیق ندارد.')
    if f[['line_refund_amount','line_recovered_cost']].lt(0).any().any():raise ValueError('مبلغ منفی مرجوعی نیازمند بررسی است.')
    if not (f.line_revenue-f.line_cogs-f.line_operating_cost-f.line_refund_amount+f.line_recovered_cost+f.line_shipping_charge).eq(f.line_contribution_profit).all():raise ValueError('فرمول سود منبع با اجزای مالی تطبیق ندارد.')

@lru_cache(maxsize=3)
def scan_returns(source,stamp,size,start,end):
    chunks=[];orders=set();returned_orders=set();lines=0
    cols=['order_id','product_id','order_datetime','quantity','returned_quantity','restocked_quantity',*COMPONENTS.values()]
    sums=['quantity','returned_quantity','restocked_quantity','line_refund_amount','line_recovered_cost','line_contribution_profit']
    for batch in pq.ParquetFile(source).iter_batches(batch_size=150000,columns=cols):
        f=batch.to_pandas();d=pd.to_datetime(f.order_datetime)
        f=f.loc[d.ge(pd.Timestamp(start))&d.lt(pd.Timestamp(end)+pd.Timedelta(days=1))]
        if f.empty:continue
        validate_returns(f);lines+=len(f)
        orders.update(f.order_id.unique().tolist());returned_orders.update(f.loc[f.returned_quantity.gt(0),'order_id'].unique().tolist())
        chunks.append(f.groupby('product_id')[sums].sum())
    if not chunks:return [],{}
    products=pd.concat(chunks).groupby(level=0).sum()
    totals={col:int(products[col].sum()) for col in sums}
    totals.update(orders_checked=len(orders),returned_orders=len(returned_orders),lines_checked=lines)
    return [{'product_id':int(key),**{c:int(v) for c,v in row.items()}} for key,row in products.iterrows()],totals

def run_returns_summary(assistant,question):
    kind=return_kind(question)
    if kind is None:return None
    from financial_assistant import clarify
    t=normalized(question)
    if any(w in t for w in ('دسته','استان','شهر','مشتری','سن','جنسیت')) or re.search(r'(?:کالا|محصول|سفارش)\s*\d+',t):
        return clarify(question,'گزارش مرجوعی در این ابزار فعلاً کل فروشگاه یا رتبه‌بندی کالاها را پوشش می‌دهد؛ فیلتر موردی کالا، دسته و مشتری هنوز فعال نیست.')
    if 'تاریخ مرجوعی' in t or 'تاریخ بازپرداخت' in t:return clarify(question,'این گزارش مرجوعی را به تاریخ سفارش نسبت می‌دهد؛ تحلیل بر اساس تاریخ وقوع مرجوعی هنوز در این ابزار فعال نیست.')
    if kind=='data_availability':return return_data_availability(assistant,question)
    lower=str(pd.Timestamp(assistant.finance.manifest['date_min']).date());upper=str(pd.Timestamp(assistant.finance.manifest['date_max']).date());start,end=lower,upper
    dates=re.findall(r'(?<!\d)\d{4}[-/]\d{2}[-/]\d{2}(?!\d)',t);remaining=t
    for day in dates:remaining=remaining.replace(day,'')
    if re.search(r'(?<!\d)(?:14|20)\d{2}(?!\d)|\b(?:ماه|سال|امروز|دیروز|هفته|فصل)\b',remaining):
        return clarify(question,'برای بازهٔ مرجوعی، دو تاریخ دقیق میلادی شروع و پایان را مشخص کنید؛ گزارش به تاریخ سفارش نسبت داده می‌شود. بدون تعیین بازه، کل دوره محاسبه می‌شود.')
    if dates:
        if len(dates)!=2 or any(int(d[:4])<1700 for d in dates):return clarify(question,'دو مرز روز میلادی لازم است؛ تاریخ شمسی در این ابزار هنوز فعال نیست.')
        start,end=[str(pd.Timestamp(d.replace('/','-')).date()) for d in dates]
        if not lower<=start<=end<=upper:return clarify(question,'بازه باید مرتب و کاملاً داخل پوشش داده از '+lower+' تا '+upper+' باشد.')
    source=next(Path(x['path']) for x in assistant.finance.manifest['sources'] if x['file']=='sales.parquet')
    products,v=scan_returns(str(source),source.stat().st_mtime_ns,source.stat().st_size,start,end)
    if not products:return clarify(question,'در این دامنه ردیف فروش وجود ندارد.')
    fmt=lambda n:f'{n:,}';facts=[]
    refunded=v['line_refund_amount'];recovered=v['line_recovered_cost'];effect=recovered-refunded
    if kind=='order_count':
        percent=100*v['returned_orders']/v['orders_checked']
        answer='**'+fmt(v['returned_orders'])+' سفارش دارای مرجوعی** بوده‌اند؛ معادل **'+f'{percent:.2f}٪'+'** از '+fmt(v['orders_checked'])+' سفارش. مجموع تعداد واحدهای مرجوع‌شده **'+fmt(v['returned_quantity'])+' عدد** است.'
        answer+=' هر سفارش با حداقل یک واحد مرجوعی فقط یک بار شمارش شده؛ این عدد شامل مرجوعی جزئی است و به معنی مرجوع‌شدن کل سبد نیست.'
        if any(w in t for w in ('لغو','کنسل')):answer+=' وضعیت لغو سفارش در داده وجود ندارد؛ درصد لغو و درصد اجتماع مرجوعی یا لغو قابل محاسبه نیست. سفارش زیان‌ده معادل سفارش مرجوع یا لغوشده نیست.'
        facts=[{'شاخص':'درصد سفارش دارای مرجوعی','مقدار':percent},{'شاخص':'تعداد سفارش دارای مرجوعی','مقدار':v['returned_orders']},{'شاخص':'تعداد واحد مرجوع‌شده','مقدار':v['returned_quantity']},{'شاخص':'تعداد کل سفارش','مقدار':v['orders_checked']}]
    elif kind=='refund_total':
        answer='مجموع بازپرداخت ثبت‌شدهٔ مرجوعی‌ها **'+fmt(refunded)+' واحد** بوده است. این مبلغ با تعداد اقلام یا بهای بازیافتی مرجوعی متفاوت است.'
        facts=[{'شاخص':'مجموع مبلغ بازپرداخت مرجوعی','مقدار':refunded}]
    elif kind=='product_rank':
        metric='return_rate' if 'نرخ' in t or 'درصد' in t else 'line_refund_amount' if any(w in t for w in ('مبلغ','ارزش')) else 'returned_quantity'
        ordered=sorted((r for r in products if r['returned_quantity']>0),key=lambda r:(-(r['returned_quantity']/r['quantity'] if metric=='return_rate' else r[metric]),r['product_id']),reverse=False)
        if any(w in t for w in ('کمترین','پایین ترین','پایینترین')):
            ordered=sorted((r for r in products if r['quantity']>0),key=lambda r:((r['returned_quantity']/r['quantity'] if metric=='return_rate' else r[metric]),r['product_id']))
        limit=10 if re.search(r'ده\s*(?:کالا|محصول)',t) else 5
        match=re.search(r'(\d{1,2})\s*(?:کالا|محصول)',t)
        if match:limit=max(1,min(50,int(match[1])))
        facts=[{'کد کالا':r['product_id'],'تعداد واحد فروخته‌شده':r['quantity'],'تعداد واحد مرجوع‌شده':r['returned_quantity'],'مبلغ بازپرداخت':r['line_refund_amount'],'نرخ مرجوعی تعدادی درصد':100*r['returned_quantity']/r['quantity'] if r['quantity'] else None} for r in ordered[:limit]]
        answer='رتبه‌بندی مرجوعی کالاها بر اساس **'+('نرخ مرجوعی تعدادی' if metric=='return_rate' else 'مبلغ بازپرداخت' if metric=='line_refund_amount' else 'تعداد واحد مرجوع‌شده')+'** است:\n\n'+'\n\n'.join(str(i)+'. **کالای '+str(r['کد کالا'])+'**: '+fmt(r['تعداد واحد مرجوع‌شده'])+' عدد مرجوعی از '+fmt(r['تعداد واحد فروخته‌شده'])+' واحد فروش؛ بازپرداخت '+fmt(r['مبلغ بازپرداخت'])+' واحد؛ نرخ مرجوعی '+f"{r['نرخ مرجوعی تعدادی درصد']:.2f}٪"+'.' for i,r in enumerate(facts,1))
        answer+=' نمایش '+str(len(facts))+' مورد از '+str(len(ordered))+' کالای دارای مرجوعی. بیشترین تعداد مرجوعی لزوماً بالاترین نرخ مرجوعی نیست؛ نرخ = تعداد مرجوعی ÷ تعداد فروش. نام خوانای کالا در داده نیست؛ کد واقعی نمایش داده می‌شود.'
    elif kind=='profit_impact':
        answer='اثر مستقیم حسابداری مرجوعی بر سود مشارکتی **'+f'{effect:+,}'+' واحد** است:\n\nبازپرداخت **'+fmt(refunded)+' واحد** از سود کم کرده و بهای بازیافتی **'+fmt(recovered)+' واحد** آن را جبران کرده است. اثر خالص = بهای بازیافتی − بازپرداخت.'
        answer+='\n\nسود پیش از این دو مؤلفه **'+fmt(v['line_contribution_profit']-effect)+' واحد** و سود ثبت‌شده **'+fmt(v['line_contribution_profit'])+' واحد** است. این دو مؤلفه در سود فعلی منظور شده‌اند؛ دوباره از آن کسر نشده‌اند. این تفکیک، سود فرضیِ نبود مرجوعی یا هزینهٔ حمل برگشت و پردازش جداگانه را برآورد نمی‌کند.'
        facts=[{'شاخص':'بازپرداخت مرجوعی','مقدار':refunded},{'شاخص':'بهای بازیافتی','مقدار':recovered},{'شاخص':'اثر خالص مرجوعی بر سود','مقدار':effect},{'شاخص':'سود پیش از مؤلفه‌های مستقیم مرجوعی','مقدار':v['line_contribution_profit']-effect},{'شاخص':'سود مشارکتی ثبت‌شده','مقدار':v['line_contribution_profit']}]
    else:
        returned=v['returned_quantity'];restocked=v['restocked_quantity']
        answer='از **'+fmt(returned)+' واحد مرجوع‌شده**، **'+fmt(restocked)+' واحد** بازگشت به انبار ثبت شده است'+('؛ یعنی **'+f'{100*restocked/returned:.2f}٪'+'** از تعداد مرجوعی‌ها.' if returned else '.')
        answer+=' بهای بازیافتی ثبت‌شده **'+fmt(recovered)+' واحد** است. برای **'+fmt(returned-restocked)+' واحد** بازگشت به انبار ثبت نشده است.'
        answer+='\n\nاین شواهد فقط بازگشت به انبار و بازیافت بها را نشان می‌دهند؛ کیفیت، سلامت، مجوز فروش مجدد یا فروش مجددِ انجام‌شده را اثبات نمی‌کنند. وضعیت اقلام بازنگشته نیز لزوماً ضایعات نیست. موجودی فعلی و علت مرجوعی در فایل‌ها وجود ندارد.'
        facts=[{'شاخص':'تعداد واحد مرجوع‌شده','مقدار':returned},{'شاخص':'تعداد واحد بازگشته به انبار','مقدار':restocked},{'شاخص':'تعداد بدون ثبت بازگشت به انبار','مقدار':returned-restocked},{'شاخص':'بهای بازیافتی ثبت‌شده','مقدار':recovered}]
    if metric_rate_warning(kind,t):answer+='\n\nرتبه‌بندی نرخ بدون حداقل حجم فروش است؛ نرخ کالاهای کم‌فروش ناپایدارتر است و به‌تنهایی دلیل کیفیت نامناسب نیست.'
    calendar='gregorian' if 'میلادی' in t else 'jalali'
    display_start,display_end=start,end
    if calendar=='jalali':
        import jdatetime
        display_start,display_end=[jdatetime.date.fromgregorian(date=pd.Timestamp(d).date()).strftime('%Y/%m/%d') for d in (start,end)]
    answer+='\n\nدامنه: کل فروشگاه؛ '+display_start+' تا '+display_end+(' میلادی' if calendar=='gregorian' else ' شمسی')+'؛ مبلغ‌ها به «واحد». مرجوعی بر مبنای تاریخ سفارش است، نه تاریخ وقوع مرجوعی.'
    filters={'kind':kind,'start_date':start,'end_date':end,'date_basis':'order_datetime','calculator_version':'returns_summary_v2'}
    ev=assistant.finance._advanced_envelope('returns_summary',filters,{'derived':v,'facts':facts,'orders_checked':v['orders_checked'],'lines_checked':v['lines_checked'],'effective_start':start,'effective_end':end})
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':FinancialRequest(start_date=start,end_date=end).as_dict(),'interpreter':'rules','evidence':[ev],'evidence_run_ids':[ev['run_id']],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'محاسبات قطعی پایتون روی تمام ردیف‌های دامنه؛ شمارش یکتای سفارش؛ بدون مصرف API مدل.'}


def metric_rate_warning(kind,text):
    return kind=='product_rank' and ('نرخ' in text or 'درصد' in text)

def return_data_availability(assistant,question):
    source=next(Path(x['path']) for x in assistant.finance.manifest['sources'] if x['file']=='sales.parquet')
    columns=pq.ParquetFile(source).schema_arrow.names
    available=[c for c in ('returned_quantity','return_datetime','line_refund_amount','restocked_quantity','line_recovered_cost') if c in columns]
    result=dict(source_columns=columns,available_return_fields=available,return_reason_available=False,cancellation_status_available=False,cancellation_reason_available=False)
    ev=assistant.finance._advanced_envelope('inspect_return_schema',{'file':'sales.parquet','basis':'parquet_schema'},result)
    answer='خیر؛ در جدول فروش، ستون علت مرجوعی، وضعیت لغو سفارش و علت لغو وجود ندارد. ستون‌های '+ '، '.join('`'+c+'`' for c in available)+' ثبت مقدار و زمان مرجوعی، بازپرداخت و بازگشت به انبار را ممکن می‌کنند؛ علت را مشخص نمی‌کنند. از زیان یا مرجوعی نمی‌توان لغو سفارش یا علت آن را نتیجه گرفت. برای تحلیل علت، اطلاعات وضعیت سفارش و کد علت مرجوعی/لغو لازم است.'
    return dict(status='answered',question=question,answer=answer,verified_facts=[],evidence=[ev],evidence_run_ids=[ev['run_id']],provider='Python',response_mode='local_calculation',notice='بررسی ساختار واقعی فایل فروش؛ بدون درخواست مدل.')

def run_clear_returns(assistant,question):
    """Independent, single-subject return reports; never inherit stale history."""
    t=normalized(question)
    if return_kind(question) is None:return None
    if any(w in t for w in ('اخیر','آخرین','قبلی','همان','این کالا','این دسته','بیشتر شده','کمتر شده','همبستگی')):return None
    # Multi-domain requests must be planned instead of silently dropping a metric.
    if any(w in t for w in ('تخفیف','هزینه ارسال','فروش کل','سود خالص')):return None
    import time
    started=time.perf_counter()
    report=run_returns_summary(assistant,question)
    if report is None:return None
    from execution_contract import checked_tool_report,attach_authority,trace_step
    checked_tool_report(report)
    report.update(agent_mode='bounded_returns_v2',narrative_status='verified_tool_answer',execution_trace=[trace_step(0,'returns_summary',report,started)])
    return attach_authority(report,'deterministic_returns')
