"""Typed, bounded requests. Language interpretation never executes financial math."""
from dataclasses import dataclass,asdict,field
import re
import pandas as pd

DIMENSIONS=('store','month','product','category','order','province','city','customer','age_group','gender','brand','supplier','campaign','discount_band')
METRICS=('net_revenue','revenue','profit','margin_percent','quantity','net_quantity','order_count','customer_count','discount_amount','weighted_discount_percent','loss_amount','risky_line_count','discounted_lines','refund_quantity_percent','refund','recovered_cost','cogs','operating_cost','shipping_charge','returned_quantity')
CONDITIONS=('profit_negative','profit_nonnegative','margin_below_target','sales_above_average','sales_up_profit_down','has_loss_lines','has_risky_lines','margin_below_scope','profit_below_average','sales_below_average','margin_above_scope','weighted_discount_high','profit_change_negative','sales_change_positive')
OPERATIONS=('rank','report','explain_change','compare_windows','discount_risk','suspicious_orders','clarify')

def normalized(text):
    text=text.replace('ي','ی').replace('ك','ک').replace('\u200c',' ')
    # Persian ezafe and optional Arabic vowel marks do not change the query.
    text=re.sub(r'[\u064b-\u065f\u0670]', '', text)
    # Only spelling aliases: never rewrite ambiguous «زیاده» as «زیان‌ده».
    for pattern,replacement in ((r'\bماهایی\b','ماه هایی'),(r'\bماها\b','ماه ها'),(r'\bماههای\b','ماه های'),(r'\bسفارشات\b','سفارش ها'),(r'\bزیانده\b','زیان ده'),(r'\bسودمنفی\b','سود منفی'),(r'\bبیش\s+ترین\b','بیشترین'),(r'\bکم\s+ترین\b','کمترین')):
        text=re.sub(pattern,replacement,text)
    text=re.sub(r'سود\s*د\s*[اآ]?\s*ه\s*ی','سوددهی',text)
    text=text.replace('سودآوری','سوددهی').replace('سوداوری','سوددهی')
    return ' '.join(text.replace('٫','.').translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')).split())

def margin_literal(text):
    return re.search(r'حاشیه\s*(?:سود\s*)?(?:شان|شون|ش|آنها|آن ها)?\s*(?:زیر|کمتر از)\s*(\d+(?:\.\d+)?)\s*(?:٪|درصد)',normalized(text))

@dataclass(frozen=True)
class FinancialRequest:
    operation:str='report'
    dimension:str='store'
    metric:str='net_revenue'
    start_date:str|None=None
    end_date:str|None=None
    category_ids:list=field(default_factory=list)
    product_ids:list=field(default_factory=list)
    conditions:list=field(default_factory=list)
    direction:str='desc'
    limit:int=5
    before_month:str|None=None
    after_month:str|None=None
    clarification:str=''
    province_ids:list=field(default_factory=list)
    city_ids:list=field(default_factory=list)
    customer_ids:list=field(default_factory=list)
    age_min:int|None=None
    age_max:int|None=None
    genders:list=field(default_factory=list)
    secondary_dimension:str|None=None
    rank_within_secondary:bool=False
    brand_ids:list=field(default_factory=list)
    supplier_ids:list=field(default_factory=list)
    campaign_ids:list=field(default_factory=list)
    discount_analysis:bool=False
    discount_state:str='all'
    discount_min:float|None=None
    discount_max:float|None=None
    discount_min_exclusive:bool=False
    discount_max_exclusive:bool=False
    before_start:str|None=None
    before_end:str|None=None
    after_start:str|None=None
    after_end:str|None=None
    comparison_calendar:str='gregorian'
    reference_date:str|None=None
    display_calendar:str='native'
    margin_threshold:float=15.0

    def checked(self):
        if type(self.margin_threshold) not in (int,float) or not 0<=self.margin_threshold<=100:
            raise ValueError('آستانه حاشیه باید عدد متناهی بین صفر و صد باشد.')
        for value in (self.discount_analysis,self.discount_min_exclusive,self.discount_max_exclusive):
            if type(value) is not bool:raise ValueError('گزینهٔ تحلیل تخفیف معتبر نیست.')
        if self.discount_state not in ('all','discounted','none'):raise ValueError('نوع فیلتر تخفیف نامعتبر است.')
        for value in (self.discount_min,self.discount_max):
            if value is not None and (type(value) not in (int,float) or not 0<=value<=100):raise ValueError('درصد تخفیف باید بین صفر و صد باشد.')
        if self.discount_min is not None and self.discount_max is not None and self.discount_min>self.discount_max:raise ValueError('بازهٔ تخفیف معکوس است.')
        discount_metric=self.metric in ('discount_amount','weighted_discount_percent','loss_amount','risky_line_count','discounted_lines','refund_quantity_percent')
        if not self.discount_analysis and (discount_metric or self.discount_state!='all' or self.discount_min is not None or self.discount_max is not None or 'discount_band' in (self.dimension,self.secondary_dimension) or set(self.conditions)&{'has_loss_lines','has_risky_lines'}):
            raise ValueError('این معیار یا فیلتر به فعال بودن تحلیل تخفیف نیاز دارد.')
        if not isinstance(self.clarification,str) or len(self.clarification)>1000:
            raise ValueError('متن رفع ابهام معتبر نیست.')
        if self.operation not in OPERATIONS or self.dimension not in DIMENSIONS or self.metric not in METRICS:
            raise ValueError('نوع درخواست یا معیار در فهرست مجاز نیست.')
        if self.direction not in ('asc','desc') or type(self.limit) is not int or not 1<=self.limit<=50:
            raise ValueError('ترتیب یا تعداد نمایش معتبر نیست.')
        for values in (self.province_ids,self.city_ids,self.customer_ids,self.brand_ids,self.supplier_ids,self.campaign_ids):
            if not isinstance(values,list) or any(type(x) is not int or x<1 for x in values):raise ValueError('شناسهٔ مکان یا مشتری نامعتبر است.')
        for age in (self.age_min,self.age_max):
            if age is not None and (type(age) is not int or not 0<=age<=120):raise ValueError('مرز سن باید عدد صحیح بین صفر و ۱۲۰ باشد.')
        if self.age_min is not None and self.age_max is not None and self.age_min>self.age_max:raise ValueError('بازهٔ سنی معکوس است.')
        if not isinstance(self.genders,list) or any(x not in ('F','M') for x in self.genders):raise ValueError('فیلتر جنسیت نامعتبر است.')
        if self.secondary_dimension is not None and (self.secondary_dimension not in DIMENSIONS or self.secondary_dimension in (self.dimension,'store','order','customer')):
            raise ValueError('گروه‌بندی دوم معتبر نیست.')
        if self.dimension=='store' and self.secondary_dimension:raise ValueError('برای تفکیک کل فروشگاه، گروه موردنظر را به عنوان گروه‌بندی اصلی انتخاب کنید.')
        if type(self.rank_within_secondary) is not bool or (self.rank_within_secondary and (self.operation!='rank' or not self.secondary_dimension or self.limit>5)):
            raise ValueError('رتبه‌بندی در هر گروه حداکثر پنج مورد در هر گروه است.')
        for values in (self.category_ids,self.product_ids,self.conditions):
            if not isinstance(values,list):raise ValueError('فیلترها باید فهرست باشند.')
        if any(type(x) is not int or x not in range(1,8) for x in self.category_ids):raise ValueError('دسته نامعتبر است.')
        if any(type(x) is not int or x<1 for x in self.product_ids):raise ValueError('کد کالا نامعتبر است.')
        if any(x not in CONDITIONS for x in self.conditions):raise ValueError('شرط مالی نامعتبر است.')
        if 'weighted_discount_high' in self.conditions and (self.discount_min is not None or self.discount_max is not None or self.discount_state!='all'):
            raise ValueError('شرط نرخ وزنی تخفیف بعد از تجمیع است؛ نباید هم‌زمان ردیف‌ها را با نرخ یا وضعیت تخفیف حذف کرد.')
        if 'profit_negative' in self.conditions and 'profit_nonnegative' in self.conditions:raise ValueError('شرط‌های سود با یکدیگر ناسازگارند.')
        if 'sales_up_profit_down' in self.conditions and self.dimension!='month':raise ValueError('تغییر ماهانه فقط با گروه‌بندی ماه معتبر است.')
        if 'sales_up_profit_down' in self.conditions and self.secondary_dimension:raise ValueError('مقایسهٔ ماه قبل فعلاً یک گروه‌بندی دارد.')
        for value in (self.start_date,self.end_date):
            if value is not None:
                if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('تاریخ باید روز میلادی باشد.')
                pd.Timestamp(value)
        if bool(self.start_date)!=bool(self.end_date):raise ValueError('هر دو مرز بازه لازم است.')
        if self.start_date and self.start_date>self.end_date:raise ValueError('شروع بازه پس از پایان است.')
        if self.operation=='explain_change':
            for value in (self.before_month,self.after_month):
                if not isinstance(value,str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',value):raise ValueError('برای تحلیل علت، دو ماه میلادی مشخص لازم است.')
            if self.before_month>=self.after_month:raise ValueError('ماه مبنا باید زودتر باشد.')
        if self.display_calendar not in ('native','gregorian','jalali'):raise ValueError('تقویم نمایش نامعتبر است.')
        if self.comparison_calendar not in ('gregorian','jalali'):raise ValueError('تقویم مقایسه نامعتبر است.')
        if self.operation=='compare_windows':
            for value in (self.before_start,self.before_end,self.after_start,self.after_end):
                if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('برای مقایسه چهار مرز روز میلادی لازم است.')
                pd.Timestamp(value)
            if not self.before_start<=self.before_end<self.after_start<=self.after_end:raise ValueError('دو بازه باید مرتب و بدون هم‌پوشانی باشند.')
            if self.dimension!='store' or self.secondary_dimension or self.conditions:raise ValueError('این مقایسه دو دامنهٔ تجمیعی با فیلتر یکسان می‌خواهد؛ گروه‌بندی یا شرط نتیجه را حذف کنید.')
        if self.reference_date is not None:
            if not isinstance(self.reference_date,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',self.reference_date):raise ValueError('تاریخ مرجع نامعتبر است.')
            pd.Timestamp(self.reference_date)
        return self

    def as_dict(self):return asdict(self)

def expected_dimension(question):
    text=normalized(question)
    found=[]
    patterns={'month':r'(چه|کدام)\s*ماه|ماه\s*ها(?:ی|یی)?|روند|ماهانه',
              'product':r'(چه|کدام)\s*(کالا|محصول)|(?:کالا|محصول)\s*های|پرفروش\s*ترین\s*(کالا|محصول)',
              'category':r'(چه|کدام)\s*دسته|دسته\s*های',
              'order':r'(چه|کدام)\s*سفارش|سفارش\s*های',
              'province':r'(چه|کدام)\s*استان|استان\s*ها',
              'city':r'(چه|کدام)\s*شهر|شهر\s*ها',
              'customer':r'(چه|کدام)\s*(مشتری|افراد)|مشتری\s*ها',
              'age_group':r'(چه|کدام)\s*(بازه|گروه)\s*سنی',
              'gender':r'به تفکیک جنسیت|(?:چه|کدام)\s*جنسیت',
              'brand':r'(چه|کدام)\s*برند|برند\s*ها',
              'supplier':r'(چه|کدام)\s*ت[اأ]مین کننده|ت[اأ]مین کننده\s*ها',
              'campaign':r'(چه|کدام)\s*کمپین|کمپین\s*ها'}
    for dimension,pattern in patterns.items():
        if re.search(pattern,text):found.append(dimension)
    return found[0] if len(found)==1 else None

def explicit_ids(text,word):
    return [int(x) for x in re.findall(word+r'[ٔ\s]*(\d+)\b(?!\s*(?:درصد|٪|%))',text)]

def compile_named_gregorian_months(question):
    text=normalized(question)
    names=['ژانویه','فوریه','مارس','آوریل','مه','ژوئن','ژوئیه','اوت','سپتامبر','اکتبر','نوامبر','دسامبر']
    for number,name in enumerate(names,1):
        text=re.sub(r'\b'+name+r'\s+(20\d{2})\b',lambda m:m[1]+'-'+f'{number:02}',text)
    return text

def parse_clear_request(question):
    """Handle clear requests; do not guess unsupported filters or missing periods."""
    text=compile_named_gregorian_months(question)
    if not text:return FinancialRequest(operation='clarify',clarification='سؤال مالی را بنویسید.')
    named_products=explicit_ids(text,'(?:کالا|محصول)(?:ی)?')
    if named_products and any(x in text for x in ('چرا','علت')) and not re.search(r'\d{4}[-/]\d{2}|ماه|سال|امروز|دیروز|ژانویه|فوریه|مارس|آوریل|مه |ژوئن|ژوئیه|اوت|سپتامبر|اکتبر|نوامبر|دسامبر|فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|بهمن|اسفند',text):
        return FinancialRequest(operation='clarify',product_ids=named_products,clarification='برای بررسی علت کاهش سود کالای '+str(named_products[0])+'، دو دورهٔ مقایسه را مشخص کنید؛ مثلاً اکتبر ۲۰۲۵ و نوامبر ۲۰۲۵. بدون تعیین دوره، هنوز کاهش سود را تأیید نکرده‌ام و علتی نسبت نمی‌دهم.')
    from temporal_request import parse_temporal_request
    temporal=parse_temporal_request(text)
    if temporal is not None:return temporal
    if 'تخفیف' in text and any(word in text for word in ('کد تخفیف','ووچر','تخفیف بهینه','بهترین درصد','چقدر تخفیف بد','اگر','می صرفه','میصرفه','سود بدون تخفیف')):
        return FinancialRequest(operation='clarify',clarification='می‌توانم تخفیف ثبت‌شده، سود، زیان و مرجوعی را تحلیل کنم؛ کد مستقل تخفیف و دادهٔ اثر تغییر قیمت بر تقاضا نداریم و تخفیف بهینه یا سود فرضی را قطعی محاسبه نمی‌کنم.')
    threshold=margin_literal(text)
    if any(x in text for x in ('همان','همین','قبلی','اون','آن کالا','این کالا','این دسته')):return None
    if explicit_ids(text,'سفارش'):
        return FinancialRequest(operation='clarify',clarification='گزارش یک شمارهٔ سفارش مشخص هنوز در این مسیر فعال نیست؛ می‌توانم سفارش‌های زیان‌ده یا پرفروش را با شناسه و اجزای سود فهرست کنم.')
    if any(x in text for x in ('کوپن','علت مرجوعی','کنسلی','موجودی','مارکت پلیس','ریتیل','تقلب قطعی')):
        return FinancialRequest(operation='clarify',clarification='برای این مورد ستون دادهٔ لازم را نداریم؛ می‌توانم فروش، سود، تخفیف ثبت‌شده، هزینه و مرجوعی را بررسی کنم.')
    is_discount='تخفیف' in text
    special='suspicious_orders' if 'مشکوک' in text or 'مغایرت' in text else None
    if any(x in text for x in ('شبیه','سناریو','یارانه','ارسال','رشد','سهم','همبستگی')) or (not is_discount and any(x in text for x in ('میانگین','متوسط'))):return None
    profitability='سوددهی' in text or 'حاشیه' in text
    if 'سود' in text and 'پایین' in text and not profitability:return None
    dimension=expected_dimension(text)
    from population_request import population_filters
    population=population_filters(text)
    if population is None:return FinancialRequest(operation='clarify',clarification='نام استان، شهر یا شخص در این دادهٔ ناشناس وجود ندارد؛ کد استان، شهر یا مشتری را مشخص کنید تا خریدهای همان مورد بررسی شود.')
    if dimension is None:
        if 'کالا' in text or 'محصول' in text:dimension='product'
        elif 'دسته' in text and not explicit_ids(text,'دسته'):dimension='category'
        elif 'سفارش' in text:dimension='order'
        elif 'ماه' in text or 'روند' in text:dimension='month'
        elif 'استان' in text and not population['province_ids']:dimension='province'
        elif 'شهر' in text and not population['city_ids']:dimension='city'
        elif 'مشتری' in text and not population['customer_ids']:dimension='customer'
        elif 'برند' in text and not explicit_ids(text,'برند'):dimension='brand'
        elif 'تامین کننده' in text and not explicit_ids(text,'تامین کننده'):dimension='supplier'
        elif 'سنی' in text and population['age_min'] is None and population['age_max'] is None:dimension='age_group'
        else:dimension='store'
    category_ids=explicit_ids(text,'دسته')
    product_ids=explicit_ids(text,'(?:کالا|محصول)(?:ی)?')
    has_sales=bool(re.search(r'\bفروش\b',text))
    lower_comparison=bool(re.search(r'(?:فروش|خرید|سود)\s+(?:کمتر(?:ی)?|پایین تر(?:ی)?)\b',text))
    higher_comparison=bool(re.search(r'(?:فروش|خرید|سود)\s+(?:بیشتر(?:ی)?|بالاتر(?:ی)?)\b',text))
    ranking=lower_comparison or higher_comparison or any(x in text for x in ('بیشترین','بالاترین','پرفروش','پر فروش','کمترین','کمفروش','کم فروش','فروش بیشتر','سود بیشتر'))
    if not special and not ranking and not is_discount and not any(x in text for x in ('فروش','خرید','سود','حاشیه','زیان','تعداد')):return None
    metric='margin_percent' if 'حاشیه' in text else ('profit' if 'سود' in text and not has_sales else 'net_revenue')
    if profitability:metric='net_revenue' if has_sales else 'margin_percent'
    if 'زیان' in text and not has_sales:metric='profit'
    if 'تعداد' in text or 'تعدادی' in text:metric='quantity' if 'قبل از مرجوعی' in text else 'net_quantity'
    if re.search(r'تعداد\s*(?:سفارش|خرید)',text) or (ranking and dimension!='order' and re.search(r'(?:بیشترین|کمترین)\s*سفارش|سفارش\s*(?:بیشتر|کمتر)',text)):metric='order_count'
    if re.search(r'تعداد\s*(?:مشتری|خریدار|افراد)',text):metric='customer_count'
    if ('قبل از بازپرداخت' in text or 'قبل از مرجوعی' in text) and 'تعداد' not in text:metric='revenue'
    discount={}
    if is_discount:
        from discount_request import discount_request_options
        parsed=discount_request_options(text,dimension,metric,ranking)
        if parsed is None:return None
        dimension,metric,ranking,discount=parsed
    conditions=[]
    if is_discount and dimension=='product' and re.search(r'تخفیف\s*(?:بالا|زیاد|سنگین)',text):
        conditions.append('weighted_discount_high');ranking=True
    low_sales_high_margin=bool(re.search(r'فروش\s*(?:کم|پایین|اندک)',text) and profitability and re.search(r'(?:سوددهی|حاشیه(?:\s*سود)?)\s*(?:بالا|زیاد)',text))
    if low_sales_high_margin:
        conditions.extend(['sales_below_average','margin_above_scope']);metric='margin_percent';ranking=True
    if ('سود' in text and 'منفی' in text) or 'زیان ده' in text or 'زیانده' in text or ('زیان' in text and ranking):
        conditions.append('profit_nonnegative' if any(x in text for x in ('نبوده','نداشته','نیست')) else 'profit_negative')
    is_risk=discount.pop('risk',False)
    if is_risk:conditions.append('has_risky_lines')
    if metric=='loss_amount' and not is_risk:conditions=[condition for condition in conditions if condition!='profit_negative']+['has_loss_lines']
    elif 'حاشیه' in text and (threshold or any(x in text for x in ('پایین','ضعیف','زیر'))) and not (has_sales and re.search(r'فروش\s*(?:بیشتر|بالا|زیاد)',text) and threshold is None):conditions.append('margin_below_target')
    if has_sales and re.search(r'فروش\s*(?:بیشتر|بالا|زیاد)',text):
        if 'سود' in text and any(x in text for x in ('کمتر','کاهش','افت')) and 'منفی' not in text:
            if dimension=='month' and not profitability:conditions.append('sales_up_profit_down')
            elif any(x in text for x in ('کاهش','افت','نسبت به')):return None
            else:conditions.extend(['sales_above_average','margin_below_scope' if profitability else 'profit_below_average'])
        elif profitability and any(x in text for x in ('پایین','ضعیف')):
            conditions.extend(['sales_above_average','margin_below_scope'])
        elif conditions:conditions.append('sales_above_average')
    if {'sales_above_average','margin_below_scope'}.issubset(conditions):ranking=True
    if dimension=='order' and 'profit_negative' in conditions:ranking=True
    if 'نسبت به' in text and 'sales_up_profit_down' not in conditions and dimension!='discount_band':return None
    dates=re.findall(r'(?<!\d)(\d{4})[-/](\d{2})[-/](\d{2})(?!\d)',text)
    start=end=None
    if dates:
        if len(dates)!=2:return None
        values=['-'.join(x) for x in dates]
        if any(int(x[0])<1700 for x in dates):return None
        start,end=values
    else:
        months=re.findall(r'(?<!\d)(20\d{2})-(0[1-9]|1[0-2])(?![-\d])',text)
        if len(months)==1:
            period=pd.Period('-'.join(months[0]),freq='M');start=str(period.start_time.date());end=str(period.end_time.date())
        elif len(months)>1:
            if is_discount:return None
            if len(months)==2 and ('چرا' in text or 'علت' in text):
                ordered=sorted('-'.join(month) for month in months)
                return FinancialRequest(operation='explain_change',dimension=dimension,category_ids=category_ids,
                    product_ids=product_ids,before_month=ordered[0],after_month=ordered[1],**population).checked()
            return None
        else:
            years=re.findall(r'(?<!\d)(20\d{2}|14\d{2})(?!\d)',text)
            if len(years)==1 and int(years[0])>=1700:start=years[0]+'-01-01';end=years[0]+'-12-31'
            elif years:return None
    # Month names, seasons and relative dates require the structured interpreter.
    time_words=('ژانویه','فوریه','مارس','آوریل','ژوئن','ژوئیه','اوت','سپتامبر','اکتبر','نوامبر','دسامبر','فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','بهمن','اسفند','فصل','امسال','پارسال','اخیر','دیروز','امروز')
    if any(x in text for x in time_words):return None
    if 'چرا' in text or 'علت' in text:return None
    if ('دسته' in text and dimension!='category' and not category_ids) or ('کالا' in text and dimension not in ('product',) and not product_ids):return None
    limit=5
    count=re.search(r'(?<!\d)(\d{1,2})\s*(?:کالا|محصول|ماه|دسته|سفارش|استان|شهر|مشتری|تا)(?!\s*\d)',text)
    if count:limit=max(1,min(50,int(count[1])))
    else:
        for word,value in [('یک',1),('دو',2),('سه',3),('چهار',4),('پنج',5),('شش',6),('هفت',7),('هشت',8),('نه',9),('ده',10),('بیست',20)]:
            if re.search(r'\b'+word+r'\s*(?:کالا|محصول|ماه|دسته|سفارش|استان|شهر|مشتری|برند|تامین کننده|تا)',text):limit=value
    direction='asc' if any(x in text for x in ('کمترین','کمفروش','کم فروش')) else 'desc'
    # Comparative wording requests a ranking too. Choose its direction from the
    # requested metric: "sales up, profit down" must not reverse sales ranking.
    subject=r'(?:فروش|خرید)' if metric in ('net_revenue','revenue','quantity','net_quantity','order_count') else r'سود' if metric=='profit' else r'(?:سوددهی|حاشیه\s*(?:سود)?)' if metric=='margin_percent' else None
    if subject and re.search(subject+r'\s+(?:کمتر(?:ی)?|پایین تر(?:ی)?)\b',text):direction='asc'
    if 'زیان' in text and metric=='profit':direction='desc' if 'کمترین' in text else 'asc'
    if dimension=='order' and 'profit_negative' in conditions:direction='asc'
    operation='rank' if ranking else 'report'
    if dimension=='store' and ranking:return None
    if is_discount and dimension=='discount_band':limit=max(limit,10)
    if special:
        return FinancialRequest(operation=special,dimension='order',start_date=start,end_date=end,category_ids=category_ids,product_ids=product_ids,limit=limit,**population).checked()
    if re.search(r'(?:به تفکیک|هر|مختلف)\s*(?:گروه|بازه)\s*سنی|(?:گروه|بازه)\s*های\s*سنی|سنین مختلف',text) and dimension!='age_group':
        population['secondary_dimension']='age_group'
        if ranking:population['rank_within_secondary']=True;limit=min(limit,5)
    return FinancialRequest(operation,dimension,metric,start,end,category_ids,product_ids,conditions,direction,limit,margin_threshold=float(threshold[1]) if threshold else 15.0,**population,**discount).checked()

def validate_question_alignment(plan,question):
    plan.checked()
    if plan.operation=='clarify':return
    dimension=expected_dimension(question)
    if dimension and plan.dimension!=dimension and plan.operation!='explain_change':
        raise ValueError('گروه‌بندی نتیجه با موضوع سؤال مطابقت ندارد.')
    text=normalized(question)
    if 'تخفیف' in text and not plan.discount_analysis and plan.operation!='discount_risk':
        raise ValueError('تحلیل تخفیف در برداشت سؤال لحاظ نشده است.')
    threshold=margin_literal(text)
    if threshold and ('margin_below_target' not in plan.conditions or float(threshold[1])!=plan.margin_threshold):
        raise ValueError('آستانهٔ صریح حاشیه یا جهت شرط در برنامه حفظ نشده است.')
    if ('تعداد' in text or 'تعدادی' in text) and plan.metric not in ('quantity','net_quantity','order_count','customer_count'):
        raise ValueError('سؤال تعداد کالا را می‌خواهد، نه مبلغ فروش.')
    clear=parse_clear_request(question)
    if clear is not None and clear.operation!='clarify':
        for name in request_schema()['required']:
            if name=='clarification':continue
            if getattr(plan,name)!=getattr(clear,name):raise ValueError('برداشت درخواست با معیار، بازه یا شرط صریح سؤال یکسان نیست.')
    if 'سود' in text and 'منفی' in text and not any(x in text for x in ('نبوده','نداشته','نیست')) and 'profit_negative' not in plan.conditions:
        raise ValueError('شرط سود منفیِ سؤال در درخواست لحاظ نشده است.')
    for word,values in [('دسته',plan.category_ids),('(?:کالا|محصول)(?:ی)?',plan.product_ids)]:
        if not set(explicit_ids(text,word)).issubset(set(values)):raise ValueError('شناسهٔ خواسته‌شده در فیلتر نتیجه نیست.')
    from population_request import population_filters
    filters=population_filters(text)
    if filters is None:raise ValueError('نام مکان به کد ناشناس داده نگاشت نشده است؛ کد استان یا شهر را مشخص کنید.')
    if filters:
        for name,value in filters.items():
            if value is not None and value!=[] and getattr(plan,name)!=value:raise ValueError('فیلتر مکان، مشتری یا سن سؤال در درخواست لحاظ نشده است.')

def request_schema():
    optional={'type':['string','null']}
    props={'operation':{'type':'string','enum':list(OPERATIONS)},
        'dimension':{'type':'string','enum':list(DIMENSIONS)},'metric':{'type':'string','enum':list(METRICS)},
        'start_date':optional,'end_date':optional,'category_ids':{'type':'array','items':{'type':'integer'}},
        'product_ids':{'type':'array','items':{'type':'integer'}},'conditions':{'type':'array','items':{'type':'string','enum':list(CONDITIONS)}},
        'direction':{'type':'string','enum':['asc','desc']},'limit':{'type':'integer','minimum':1,'maximum':50},
        'before_month':optional,'after_month':optional,'clarification':{'type':'string'}}
    for name in ('province_ids','city_ids','customer_ids','brand_ids','supplier_ids','campaign_ids'):props[name]={'type':'array','items':{'type':'integer'}}
    for name in ('age_min','age_max'):props[name]={'type':['integer','null']}
    props['genders']={'type':'array','items':{'type':'string','enum':['F','M']}}
    props['secondary_dimension']={'type':['string','null'],'enum':[None,*DIMENSIONS]}
    props['rank_within_secondary']={'type':'boolean'}
    for name in ('before_start','before_end','after_start','after_end','reference_date'):props[name]=optional
    props['comparison_calendar']={'type':'string','enum':['gregorian','jalali']}
    props['display_calendar']={'type':'string','enum':['native','gregorian','jalali']}
    props['margin_threshold']={'type':'number','minimum':0,'maximum':100,'description':'آستانه درصد حاشیه پس از تجمیع گروه؛ عدد صریح سؤال، پیش‌فرض۱۵.'}
    for name in ('discount_analysis','discount_min_exclusive','discount_max_exclusive'):props[name]={'type':'boolean'}
    props['discount_state']={'type':'string','enum':['all','discounted','none']}
    for name in ('discount_min','discount_max'):props[name]={'type':['number','null']}
    props['discount_min']['description']='فقط حداقل نرخ تخفیف هر ردیف پیش از جمع‌زدن؛ برای نرخ وزنی کل کالا و شرط weighted_discount_high حتماً null.'
    props['discount_max']['description']='فقط حداکثر نرخ تخفیف هر ردیف پیش از جمع‌زدن؛ برای شرط نرخ وزنی کل کالا حتماً null.'
    props['discount_state']['description']='فیلتر ردیف قبل از تجمیع؛ برای نرخ وزنی کل کالا و weighted_discount_high باید all باشد.'
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
