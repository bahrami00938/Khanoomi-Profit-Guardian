"""Sparse model arguments -> complete, bounded calculator requests.

Language understanding stays with the model; defaults and API scaffolding stay
with Python. This compiler never evaluates generated code or SQL.
"""
import copy
import math
import re
from financial_request import FinancialRequest,request_schema

STEP_DEFAULTS={'years':[],'target_margin':None,'percent':None,'bind_from':None,'bind_entity':'none'}
STEP_SPECS={'years':{'type':'array','items':{'type':'integer'}},
    'target_margin':{'type':['number','null']},'percent':{'type':['number','null']},
    'bind_from':{'type':['integer','null']},'bind_entity':{'type':'string','enum':['none','product','category']}}

class CompactPlanError(ValueError):
    def __init__(self,message,interpretation):
        super().__init__(message)
        self.interpretation=interpretation

def validate_argument(value,spec):
    types=spec.get('type',[])
    if isinstance(types,str):types=[types]
    matches={'null':value is None,'string':isinstance(value,str),'boolean':type(value) is bool,
        'integer':type(value) is int,'number':type(value) in (int,float) and math.isfinite(value),
        'array':isinstance(value,list)}
    if not any(matches.get(kind,False) for kind in types):raise ValueError('نوع پارامتر ابزار معتبر نیست.')
    if 'enum' in spec and value not in spec['enum']:raise ValueError('مقدار پارامتر ابزار در فهرست مجاز نیست.')
    if type(value) in (int,float):
        if value<spec.get('minimum',-math.inf) or value>spec.get('maximum',math.inf):raise ValueError('مقدار پارامتر خارج محدوده است.')
    if isinstance(value,list):
        for element in value:validate_argument(element,spec['items'])

def planning_catalog(question,catalog):
    return dict(catalog)

def wire_schema(internal_schema,tools=None,monthly_bridge=False,named_arguments=False):
    result=copy.deepcopy(internal_schema)
    # Dates/calendar belong to the independently validated period, not to an
    # unrelated duplicate field on every calculator request.
    fields={key:copy.deepcopy(spec) for key,spec in request_schema()['properties'].items()
        if key not in ('start_date','end_date','comparison_calendar','display_calendar','clarification')}
    fields.update(copy.deepcopy(STEP_SPECS))
    if monthly_bridge:
        fields={key:spec for key,spec in fields.items() if key in ('category_ids','product_ids','before_month','after_month')}
    # Couple each parameter name to its actual value type and enum. A generic
    # name/value union let category IDs appear in financial condition arrays.
    argument={'anyOf':[{'type':'object','additionalProperties':False,'properties':{
        'name':{'type':'string','enum':[name]},'value':spec},'required':['name','value']}
        for name,spec in fields.items()]}
    old=result['properties']['plan']['properties']
    old.pop('use_previous')
    result['properties']['plan']['required'].remove('use_previous')
    old['steps']['items']={'type':'object','additionalProperties':False,'properties':{
        'tool':copy.deepcopy(old['steps']['items']['properties']['tool']),
        'arguments':{'type':'array','maxItems':30,'items':argument}},'required':['tool','arguments']}
    if named_arguments:
        # Object keys make duplicate parameter names impossible in the grammar.
        # Null means use the calculator default, not an instruction to erase it.
        properties={}
        for name,spec in fields.items():
            spec=copy.deepcopy(spec);kind=spec['type']
            spec['type']=list(dict.fromkeys(([kind] if isinstance(kind,str) else kind)+['null']))
            if 'enum' in spec:spec['enum']=list(dict.fromkeys(spec['enum']+[None]))
            properties[name]=spec
        old['steps']['items']['properties']['arguments']={'type':'object','additionalProperties':False,'properties':properties,'required':list(properties)}
    if tools is not None:old['steps']['items']['properties']['tool']['enum']=list(tools)
    if monthly_bridge:old['steps']['maxItems']=1
    return result

def expand(wire,monthly_bridge=False):
    result=copy.deepcopy(wire)
    plan=result['plan']
    plan['use_previous']=False
    for step in plan['steps']:
        if set(step)!=set(('tool','arguments')):raise ValueError('ساختار پارامترهای ابزار معتبر نیست.')
        request=FinancialRequest(comparison_calendar='jalali',limit=5).as_dict()
        extras=copy.deepcopy(STEP_DEFAULTS)
        seen=set()
        if isinstance(step.get('arguments'),dict):
            allowed=(set(request)|set(extras))-{'start_date','end_date','comparison_calendar','display_calendar','clarification'}
            if not set(step['arguments'])<=allowed:raise ValueError('نام پارامتر شیء خارج از قرارداد است؛ حتی مقدار null حذف نمی‌شود.')
            step['arguments']=[{'name':name,'value':value} for name,value in step['arguments'].items() if value is not None]
        for arg in step.pop('arguments'):
            if not isinstance(arg,dict) or set(arg)!=set(('name','value')):raise ValueError('پارامتر ابزار معتبر نیست.')
            name,value=arg['name'],arg['value']
            if monthly_bridge and name not in ('category_ids','product_ids','before_month','after_month'):
                raise ValueError('این مرحله فقط دامنه و دو ماه تحلیل علت را می‌پذیرد؛ پارامتر اضافی حذف نمی‌شود.')
            if name in seen:raise ValueError('پارامتر تکراری ابزار پذیرفته نیست: '+name)
            seen.add(name)
            if name in ('start_date','end_date','comparison_calendar','display_calendar','clarification'):raise ValueError('تاریخ و تقویم فقط از قرارداد زمانی تعیین می‌شوند.')
            if name in extras:
                try:validate_argument(value,STEP_SPECS[name])
                except ValueError as e:raise ValueError(name+': '+str(e)) from None
                extras[name]=value
            elif name in request:
                try:validate_argument(value,request_schema()['properties'][name])
                except ValueError as e:raise ValueError(name+': '+str(e)) from None
                request[name]=value
            else:raise ValueError('پارامتر ناشناخته ابزار پذیرفته نیست.')
        # A specialist's grouping is owned by that tool, not invented by LLM.
        if step['tool'] in ('seasonal','seasonal_products','recent_complete_months'):
            request['dimension']='store'
        if monthly_bridge:
            request.update(operation='explain_change',metric='profit',dimension='product' if request['product_ids'] else 'category' if request['category_ids'] else 'store')
        if step['tool']=='loss_concentration' and request['metric']=='loss_amount':
            # The specialist owns whole-order loss, not discounted-line loss.
            request.update(metric='profit',dimension='store')
        # Discount metrics always require their deterministic component loader.
        if step['tool']=='query' and (request['metric'] in ('discount_amount','weighted_discount_percent','loss_amount','risky_line_count','discounted_lines','refund_quantity_percent') or request['dimension']=='discount_band'):
            request['discount_analysis']=True
        step.update(request=request,**extras)
    return result

INSTRUCTIONS="""تو فقط مفسر درخواست مالی هستی؛ محاسبه و ساخت پاسخ عددی وظیفه ابزار پایتون است.
current_message درخواست جاری است. با خواندن متن واقعی کاربر، relation را تعیین کن: سؤال مستقل=new؛ پاسخ به ابهام=answer_clarification؛ تغییر یک پارامتر=refine؛ پیگیری همان تحلیل=continue. برای new هیچ بازه، معیار یا فیلترِ موضوع قبلی را منتقل نکن. متن کامل سؤال جدید بر زمینه قدیمی اولویت دارد. در resolved_question فقط مقصود را روشن کن؛ «چرا»، تعداد ماه، تاریخ، کد یا فرضی که کاربر نگفته اضافه نکن.
خروجی شامل معنی سؤال، بازه و حداکثر چهار فراخوانی ابزار است. هر گام فقط tool و arguments دارد. arguments فهرست {name,value} از پارامترهای لازم است؛ فیلدهای نامربوط و مقادیر null را ننویس. پایتون همه فیلدهای فنی دیگر را می‌سازد. تاریخ شروع/پایان و تقویم در arguments ممنوع‌اند؛ فقط در period تعیین شوند.
پیش‌فرض نمایش تاریخ‌ها: شمسی؛ برای گزارش و مقایسه ماهانه، مرز محاسبه ماه‌های میلادی دیتاست است و نمایش هر ماه بازه دقیق شمسی آن است؛ تغییر برچسب، مرز محاسبه را تغییر نمی‌دهد.  مکان کل فروشگاه؛ operation=report؛ dimension=store؛ metric=net_revenue؛ direction=desc؛ limit=50. فقط اگر مقصود کاربر متفاوت است مقدار بده. برای query رتبه‌بندی operation=rank؛ تعداد صریح یا فهرست ده‌تایی limit=10. برای سؤال توصیفی بدون بازه، کل پوشش فایل با period.basis=default_full_dataset است. برای هر سؤال مستقل بدون بازه، حتی مجموع مبلغ، period.basis=default_full_dataset است؛ نبود بازه ابهام نیست. بازه روشن قبلی فقط در ادامه مرتبط قابل استفاده است. «کل دیتاست/کل دوره»=full_dataset؛ سال صریح=calendar_year و years؛ آخرین ماه‌های کامل داده=recent_complete_months با count؛ برای امروز=today_relative و تاریخ واقعی تهران. source_quote نقل دقیق عبارت زمانیِ کاربر است نه بازنویسی تو. عبارت‌های محاوره‌ای و غلط‌های املایی روشن را با حفظ معنا درک کن: ماها/ماهایی یعنی ماه‌ها؛ زیان‌ده یا سود منفی یعنی profit_negative. «سفارش زیاده» به‌تنهایی مبهم است؛ آن را خودسرانه زیان‌ده نخوان. برای رتبه‌بندی ماه‌ها/کالاها/استان‌ها بدون بازه، default_full_dataset را به کار ببر و بازه یا تعداد ماه نپرس؛ بازه مؤثر را در پاسخ اعلام کن. تقویم پیش‌فرض حتی در سؤال جدید پس از گفتگوی میلادی شمسی است؛ میلادی فقط با درخواست صریح یا ادامه مرتبط همان درخواست. تعداد ماه فقط برای درخواست آخرین/اخیر N ماه مطرح است؛ «چه ماه‌هایی» درخواست تعداد نیست. واحد مفرد ماه بدون عدد یعنی یک ماه.
تقویم همیشه jalali مگر کاربر صریحاً میلادی بخواهد. پیام کوتاه «میلادی» در ادامه فقط تقویم همان تحلیل را تغییر می‌دهد؛ معیار، معنی دوره و تعداد ماه را حفظ کن و تأیید نپرس. مرزهای فنی را پایتون محاسبه می‌کند. نبود داده در سال خارج پوشش، ابهام یا فروش صفر نیست؛ برنامه همان سال را بساز تا کنترل پوشش توضیح دهد.
answer_kind: یک عدد=scalar؛ مرتب‌سازی=ranking؛ گروه‌بندی=breakdown؛ دو دوره=comparison؛ علت‌یابی=diagnostic. plan.status=clarify فقط اگر ورودی ضروری واقعی کم است، با steps=[] و missing_fields؛ داده معلوم را دوباره نپرس. ready همیشه missing_fields=[] دارد. برای معنای قابل اجرا و کم‌خطر با پیش‌فرض روشن، سؤال تأیید نپرس.
query برای ابعاد و معیارهای مجاز است؛ شرایط در conditions پس از تجمیع گروه اعمال می‌شوند. فروش افزایشی و سود کاهشی در ماه‌ها: dimension=month,conditions=[sales_up_profit_down]؛ نسبت به ماه کامل قبل است، نه حاشیه پایین، نه سود منفی و نه آخرین چند ماه. حاشیه پایین=margin_below_target؛ زیان=profit_negative؛ فروش بالا نسبت به میانگین=sales_above_average. کمتر/بیشتر در رتبه‌بندی direction=asc/desc. معیار نرخ تخفیف=weighted_discount_percent، مبلغ تخفیف=discount_amount؛ برای تخفیف discount_analysis=true. حاشیه سود یعنی margin_percent نه سود مبلغی. سود یعنی مشارکتی، نه سود خالص پس از مالیات.
برای شمارش/درصد سفارش سودده یا زیان‌ده در کل دوره order_status؛ برای تفکیک سفارش زیان‌ده به ماه/مشتری/استان loss_order_rank. برای جمع مبلغ زیان سفارش‌ها loss_basis=negative_orders و profit_loss_offset؛ «ضرر چقدر» بدون تعریف نیازمند loss_basis است. شمارش صریح سفارش با سود منفی نیاز به تعریف مبلغ زیان ندارد. query loss_amount زیان ردیف‌هاست نه زیان مجموع سفارش.
گزارش فصل‌ها seasonal است؛ ابزار خودش فصل و سال را گروه‌بندی می‌کند: dimension=store,secondary_dimension=null. بیشترین سود فصلی operation=rank,metric=profit,direction=desc. گزارش آخرین ماه‌های کامل با جمع و جدول recent_complete_months؛ limit=count. مشتری/سبد/سفارش/ارسال به تمام اقلام سفارش نیاز دارند؛ فیلترهای محدودیت‌دار در توضیح هر ابزار آمده‌اند، حذفشان نکن. سال ابزارهای annual/annual_growth/brand_yearly در arguments.years هم بیاید.
برای سناریو فقط پارامتر درصد/حاشیه لازم و کد کالای صریح؛ کاهش تخفیف نسبی با واحد درصد فرق دارد و در صورت ابهام بپرس. علت‌یابی query explain_change دو ماه کامل میلادی before_month/after_month می‌خواهد؛ بدون دوره علت نساز. این ابزار در یک گام هم فروش و هم سود و تمام عوامل را می‌دهد؛ دو گام تکراری برای دو معیار نساز. کد دسته در category_ids، کد کالا در product_ids است؛ conditions فقط نام شرط مالی مجاز است، نه شناسه یا مبلغ. نسبت‌دادن علیت به تخفیف/کمپین از این داده اثبات نمی‌شود؛ تحلیل همراهیِ قابل انجام را با محدودیت ارائه کن. موجودی، علت قطعی مرجوعی/تقلب، پیش‌بینی تضمینی و کشش تقاضا نداریم.
فقط ابزارهای catalog مجازند. binding به نتیجه قبلی با bind_from و bind_entity در arguments است؛ کد را حدس نزن. validation_error فقط خطای طرح توست؛ آن را با اصلاح برنامه حل کن نه با حذف فیلتر صریح یا تغییر سؤال.
"""


INSTRUCTIONS += """
قرارداد فهم معنایی گفتگو:
- مقصود را از معنای پیام و زمینه درک کن، نه وجود کلمه‌ای مشخص. درخواست توضیح یک مشاهده ممکن است هیچ کلمهٔ «چرا/علت» نداشته باشد. پیام مستقل با موضوع تازه را به علت‌یابی قبلی تبدیل نکن.
- executed_comparison فقط از نتیجهٔ ابزار قبلی ساخته شده است، نه از ادعای متن. اگر کاربر توضیحِ همان افت سود را می‌خواهد و دقیقاً یک جفت دوره در این شاهد هست: relation=continue، answer_kind=diagnostic، loss_basis=profit_decline، period.basis=inherit_comparison؛ plan.status=ready، یک tool=query با operation=explain_change و metric=profit. فیلترهای صریح همان دامنه را حفظ کن. before_month/after_month را ننویس؛ پایتون از شاهد می‌گیرد. نداشتن تاریخ در پیام کوتاه ابهام نیست و سؤالِ بازه ممنوع است.
- inherit_comparison فقط برای رابطهٔ معنایی با همان نتیجه است؛ برای درخواست جدید، رتبه‌بندی، تغییر تقویم صرف، سناریو یا پرسشِ علت چیز دیگری از آن استفاده نکن. اگر شاهد چند جفت دوره دارد و مرجع یکتا نیست انتخاب بخواه؛ دورهٔ دلخواه نساز.
- نبود شاهدِ مقایسه را با حدس تاریخ جبران نکن. اگر درخواست علت افت سود واقعاً دوره ندارد و به هیچ نتیجهٔ اجراشده‌ای ارجاع ندارد، comparison_periods را رفع ابهام کن.
- بعد از پاسخ علت‌یابی، مقایسهٔ اجراشده هنوز مرجع معتبر است؛ ادامهٔ مرتبط را به کل دورهٔ فایل برنگردان. اگر کاربر جزئیاتِ یک عامل را می‌خواهد، فقط ابزار دارای آن قابلیت را انتخاب کن؛ همان پاسخ کلی را جای تحلیل تخصصی تکرار نکن.
- اگر برنامهٔ قبلی status=clarify بوده اما executed_comparison معتبر و یکتا وجود دارد و این پیام علت همان مشاهده را می‌خواهد، missing_fields=[] و ready بده. برای یک پارامتر معلوم دوباره سؤال نپرس.
"""


INSTRUCTIONS += """
task_context وضعیت ساختاریافتهٔ همین کار است: analysis_reference فقط از ابزار اجراشده و pending_fields از درخواست جاری می‌آید. در ادامهٔ مرتبط، مرجع اجراشده را به علت یک سؤال تکمیلی از دست نده. اگر موضوع تازه است relation=new و زمینهٔ قبلی منتقل نشود. مرحلهٔ فعلی را مشخص کن: توصیف، رتبه‌بندی، مقایسه، تشخیص علت یا سناریو. این نقش‌ها قابل جایگزینی نیستند؛ مثلاً فروش زیاد با سود مثبت/منفی یا حاشیه پایین فرق دارد.
قبل از ارائهٔ برنامه کنترل کن: شاخص، سطح تجمیع، تاریخ و فیلترها با معنی سؤال سازگارند؛ تعداد درخواستی کاربر حفظ شده؛ مرجعِ پیگیری از همین task است؛ ابزار انتخابی واقعاً قابلیت خواسته‌شده را دارد. هیچ مقدار یا دورهٔ اضافه برای آماده‌کردن برنامه اختراع نکن. سؤال تکمیلی فقط دربارهٔ ورودی ضروریِ واقعاً نامعلوم است.
"""

INSTRUCTIONS += """
برای تعداد و مجموع زیان سفارش‌ها در کل دوره از order_loss_summary استفاده کن؛ order_status درصد وضعیت‌هاست و conditions=profit_negative نمی‌پذیرد. «سود مشارکتی منفی» یعنی negative_orders و با profit_decline فرق دارد. برای تعداد سفارش تخفیف‌دار زیان‌ده از discounted_order_loss_summary استفاده کن؛ جمع زیان ردیف‌ها و فهرست سفارش‌ها پاسخ شمارش نیستند. رابطهٔ تخفیف و حاشیه در دسته‌های مختلف نیازمند category_discount_relation است؛ discount_association فقط کل فروشگاه را در طول ماه‌ها می‌سنجد و سؤال دسته‌ها را پاسخ نمی‌دهد. برای ابزار تخصصی پارامتر شرایط یا بعد نامرتبط اضافه نکن.
"""

INSTRUCTIONS += """
درخواست چندمرحله‌ای را به رتبه‌بندی یا پاسخ به بخش اول تقلیل نده. وقتی کاربر دوره‌های افزایش تخفیف و کاهش حاشیه/مبلغ سود را می‌خواهد و سپس علت/عوامل یا تخفیف‌های نیازمند بازبینی را می‌پرسد، ابزار discount_profit_investigation همهٔ مراحل وابسته را بر اساس دوره‌های واقعاً محاسبه‌شده اجرا می‌کند. یک گام با این ابزار بده؛ operation=report، dimension=store، metric=margin_percent برای حاشیه سود یا profit برای مبلغ سود، conditions=[]، discount_state=all؛ فقط فیلترهای صریح را حفظ کن. ماه یا درصد یا آستانهٔ تخفیف حدسی تعیین نکن؛ دوره‌یابی و پیگیری با خود ابزار است. برای «کل دوره» دوباره بازه نپرس. تقویم پیش‌فرض شمسی است؛ اگر کاربر میلادی خواست همان را حفظ کن. کاهش حاشیه می‌تواند با افزایش مبلغ سود همراه باشد؛ این دو معیار یکی نیستند. تخفیف در فروش لحاظ شده و اثر علّی مستقل از این داده اثبات نمی‌شود.
"""

INSTRUCTIONS += """
قرارداد پیش‌فرض دامنه: نبود بازه یعنی کل پوشش دیتاست؛ برای مجموع سود/فروش هم سؤال بازه نپرس. سؤال تازه را به بازه یا شاخص سؤال قبلی نبند. ارجاع کوتاه «چرا؟» همچنان باید به شاهد همان گفتگوی قبلی وصل شود؛ بدون مرجع واقعی علت نساز.
برای «کدام دسته‌ها رشد فروش داشته‌اند و علت/عواملش چیست» از sales_growth_investigation با report/category/net_revenue استفاده کن. این ابزار فروش را تحلیل می‌کند نه سود. نبود دو دوره در سؤال مستقل مانع اجرا نیست: default_full_dataset، years=[] و تقویم پیش‌فرض شمسی؛ ابزار سال‌های کامل داخل دامنه را به ترتیب مقایسه و مبنا را اعلام می‌کند. اگر دو سال صریح آمده، calendar_year و همان دو سال در years قرار بگیرد. فیلترهای صریح را حفظ کن. برای این سؤال clarification دربارهٔ comparison_periods نپرس و query explain_change انتخاب نکن؛ آن ابزار تجزیه سود است.
"""

INSTRUCTIONS += """
آستانه margin_below_target دیگر ثابت نیست: پارامتر margin_threshold درصد صریح حاشیه سؤال است، پیش‌فرض۱۵. برای حاشیه زیر۱۰ آن را۱۰ بگذار؛ درخواست معتبر را به علت تفاوت با۱۵ رد نکن. شرط در سطح گروه کامل و پس از تجمیع است. limit تعداد صریح درخواستی کاربر است؛ پیش‌فرض۵، نه۵۰. برای مجموع تعداد سفارش منفی order_loss_summary انتخاب کن، نه مبلغ زیان یا فهرست سفارش‌ها.
برای مقایسه سود گروه‌ها بین دو سال، ابزار period_profit_comparison را استفاده کن: dimension گروه خواسته‌شده، metric شاخص، conditions=[profit_change_negative] برای افت سود؛ رشد فروش همراه افت سود conditions=[sales_change_positive,profit_change_negative]. برای بیشترین کاهش سود محصولات direction=asc و operation=rank؛ نه کمترین سود مطلق کل دوره. years از دوره کاربر می‌آید؛ نبود دوره در مقایسه یعنی default_full_dataset و دو سال کامل داخل پوشش. علت‌یابی سود سالانه یک کالا هم این ابزار است و factors تطبیق دقیق دارد؛ اگر سود افزایش یافته کاهش را تأیید نکن.
برای همه محصولات کم‌حاشیه که به حاشیه هدف می‌رسند batch_margin_scenario با product/report/profit، شرط margin_below_target، margin_threshold آستانه انتخاب و target_margin هدف است. کد کالا لازم نیست؛ همه کالاهای منطبق در جمع محاسبه می‌شوند و limit فقط نمایش است. شرط‌های یک جمعیت را با دو رتبه‌بندی مستقل پاسخ نده؛ ترکیب شرط‌ها در همان درخواست query اعمال می‌شود.
"""
