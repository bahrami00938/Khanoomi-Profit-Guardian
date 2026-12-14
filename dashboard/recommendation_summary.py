"""Evidence-based candidates and explicit sensitivities, never sales forecasts."""
import re
from pathlib import Path
from functools import lru_cache
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from financial_request import FinancialRequest,normalized,explicit_ids
from financial_query import aggregate

def recommendation_kind(question):
    t=normalized(question)
    if 'حاشیه' in t and 'سود' in t and ('اگر' in t or 'برسد' in t) and 'تغییر' in t:return 'margin_scenario'
    if 'فروش مکمل' in t:return 'cross_sell'
    if 'اولویت فروش' in t and any(w in t for w in ('کالا','محصول')):return 'sales_priority'
    if 'تخفیف' in t and 'سیاست' in t and any(w in t for w in ('اصلاح','تغییر')):return 'discount_policy'
    if 'اقدام' in t and 'پتانسیل' in t and 'سود' in t:return 'action_sensitivity'
    if 'نشت' in t and ('پیشنهاد' in t or 'کاهش' in t):return 'leakage_actions'
    return None

def fixed_sales_scenario(net,profit,target):
    if net<=0:raise ValueError('سناریوی حاشیه با فروش خالص صفر یا منفی قابل‌تفسیر نیست.')
    return {'net_revenue':net,'current_profit':profit,'target_margin_percent':target,'target_profit':net*target/100,'profit_change':net*target/100-profit}

@lru_cache(maxsize=1)
def co_purchase(source,stamp,size,start,end):
    f=pq.read_table(source,columns=['order_id','product_id','order_datetime','quantity','returned_quantity']).to_pandas()
    d=pd.to_datetime(f.order_datetime)
    f=f.loc[d.ge(pd.Timestamp(start))&d.lt(pd.Timestamp(end)+pd.Timedelta(days=1))]
    # Net units are combined before deciding whether a product remains in a basket.
    net=f.assign(net=f.quantity-f.returned_quantity).groupby(['order_id','product_id']).net.sum()
    pairs=net[net>0].reset_index()[['order_id','product_id']]
    codes=sorted(pairs.product_id.unique().tolist());index={code:i for i,code in enumerate(codes)}
    matrix=np.zeros((len(codes),len(codes)),dtype=np.int32)
    baskets=0
    for _,group in pairs.groupby('order_id',sort=False):
        ids=np.array([index[x] for x in group.product_id],dtype=int)
        matrix[np.ix_(ids,ids)]+=1;baskets+=1
    return codes,matrix,baskets

def run_recommendation_summary(assistant,question):
    kind=recommendation_kind(question)
    if kind is None:return None
    from financial_assistant import clarify
    t=normalized(question)
    if any(w in t for w in ('دسته','استان','شهر','مشتری','سن','جنسیت')) or re.search(r'(?<!\d)(?:14|20)\d{2}(?!\d)',re.sub(r'(?:کالا|محصول)(?:ی)?\s*\d+','',t)) or re.search(r'\b(?:ماه|سال|امروز|دیروز|هفته|فصل)\b',t):
        return clarify(question,'این پیشنهادها فعلاً برای کل فروشگاه و کل دوره تهیه می‌شوند؛ فیلتر دسته، مکان و زمان در این ابزار هنوز فعال نیست.')
    ids=explicit_ids(t,'(?:کالا|محصول)(?:ی)?')
    if ids and kind!='margin_scenario':return clarify(question,'پیشنهاد موردی برای یک کالا هنوز در این مسیر فعال نیست؛ می‌توانم نامزدهای کل فروشگاه را نشان دهم.')
    if kind=='margin_scenario' and len(ids)!=1:return clarify(question,'کد محصول را مشخص کنید؛ مثلاً «اگر حاشیه سود کالای ۲۰۶۹ به ۱۵ درصد برسد، سود آن چقدر تغییر می‌کند؟». فرض سناریو ثابت‌بودن فروش خالص همان کالا است.')
    start=str(assistant.finance.manifest['date_min'])[:10];end=str(assistant.finance.manifest['date_max'])[:10]
    plan=FinancialRequest(discount_analysis=True)
    rows,_=aggregate(assistant.engine.signature(plan),start,end,'product',(),(),'{"discount_analysis": true}')
    facts=[];derived={};extra=[];fmt=lambda n:f'{n:,.2f}' if isinstance(n,float) else f'{n:,}'
    if kind=='margin_scenario':
        if len(ids)!=1:return clarify(question,'کد محصول را مشخص کنید؛ مثلاً «اگر حاشیه سود کالای ۲۰۶۹ به ۱۵ درصد برسد، سود آن چقدر تغییر می‌کند؟». فرض سناریو ثابت‌بودن فروش خالص همان کالا است.')
        match=re.search(r'(\d+(?:\.\d+)?)\s*(?:درصد|٪)',t)
        if not match:return clarify(question,'حاشیهٔ هدف را به درصد مشخص کنید؛ مثلاً ۱۵ درصد.')
        target=float(match[1])
        if not 0<=target<=100:return clarify(question,'حاشیهٔ هدف باید بین صفر و صد درصد باشد.')
        row=next((r for r in rows if r['key']==ids[0]),None)
        if row is None:return clarify(question,'این کد کالا در دامنهٔ داده موجود نیست.')
        if row['net_revenue']<=0:return clarify(question,'فروش خالص این کالا مثبت نیست؛ سناریوی حاشیه با این مبنا قابل‌تفسیر نیست.')
        derived=fixed_sales_scenario(row['net_revenue'],row['profit'],target)
        answer='با فرض **ثابت‌ماندن فروش خالص کالای '+str(ids[0])+' در '+fmt(row['net_revenue'])+' واحد**، سود در حاشیهٔ '+f'{target:g}٪'+' برابر **'+fmt(derived['target_profit'])+' واحد** می‌شود؛ تغییر نسبت به سود فعلی '+fmt(row['profit'])+' واحد، **'+f"{derived['profit_change']:+,.2f}"+' واحد** است.'
        answer+='\n\nفرمول: تغییر سود = فروش خالص × حاشیهٔ هدف ÷ ۱۰۰ − سود فعلی. اگر حاشیهٔ فعلی بالاتر از هدف باشد، این تغییر منفی می‌شود. این فقط سناریوی حسابی است؛ راه رسیدن به هدف، تغییر تقاضا یا سود آینده را پیش‌بینی نمی‌کند.'
        facts=[{'شاخص':label,'مقدار':derived[key]} for key,label in [('net_revenue','فروش خالص ثابت'),('current_profit','سود فعلی'),('target_profit','سود در حاشیهٔ هدف'),('profit_change','تغییر سود سناریو')]]
    elif kind=='sales_priority':
        selected=sorted((r for r in rows if r['profit']>0 and r['margin_percent'] is not None and r['margin_percent']>=15),key=lambda r:(-r['profit'],r['key']))[:5]
        answer='نامزدهای **بررسی برای اولویت فروش**، بر اساس بیشترین سود مشارکتی تاریخی و حاشیهٔ حداقل ۱۵٪:\n\n'
        for i,r in enumerate(selected,1):
            answer+=str(i)+'. **کالای '+str(r['key'])+'**: سود '+fmt(r['profit'])+' واحد؛ حاشیه '+fmt(r['margin_percent'])+'٪.\n\n'
            facts.append({'کد کالا':r['key'],'فروش خالص':r['net_revenue'],'سود مشارکتی':r['profit'],'حاشیه سود درصد':r['margin_percent']})
        answer+='این رتبه‌بندی، سود فروش اضافه را تضمین نمی‌کند. پیش از اجرا موجودی، ظرفیت تأمین، تقاضا و کیفیت مرجوعی‌ها بررسی شوند؛ موجودی فعلی و نام خوانای کالا در داده نیست.'
    elif kind=='discount_policy':
        selected=sorted((r for r in rows if r['weighted_discount_percent'] is not None and r['weighted_discount_percent']>=30 and r['margin_percent'] is not None and r['margin_percent']<15),key=lambda r:(r['margin_percent'],r['key']))[:5]
        answer='اولویت **بازبینی سیاست تخفیف** با قاعدهٔ پیشنهادی نرخ وزنی حداقل ۳۰٪ و حاشیهٔ کمتر از ۱۵٪:\n\n'
        for i,r in enumerate(selected,1):
            answer+=str(i)+'. **کالای '+str(r['key'])+'**: تخفیف وزنی '+fmt(r['weighted_discount_percent'])+'٪؛ حاشیه '+fmt(r['margin_percent'])+'٪.\n\n'
            facts.append({'کد کالا':r['key'],'نرخ وزنی تخفیف درصد':r['weighted_discount_percent'],'حاشیه سود درصد':r['margin_percent'],'سود مشارکتی':r['profit']})
        if not selected:answer+='موردی با این دو شرط یافت نشد. '
        answer+='اقدام پیشنهادی: ابتدا بهای خرید، هزینه و مرجوعی همین کالاها را کنترل کنید؛ سپس تغییر محدود تخفیف را با آزمون و کنترل انسانی بسنجید. داده، درصد تخفیف بهینه یا اثر کاهش تخفیف بر تقاضا را تعیین نمی‌کند؛ هیچ تخفیفی خودکار تغییر نمی‌کند.'
    elif kind=='cross_sell':
        source=next(Path(x['path']) for x in assistant.finance.manifest['sources'] if x['file']=='sales.parquet')
        codes,matrix,n=co_purchase(str(source),source.stat().st_mtime_ns,source.stat().st_size,start,end)
        eligible={r['key'] for r in rows if r['profit']>0 and r['margin_percent'] is not None and r['margin_percent']>=15}
        candidates=[]
        for i,a in enumerate(codes):
            if a not in eligible:continue
            for j in np.flatnonzero(matrix[i,i+1:]>=30)+i+1:
                b=codes[j]
                if b not in eligible:continue
                count=int(matrix[i,j]);na=int(matrix[i,i]);nb=int(matrix[j,j]);lift=count*n/(na*nb)
                if lift>1:candidates.append((count,lift,a,b,na,nb))
        candidates.sort(key=lambda x:(-x[0],-x[1],x[2],x[3]))
        answer='این‌ها **نامزدهای هم‌خرید برای بررسی فروش مکمل** هستند؛ مکمل‌بودن کاربردی کالاها از کد ناشناس قابل‌اثبات نیست. مبنا: حداقل ۳۰ سفارش مشترک، ضریب هم‌خرید بیشتر از یک، و حاشیهٔ تاریخی هر دو کالا حداقل ۱۵٪.\n\n'
        for i,(count,lift,a,b,na,nb) in enumerate(candidates[:5],1):
            answer+=str(i)+'. **کالاهای '+str(a)+' و '+str(b)+'**: '+fmt(count)+' سفارش مشترک؛ ضریب هم‌خرید '+f'{lift:.2f}'+'.\n\n'
            facts.append({'کالای اول':a,'کالای دوم':b,'سفارش مشترک':count,'ضریب هم‌خرید':lift,'سهم سفارش مشترک درصد':100*count/n,'احتمال هم‌خرید دوم با اول درصد':100*count/na,'احتمال هم‌خرید اول با دوم درصد':100*count/nb})
        if not facts:answer+='هیچ جفتی با تمام این شروط یافت نشد. '
        derived={'retained_baskets':n,'minimum_pair_orders':30,'eligible_pairs':len(candidates)}
        answer+='هم‌خرید بر اساس حضور یکتای کالا با تعداد خالص مثبت پس از مرجوعی در سبد محاسبه شده؛ مبنا '+fmt(n)+' سبد باقی‌مانده است. ضریب = احتمال هم‌خرید ÷ حاصل‌ضرب احتمال خرید مستقل دو کالا. این تحلیل مشاهده‌ای است و افزایش سود یا موفقیت پیشنهاد را تضمین نمی‌کند؛ موجودی، سازگاری و آزمون انسانی لازم است. طراحی یا اجرای کمپین انجام نشده است.'
    else:
        from shipping_summary import run_shipping_summary
        from returns_summary import run_returns_summary
        from leakage_summary import run_leakage_summary
        shipping=run_shipping_summary(assistant,'هزینه ارسال چه تأثیری بر سودآوری سفارش‌ها داشته است؟')
        returns=run_returns_summary(assistant,'مرجوعی‌ها چه تأثیری بر سود خانومی داشته‌اند؟')
        concentration=run_leakage_summary(assistant,'چه سهمی از کل زیان مربوط به ده درصد زیان‌ده‌ترین سفارش‌هاست؟')
        sv=shipping['evidence'][0]['result']['derived'];rv=returns['evidence'][0]['result']['derived'];lv=concentration['evidence'][0]['result']['derived']
        actions=[('کسری خالص ارسال',max(sv['net_shortfall'],0),'سیاست پوشش ارسال سفارش‌های دارای کسری را با توجه به مبلغ سبد، محل و سود سفارش بازبینی کنید؛ هزینهٔ ارسال را دوباره از سود کسر نکنید.'),('اثر مستقیم خالص مرجوعی',max(rv['line_refund_amount']-rv['line_recovered_cost'],0),'کالاهای پرمرجوعی و اسناد بازپرداخت و بازگشت به انبار را بررسی کنید؛ بازگشت به انبار را معادل مجوز فروش مجدد ندانید.'),('زیان خالص سفارش‌های زیان‌ده',lv['total_loss'],'بررسی را از '+str(lv['selected_orders'])+' سفارش دارای بیشترین زیان شروع کنید؛ این گروه '+f"{lv['loss_share_percent']:.2f}٪"+' از مبلغ کل زیان را دارد.' if lv['loss_share_percent'] is not None else 'سفارش زیان‌ده در دامنه وجود ندارد.')]
        actions.sort(key=lambda x:-x[1])
        answer=('داده، «بیشترین افزایش سود قابل‌تحقق» را تعیین نمی‌کند. برای مقایسهٔ اندازهٔ مسائل، سناریوی یکسان **جبران ۱۰٪ از هر فشار ثبت‌شده با ثابت‌ماندن سایر اجزا** را نشان می‌دهم:\n\n' if kind=='action_sensitivity' else 'پیشنهادهای کاهش نشت سود بر اساس اندازهٔ فشارهای حسابداری ثبت‌شده:\n\n')
        for i,(label,amount,action) in enumerate(actions,1):
            answer+=str(i)+'. **'+label+'**: '+fmt(amount)+' واحد. '+action
            if kind=='action_sensitivity':answer+=' حساسیت حسابیِ جبران ۱۰٪: **'+fmt(amount*.1)+' واحد**.'
            answer+='\n\n';fact={'حوزه بررسی':label,'مبلغ فشار ثبت‌شده':amount,'پیشنهاد اقدام':action}
            if kind=='action_sensitivity':fact['افزایش سود در سناریوی فرضی جبران ده درصد']=amount*.1
            facts.append(fact)
        answer+='همچنین تخفیف‌های بالا با حاشیهٔ زیر هدف را با اسناد بهای کالا کنترل کنید. این مبالغ هم‌پوشانی دارند و نباید جمع شوند؛ اندازهٔ هزینه به معنی قابل‌حذف‌بودن آن نیست. سناریوها پیش‌بینی یا صرفه‌جویی تضمینی نیستند و آثار تقاضا، هزینهٔ اجرا و تورم را مدل نمی‌کنند. پیشنهادها فقط برای بررسی و تصمیم انسانی‌اند.'
        extra=shipping['evidence']+returns['evidence']+concentration['evidence']
    from calendar_utils import to_jalali
    display_start,display_end=(start,end) if 'میلادی' in normalized(question) else tuple(to_jalali(pd.Timestamp(d).date()) for d in (start,end))
    answer+='\n\nدامنه: کل فروشگاه؛ '+display_start+' تا '+display_end+(' میلادی' if 'میلادی' in normalized(question) else ' شمسی')+'؛ مبلغ‌ها به «واحد».'
    ev=assistant.finance._advanced_envelope('financial_recommendations',{'kind':kind,'start_date':start,'end_date':end,'product_ids':ids,'calculator_version':'recommendations_v1'}, {'facts':facts,'derived':derived,'effective_start':start,'effective_end':end})
    evidence=[ev]+extra
    return {'status':'answered','question':question,'answer':answer,'verified_facts':facts,'request_plan':FinancialRequest(start_date=start,end_date=end,product_ids=ids).as_dict(),'interpreter':'rules','evidence':evidence,'evidence_run_ids':[x['run_id'] for x in evidence],'provider':'Python','model':None,'response_mode':'local_calculation','notice':'پیشنهادهای مبتنی بر شواهد و سناریوهای مشخص پایتونی؛ فقط‌خواندنی؛ بدون مصرف API مدل.'}
