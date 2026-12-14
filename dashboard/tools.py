"""Read-only, month-level financial tools. No LLM or arbitrary SQL execution."""
from __future__ import annotations
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import uuid
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / 'data'
FIELDS = ['revenue','cogs','operating_cost','refund','recovered_cost','shipping_charge','profit','net_revenue','quantity']
FACTORS = [
    ('revenue','فروش پس از تخفیف، قبل از مرجوعی',1),
    ('cogs','بهای کالاهای فروخته‌شده',-1),
    ('operating_cost','هزینه‌های عملیاتی',-1),
    ('refund','بازپرداخت مرجوعی',-1),
    ('recovered_cost','بهای بازیافتی مرجوعی',1),
    ('shipping_charge','ارسال دریافتی از مشتری',1),
]

from order_tools import OrderToolsMixin

from discount_tools import DiscountToolsMixin

from advanced_tools import AdvancedToolsMixin
from product_tools import ProductToolsMixin

class FinancialTools(OrderToolsMixin, DiscountToolsMixin, AdvancedToolsMixin, ProductToolsMixin):
    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = Path(data_dir)
        raw = (self.data_dir / 'category_monthly.csv').read_bytes()
        manifest_raw = (self.data_dir / 'manifest.json').read_bytes()
        self.table_hash = sha256(raw).hexdigest()
        self.manifest_hash = sha256(manifest_raw).hexdigest()
        self.manifest = json.loads(manifest_raw.decode('utf-8'))
        from data_sources import resolve_manifest_sources
        self.manifest = resolve_manifest_sources(self.manifest,self.data_dir)
        self.frame = pd.read_csv(self.data_dir / 'category_monthly.csv')
        required = {'category_l1_id','month',*FIELDS}
        if not required.issubset(self.frame.columns):
            raise ValueError('جدول ماهانه ستون‌های لازم را ندارد.')
        if self.frame.duplicated(['category_l1_id','month']).any():
            raise ValueError('کلید دسته و ماه تکراری است.')
        if self.frame[list(required)].isna().any().any():
            raise ValueError('مقادیر ضروری جدول ماهانه خالی‌اند.')
        for column in FIELDS:
            if not pd.api.types.is_integer_dtype(self.frame[column]):
                raise ValueError(f'مبلغ یا تعداد باید عدد صحیح باشد: {column}')
        f = self.frame
        expected = f.revenue-f.cogs-f.operating_cost-f.refund+f.recovered_cost+f.shipping_charge
        if not expected.eq(f.profit).all() or not (f.revenue-f.refund).eq(f.net_revenue).all():
            raise ValueError('فرمول سود یا فروش خالص در جدول ماهانه تطابق ندارد.')

    def _summary(self, category_id, month):
        if not isinstance(month,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',month):
            raise ValueError('ماه را به شکل میلادی YYYY-MM وارد کنید؛ مانند 2025-11.')
        period = pd.Period(month, freq='M')
        if category_id is not None and (type(category_id) is not int or category_id not in self.frame.category_l1_id.unique()):
            raise ValueError('کد دسته نامعتبر است؛ عدد صحیح موجود در داده را وارد کنید.')
        selected = self.frame.loc[self.frame.month.eq(month)]
        if category_id is not None:
            selected = selected.loc[selected.category_l1_id.eq(category_id)]
        if selected.empty:
            raise ValueError('برای دسته و ماه انتخاب‌شده داده موجود نیست.')
        values = {col:int(selected[col].sum()) for col in FIELDS}
        first = pd.Timestamp(self.manifest['date_min']).date()
        last = pd.Timestamp(self.manifest['date_max']).date()
        complete = period.start_time.date() >= first and period.end_time.date() <= last
        values['margin_percent'] = values['profit']/values['net_revenue']*100 if values['net_revenue']>0 else None
        values['below_target'] = values['margin_percent'] < 15 if values['margin_percent'] is not None else None
        values['loss_making'] = values['profit'] < 0
        return {'category_id':category_id,'month':month,'complete_calendar_month':complete,**values}

    def _envelope(self, tool, filters, result):
        calculation = {'tool':tool,'filters':filters,'table_sha256':self.table_hash,
                       'manifest_sha256':self.manifest_hash,'formula_version':self.manifest['formula_version']}
        fingerprint = sha256(json.dumps(calculation,sort_keys=True).encode()).hexdigest()
        return {
            'tool':tool, 'run_id':str(uuid.uuid4()),'calculation_id':fingerprint,
            'executed_at_utc':datetime.now(timezone.utc).isoformat(),
            'filters':filters,'result':result,
            'provenance':{
                'table':'category_monthly.csv','table_sha256':self.table_hash,
                'manifest_sha256':self.manifest_hash,
                'formula_version':self.manifest['formula_version'],
                'profit_formula':self.manifest['profit_formula'],
                'margin_denominator':self.manifest['margin_denominator'],
                'unit':'واحد','calendar':'Gregorian','inflation_adjusted':False,
                'return_attribution':'order date',
                'source_files':self.manifest['sources'],
                'aggregation':'category_l1_id × Gregorian month',
                'data_prepared_at_utc':self.manifest['executed_at_utc'],
            },
            'limitations':[
                'سود مشارکتی است، نه سود خالص شرکت.',
                'مبلغ‌ها اسمی و بدون تعدیل تورمی‌اند.',
                'مرجوعی به ماه سفارش نسبت داده شده؛ انتهای بازه ممکن است نابالغ باشد.',
                'عوامل حسابداری، علت تجاری یا تقلب را به‌تنهایی اثبات نمی‌کنند.',
                'این ابزار ماهانه است؛ سفارش یا ردیف شاهد را از جدول تجمیعی استخراج نمی‌کند.',
            ],
        }

    def get_financial_summary(self, category_id, month):
        """category_id=None means all categories; months are Gregorian."""
        result=self._summary(category_id,month)
        return self._envelope('get_financial_summary',{'category_id':category_id,'month':month},result)

    def analyze_category_trend(self, category_id, start_month=None, end_month=None):
        """Monthly trend; totals include edge months, comparisons use full consecutive months."""
        if category_id is not None and (type(category_id) is not int or category_id not in self.frame.category_l1_id.unique()):
            raise ValueError('کد دسته نامعتبر است.')
        for value in [start_month,end_month]:
            if value is not None and (not isinstance(value,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',value)):
                raise ValueError('مرز بازه باید ماه میلادی YYYY-MM یا null باشد.')
        start=start_month or self.frame.month.min()
        end=end_month or self.frame.month.max()
        if start>end:
            raise ValueError('شروع بازه بعد از پایان آن است.')
        available=sorted(self.frame.month.unique())
        if start not in available or end not in available:
            raise ValueError('مرز بازه خارج از ماه‌های موجود در داده است.')
        records=[]
        missing=[]
        for period in pd.period_range(start,end,freq='M'):
            month=str(period)
            found=self.frame.loc[self.frame.month.eq(month)]
            if category_id is not None:
                found=found.loc[found.category_l1_id.eq(category_id)]
            if found.empty:
                missing.append(month)
                continue
            records.append(self._summary(category_id,month))
        if not records:
            raise ValueError('برای این بازه داده‌ای وجود ندارد.')
        revenue=sum(r['net_revenue'] for r in records)
        profit=sum(r['profit'] for r in records)
        margin=profit/revenue*100 if revenue>0 else None
        complete=[r for r in records if r['complete_calendar_month']]
        comparable=[r for r in complete if r['margin_percent'] is not None]
        weak=[r for r in comparable if r['margin_percent']<15]
        weak_months=[{'month':r['month'],'margin_percent':r['margin_percent'],'profit':r['profit']} for r in weak]
        negative=[r['month'] for r in records if r['profit']<0]
        changes=[]
        for before,after in zip(records,records[1:]):
            if not (before['complete_calendar_month'] and after['complete_calendar_month']
                    and pd.Period(after['month'],'M')==pd.Period(before['month'],'M')+1):
                continue
            changes.append({'before_month':before['month'],'after_month':after['month'],
                'net_revenue_change':after['net_revenue']-before['net_revenue'],
                'profit_change':after['profit']-before['profit'],
                'sales_up_profit_down':after['net_revenue']>before['net_revenue'] and after['profit']<before['profit']})
        repeated=[]
        for month_num in range(1,13):
            matches=[r for r in weak if int(r['month'][-2:])==month_num]
            if len({r['month'][:4] for r in matches})>=2:
                repeated.append({'calendar_month':month_num,'observed_months':[r['month'] for r in matches],
                                 'interpretation':'تکرار مشاهده‌شده؛ نه اثبات الگوی فصلی یا علت تجاری'})
        filters={'category_id':category_id,'start_month':start,'end_month':end}
        worst=min(comparable,key=lambda r:r['margin_percent']) if comparable else None
        best=max(comparable,key=lambda r:r['margin_percent']) if comparable else None
        total_status=('حاشیهٔ سود قابل‌محاسبه نیست' if margin is None else
            'زیان‌ده' if profit<0 else 'زیر هدف ۱۵٪' if margin<15 else 'بالاتر یا برابر هدف ۱۵٪')
        category_label='کل فروشگاه' if category_id is None else f'دستهٔ {category_id}'
        findings=[f"محدودهٔ تحلیل: {category_label}، ماه‌های میلادی {start} تا {end}؛ تمام ماه‌های دارای داده در جمع کل لحاظ شده‌اند."]
        findings.append(f"فروش خالص {revenue:,} و سود مشارکتی {profit:,} واحد است." )
        if margin is not None:
            findings.append(f"حاشیهٔ سود کل {margin:.2f}٪ است؛ وضعیت کل: {total_status}.")
        findings.append(f"تعداد ماه‌های دارای سود منفی در دادهٔ انتخاب‌شده: {len(negative)}؛ تعداد ماه‌های کامل زیر هدف: {len(weak)}.")
        if worst:
            findings.append(f"کمترین حاشیهٔ سود میان ماه‌های کامل، در {worst['month']} با {worst['margin_percent']:.2f}٪ مشاهده شد.")
        if repeated:
            findings.append('افت زیر هدف در ماه‌های تقویمی مشابه بیش از یک سال تکرار شده؛ علت آن هنوز اثبات نشده است.')
        recommendations=[]
        if weak:
            recommendations.append('ماه‌های کامل زیر هدف را در جدول ماهانه انتخاب و با ماه‌های هم‌نام سال دیگر یا دورهٔ مناسب مقایسه کنید؛ تخفیف، ترکیب کالا، هزینه‌ها و اثر خالص مرجوعی را جدا بررسی کنید.')
        if any(x['sales_up_profit_down'] for x in changes):
            recommendations.append('برای موارد فروش بیشتر و سود کمتر، ابزار explain_profit_change را با همان دسته و دو ماه مشخص اجرا کنید.')
        recommendations.append('حاشیهٔ سود کل را به همهٔ ماه‌ها یا سفارش‌ها تعمیم ندهید؛ علت افزایش بها یا افت سود بدون تجزیهٔ عوامل قطعی نیست.')
        result={'analysis_type':'category_monthly_trend','category_id':category_id,
            'start_month':start,'end_month':end,'net_revenue':revenue,'profit':profit,
            'margin_percent':margin,'overall_status':total_status,
            'observed_months':len(records),'complete_months':len(complete),
            'partial_months':[r['month'] for r in records if not r['complete_calendar_month']],
            'missing_months':missing,'negative_profit_months':negative,
            'below_target_months':weak_months,'repeated_below_target_calendar_months':repeated,
            'worst_complete_month':worst,'best_complete_month':best,
            'monthly':records,'consecutive_changes':changes,
            'confirmed_findings_fa':findings,'recommended_checks_fa':recommendations,
            'caution':'این ابزار روند را توصیف می‌کند و علت تغییر هزینه، تخفیف یا سود را بدون ابزار تجزیهٔ عوامل تعیین نمی‌کند.'}
        assessments=[]
        components=[('cogs','بهای کالا',-1),('operating_cost','هزینه‌های عملیاتی',-1),
                    ('recovered_cost','بهای بازیافتی مرجوعی',1),('shipping_charge','ارسال دریافتی',1)]
        for target in weak:
            peers=[x for x in complete if x['month']!=target['month']]
            denominator=sum(x['net_revenue'] for x in peers)
            if denominator<=0 or target['net_revenue']<=0:
                continue
            reference_margin=sum(x['profit'] for x in peers)/denominator*100
            effects=[]
            for field,label,sign in components:
                current=target[field]/target['net_revenue']*100
                reference=sum(x[field] for x in peers)/denominator*100
                effects.append({'component':field,'label_fa':label,'current_percent':current,
                    'reference_percent':reference,'margin_effect_pp':sign*(current-reference)})
            difference=target['margin_percent']-reference_margin
            assessments.append({'month':target['month'],'reference_months':[x['month'] for x in peers],
                'reference_method':'حاشیهٔ تجمیعی تمام ماه‌های کامل دیگر در همین دامنه؛ مبنای توصیفی و نه کنترل علّی',
                'reference_margin_percent':reference_margin,'margin_difference_pp':difference,
                'factors':effects,'residual_pp':difference-sum(x['margin_effect_pp'] for x in effects),
                'status':'زیان‌ده' if target['profit']<0 else 'سود مثبت، زیر آستانهٔ فرضی',
                'limitations':'بازپرداخت در فروش خالصِ مخرج لحاظ شده است و اثر مستقل جداگانه ندارد؛ سهم تخفیف، ترکیب کالا، تورم و علت تجاری با این تجزیه اثبات نمی‌شود.'})
        result['margin_assessments']=assessments
        return self._envelope('analyze_category_trend',filters,result)

    def _compare(self, category_id, before_month, after_month, allow_partial):
        before=self._summary(category_id,before_month)
        after=self._summary(category_id,after_month)
        if before_month>=after_month:
            raise ValueError('ماه مقایسه باید بعد از ماه مبنا باشد.')
        if type(allow_partial) is not bool:
            raise ValueError('allow_partial باید مقدار منطقی باشد.')
        if not allow_partial and not (before['complete_calendar_month'] and after['complete_calendar_month']):
            raise ValueError('ماه ناقص برای مقایسه مجاز نیست؛ در صورت نیاز allow_partial=True را صریح تنظیم کنید.')
        changes={col:after[col]-before[col] for col in FIELDS}
        changes['margin_percentage_points']=(after['margin_percent']-before['margin_percent']
            if before['margin_percent'] is not None and after['margin_percent'] is not None else None)
        return {'before':before,'after':after,'changes':changes,
                'sales_up_profit_down':changes['net_revenue']>0 and changes['profit']<0,
                'partial_month_comparison':not (before['complete_calendar_month'] and after['complete_calendar_month'])}

    def compare_periods(self, category_id, before_month, after_month, allow_partial=False):
        result=self._compare(category_id,before_month,after_month,allow_partial)
        return self._envelope('compare_periods',dict(category_id=category_id,before_month=before_month,
            after_month=after_month,allow_partial=allow_partial),result)

    def explain_profit_change(self, category_id, before_month, after_month, allow_partial=False):
        result=self._compare(category_id,before_month,after_month,allow_partial)
        factors=[]
        for column,label,sign in FACTORS:
            before,after=result['before'][column],result['after'][column]
            factors.append({'component':column,'label_fa':label,'before':before,'after':after,
                            'amount_change':after-before,'profit_effect':sign*(after-before)})
        total=sum(x['profit_effect'] for x in factors)
        residual=result['changes']['profit']-total
        if residual:
            raise ValueError('جمع اثر عوامل با تغییر سود برابر نیست.')
        negatives=[f for f in factors if f['profit_effect']<0]
        effects={f['component']:f['profit_effect'] for f in factors}
        grouped=[
            {'component':'revenue','label_fa':'فروش قبل از بازپرداخت','profit_effect':effects['revenue']},
            {'component':'cogs','label_fa':'بهای کالاهای فروخته‌شده','profit_effect':effects['cogs']},
            {'component':'operating_cost','label_fa':'هزینه‌های عملیاتی','profit_effect':effects['operating_cost']},
            {'component':'returns_net','label_fa':'اثر خالص مرجوعی','profit_effect':effects['refund']+effects['recovered_cost']},
            {'component':'shipping_charge','label_fa':'ارسال دریافتی','profit_effect':effects['shipping_charge']},
        ]
        if sum(f['profit_effect'] for f in grouped)!=total:
            raise ValueError('جمع عوامل تجمیع‌شده تطابق ندارد.')
        grouped_negatives=sorted([f for f in grouped if f['profit_effect']<0],key=lambda f:f['profit_effect'])
        actions={
            'cogs':('تفکیک افزایش بهای کالا','برای هر کالا، تعداد فروش و میانگین بهای واحد را در دو ماه مقایسه کنید؛ سپس سهم تغییر ترکیب کالاها را بررسی کنید.',
                    'افزایش بهای کل به‌تنهایی افزایش قیمت خرید هر واحد را اثبات نمی‌کند.'),
            'operating_cost':('تفکیک هزینه‌های عملیاتی','ارسال، کارمزد پرداخت و بازاریابی را در سطح سفارش و با تسهیم معتبر مقایسه کنید.',
                    'از مبلغ تکرارشدهٔ سفارش در سطح اقلام جمع مستقیم نگیرید.'),
            'returns_net':('بررسی مرجوعی و بازیافت بها','بازپرداخت، تعداد مرجوعی، نسبت بازگشت به انبار و بهای بازیافتی را همراه هم بررسی کنید.',
                    'علت خرابی یا هزینهٔ حمل برگشت در داده موجود نیست.'),
            'shipping_charge':('بررسی پوشش هزینهٔ ارسال','سهم سفارش‌های با ارسال رایگان و ارسال دریافتی به‌ازای سفارش را کنار هزینهٔ واقعی ارسال مقایسه کنید.',
                    'کاهش دریافتی به‌تنهایی افزایش هزینهٔ ارسال را اثبات نمی‌کند.'),
            'revenue':('تفکیک تغییر مبلغ فروش','تعداد فروش، قیمت فروش پس از تخفیف و ترکیب کالاها را در دو دوره مقایسه کنید.',
                    'تغییر مبلغ فروش به‌تنهایی اثر علّی تخفیف یا رفتار مشتری را نشان نمی‌دهد.'),
        }
        priorities=[]
        for index,driver in enumerate(grouped_negatives[:2],1):
            title,action,caution=actions[driver['component']]
            priorities.append({'priority':index,'component':driver['component'],'title':title,
                'profit_effect':driver['profit_effect'],'recommended_check':action,'caution':caution})
        result.update(factors=factors,bridge_total=total,bridge_residual=residual,
            largest_negative_factor=min(negatives,key=lambda f:f['profit_effect']) if negatives else None,
            analysis={'grouped_effects':grouped,'negative_drivers_ranked':grouped_negatives,
                'positive_effects_total':sum(f['profit_effect'] for f in grouped if f['profit_effect']>0),
                'negative_effects_total':sum(f['profit_effect'] for f in grouped if f['profit_effect']<0),
                'returns_net_effect':effects['refund']+effects['recovered_cost'],
                'priorities':priorities,'interpretation':'accounting_decomposition_not_causal_proof'})
        return self._envelope('explain_profit_change',dict(category_id=category_id,before_month=before_month,
            after_month=after_month,allow_partial=allow_partial),result)

# Public functions for later tool calling. Instantiation checks the current files.
def get_financial_summary(category_id, month):
    return FinancialTools().get_financial_summary(category_id,month)

def compare_periods(category_id,before_month,after_month,allow_partial=False):
    return FinancialTools().compare_periods(category_id,before_month,after_month,allow_partial)

def explain_profit_change(category_id,before_month,after_month,allow_partial=False):
    return FinancialTools().explain_profit_change(category_id,before_month,after_month,allow_partial)

def analyze_category_trend(category_id,start_month=None,end_month=None):
    return FinancialTools().analyze_category_trend(category_id,start_month,end_month)
