"""Deterministic, scoped leakage and review reports. No model or financial writes."""
import hashlib,json,math
import pandas as pd
from finance import bridge

RULES={'formula':'مغایرت فرمول سود','loss':'سود مشارکتی منفی','margin':'حاشیهٔ سود کمتر از هدف','net':'فروش خالص غیرمثبت','refund':'بازپرداخت بیشتر از فروش'}
COMPONENTS=['revenue','cogs','operating_cost','refund','recovered_cost','shipping_charge']

def scope_key(start,end,categories,signature=()):
    raw=json.dumps([str(start),str(end),sorted(map(int,categories)),signature],ensure_ascii=False,default=str)
    return hashlib.sha256(raw.encode()).hexdigest()

def validate_scope(frame):
    required={'order_id','net_revenue','profit'}
    if not required<=set(frame):raise ValueError('ستون‌های ضروری گزارش موجود نیستند.')
    if frame.order_id.duplicated().any():raise ValueError('گزارش باید یک ردیف به‌ازای هر سفارش یا سهم دسته‌های منتخب آن داشته باشد.')
    if frame[list(required)].isna().any().any():raise ValueError('مقدار ضروری گزارش خالی است.')

def leakage_report(scope,partial=False,target=15):
    validate_scope(scope)
    negative=scope.loc[scope.profit.lt(0)].sort_values(['profit','order_id'],kind='stable')
    positive=scope.loc[scope.profit.gt(0)]
    loss=int(-negative.profit.sum());gross_positive=int(positive.profit.sum());net=int(scope.profit.sum())
    if gross_positive-loss!=net:raise ValueError('تطبیق سود مثبت و زیان با سود کل ناموفق بود.')
    margin=scope.profit.div(scope.net_revenue.where(scope.net_revenue>0)).mul(100)
    low=scope.profit.ge(0)&scope.net_revenue.gt(0)&margin.lt(target)
    count=math.ceil(len(negative)*.1) if len(negative) else 0
    result=dict(orders=len(scope),negative_orders=len(negative),loss_amount=loss,positive_profit=gross_positive,net_profit=net,
        loss_percent_positive=100*loss/gross_positive if gross_positive else None,low_margin_orders=int(low.sum()),
        top_loss_orders=count,top_loss_amount=int(-negative.head(count).profit.sum()),
        top_loss_share_percent=float(-negative.head(count).profit.sum()/loss*100) if loss else None,
        scope='selected_category_contribution' if partial else 'whole_orders',target=target)
    if not partial:
        if {'shipping_cost','shipping_charge'}<=set(scope):
            gap=scope.shipping_cost-scope.shipping_charge
            result.update(shipping_cost=int(scope.shipping_cost.sum()),shipping_paid=int(scope.shipping_charge.sum()),
                shipping_net_gap=int(gap.sum()),shipping_gross_shortfall=int(gap.clip(lower=0).sum()),shipping_surplus=int((-gap).clip(lower=0).sum()))
        if {'refund','recovered_cost'}<=set(scope):result.update(refund=int(scope.refund.sum()),recovered_cost=int(scope.recovered_cost.sum()),return_net_pressure=int((scope.refund-scope.recovered_cost).sum()))
    return result

def suspicious_orders(scope,partial=False,target=15):
    validate_scope(scope)
    margin=scope.profit.div(scope.net_revenue.where(scope.net_revenue>0)).mul(100)
    masks={'loss':scope.profit.lt(0),'margin':scope.profit.ge(0)&scope.net_revenue.gt(0)&margin.lt(target),'net':scope.net_revenue.le(0)}
    if not partial and set(COMPONENTS+['allocated_shipping_charge'])<=set(scope):
        expected=scope.revenue-scope.cogs-scope.operating_cost-scope.refund+scope.recovered_cost+scope.allocated_shipping_charge
        masks['formula']=scope.profit.ne(expected);masks['refund']=scope.refund.gt(scope.revenue)
    flags=pd.DataFrame(masks,index=scope.index)
    out=scope.loc[flags.any(axis=1),['order_id','order_datetime','net_revenue','profit']].copy()
    out['margin_percent']=margin.loc[out.index]
    out['reason']='';out['rule_codes']=''
    for code in ('formula','refund','net','loss','margin'):
        if code not in flags:continue
        selected=out.index[flags.loc[out.index,code]]
        out.loc[selected,'reason']+=RULES[code]+'؛ '
        out.loc[selected,'rule_codes']+=code+','
    out['reason']=out.reason.str.rstrip('؛ ')
    out['loss_amount']=(-out.profit).clip(lower=0)
    out['priority']=0
    for code,value in [('margin',1),('net',2),('loss',3),('refund',4),('formula',5)]:
        if code in flags:out.loc[flags.loc[out.index,code],'priority']=value
    return out.sort_values(['priority','loss_amount','order_id'],ascending=[False,False,True],kind='stable'),list(masks)

def complete_months(monthly,start,end,date_min,date_max):
    lower=max(pd.Timestamp(start).date(),pd.Timestamp(date_min).date());upper=min(pd.Timestamp(end).date(),pd.Timestamp(date_max).date())
    return sorted(m for m in monthly.month.unique() if pd.Period(m,'M').start_time.date()>=lower and pd.Period(m,'M').end_time.date()<=upper)

def cause_report(monthly,categories,before_month,after_month):
    if before_month>=after_month:raise ValueError('دورهٔ مقایسه باید بعد از دورهٔ مبنا باشد.')
    selected=monthly.loc[monthly.category_l1_id.isin(categories)]
    if selected.duplicated(['category_l1_id','month']).any():raise ValueError('کلید دسته و ماه در منبع تکراری است.')
    records=[]
    for month in (before_month,after_month):
        rows=selected.loc[selected.month.eq(month)]
        if rows.empty or set(rows.category_l1_id)!=set(categories):raise ValueError('پوشش کامل دسته‌های منتخب در هر دو ماه موجود نیست.')
        record={k:int(rows[k].sum()) for k in [*COMPONENTS,'profit','net_revenue']}
        expected=record['revenue']-record['cogs']-record['operating_cost']-record['refund']+record['recovered_cost']+record['shipping_charge']
        if record['profit']!=expected or record['net_revenue']!=record['revenue']-record['refund']:raise ValueError('فرمول گزارش ماهانه معتبر نیست.')
        records.append(record)
    factors,delta=bridge(*records)
    return dict(before_month=before_month,after_month=after_month,before=records[0],after=records[1],factors=factors.to_dict('records'),
        profit_change=delta,sales_change=records[1]['net_revenue']-records[0]['net_revenue'],residual=delta-int(factors['اثر بر سود'].sum()))

def default_pair(monthly,categories,months):
    if len(months)<2:return None
    selected=monthly.loc[monthly.category_l1_id.isin(categories)&monthly.month.isin(months)].groupby('month')[['net_revenue','profit']].sum().sort_index()
    for before,after in reversed(list(zip(months,months[1:]))):
        if pd.Period(after,'M').ordinal-pd.Period(before,'M').ordinal!=1:continue
        if selected.loc[after,'net_revenue']>selected.loc[before,'net_revenue'] and selected.loc[after,'profit']<selected.loc[before,'profit']:return before,after
    return months[-2],months[-1]

def corrective_actions(leakage,cause=None):
    actions=[]
    def add(title,amount,reason,action,caution):actions.append(dict(title=title,amount=int(amount),reason=reason,action=action,caution=caution))
    if cause:
        for row in sorted(cause['factors'],key=lambda x:x['اثر بر سود']):
            effect=row['اثر بر سود']
            if effect>=0:continue
            name=row['عامل']
            recommendations={
                'بهای کالا':('تعداد فروش، ترکیب کالا و بهای میانگین واحد را تفکیک و اسناد خرید کالاهای مؤثر را بررسی کنید.','افزایش بهای کل به‌تنهایی افزایش قیمت خرید هر واحد را اثبات نمی‌کند.'),
                'هزینه‌های عملیاتی':('هزینهٔ ارسال، کارمزد و بازاریابی هر سفارش را جدا بررسی کنید.','بزرگی هزینه به معنی قابل حذف بودن آن نیست.'),
                'بازپرداخت مرجوعی':('کالاهای مرجوعی و اسناد بازپرداخت و بازگشت به انبار را کنترل کنید.','علت مرجوعی در داده موجود نیست.'),
                'بهای بازیافتی':('تعداد بازگشته به انبار و بهای بازیافتی را در دو دوره تطبیق دهید.','بازگشت به انبار معادل تأیید فروش مجدد نیست.'),
                'ارسال دریافتی':('پوشش هزینهٔ ارسال و سهم سفارش‌های دارای ارسال رایگان را بررسی کنید.','ارسال دریافتی، هزینهٔ فروشگاه نیست.'),
                'فروش پس از تخفیف':('تعداد فروش، قیمت مؤثر و ترکیب کالاها و تخفیف‌ها را مقایسه کنید.','تغییر فروش به‌تنهایی اثر علّی تخفیف را اثبات نمی‌کند.')}
            action,caution=recommendations[name]
            add('بررسی '+name,-effect,'اثر کاهندهٔ ثبت‌شده بر تغییر سود',action,caution)
        return actions
    if leakage['negative_orders']:
        add('اولویت بررسی سفارش‌های زیان‌ده',leakage['loss_amount'],'مجموع زیان موارد دارای سود منفی',
            'از '+str(leakage['top_loss_orders'])+' موردِ زیان‌ده‌تر شروع کنید و اجزای سود، بهای کالا و تخفیف را کنترل کنید.','زیان این سفارش‌ها با زیان خالص کل فروشگاه متفاوت است.')
    if leakage.get('shipping_net_gap',0)>0:
        add('بازبینی پوشش هزینهٔ ارسال',leakage['shipping_net_gap'],'هزینهٔ ارسال منهای مبلغ دریافتی مشتری',
            'کسری ارسال را بر اساس مبلغ سبد و سود سفارش بررسی کنید؛ سپس سیاست پوشش ارسال را با آزمون محدود بسنجید.','این هزینه قبلاً در سود لحاظ شده و دوباره کسر نمی‌شود.')
    if leakage.get('return_net_pressure',0)>0:
        add('بررسی بازپرداخت و بهای بازیافتی',leakage['return_net_pressure'],'بازپرداخت منهای بهای بازیافتی مرجوعی',
            'اسناد بازپرداخت و وضعیت بازگشت به انبار کالاهای پرمرجوعی را کنترل کنید.','مبالغ فشار با زیان سفارش‌ها هم‌پوشانی دارند و نباید جمع شوند.')
    return actions
