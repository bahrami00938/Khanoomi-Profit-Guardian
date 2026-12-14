"""Resolve calendar dates locally. 'Today' never means the last dataset date."""
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
import calendar
import re
import jdatetime

def today_tehran():return datetime.now(ZoneInfo('Asia/Tehran')).date()

def as_gregorian(text):
    y,m,d=map(int,re.split('[-/]',text))
    return jdatetime.date(y,m,d).togregorian() if y<1700 else date(y,m,d)

def month_bounds(year,month,jalali):
    if jalali:
        start=jdatetime.date(year,month,1).togregorian()
        end=jdatetime.date(year+int(month==12),month%12+1,1).togregorian()-timedelta(days=1)
        return start,end
    return date(year,month,1),date(year,month,calendar.monthrange(year,month)[1])

def shift_year(value,jalali):
    source=jdatetime.date.fromgregorian(date=value) if jalali else value
    year=source.year-1;day=source.day
    while True:
        try:
            prior=jdatetime.date(year,source.month,day).togregorian() if jalali else date(year,source.month,day)
            return prior
        except ValueError:day-=1

def parse_temporal_request(text):
    from financial_request import FinancialRequest,parse_clear_request
    relative=any(word in text for word in ('امروز','دیروز','پریروز','این ماه','ماه جاری','این هفته','این سال','امسال','سال جاری','ماه قبل','ماه گذشته'))
    compare=any(word in text for word in ('مقایسه','نسبت به','در مقایسه','بهتر','بدتر','در برابر')) or bool(re.search(r'با\s*\d{4}[-/]\d{2}',text))
    dates=re.findall(r'(?<!\d)(\d{4}[-/]\d{2}[-/]\d{2})(?!\d)',text)
    months=re.findall(r'(?<![\d/-])(\d{4}[-/]\d{2})(?![\d/-])',text)
    if not relative and not (compare and len(dates) in (2,4)) and not (compare and len(months)==2):return None
    # Existing monthly cause analysis keeps its own exact bridge workflow.
    if not relative and len(months)==2 and any(word in text for word in ('چرا','علت')):return None
    now=today_tehran();jalali='میلادی' not in text
    cleaned=text;before=after=None
    if dates:
        if len(dates)==2 and re.search(r'از\s*'+re.escape(dates[0])+r'\s*تا',text):
            return FinancialRequest(operation='clarify',clarification='برای مقایسه دو بازه، شروع و پایان هر دو بازه را بنویسید؛ یک بازه به‌تنهایی مبنای مقایسه را مشخص نمی‌کند.')
        if len(dates) not in (2,4):return None
        parsed=[as_gregorian(value) for value in dates];jalali=int(dates[0][:4])<1700
        windows=[(value,value) for value in parsed] if len(parsed)==2 else [(parsed[0],parsed[1]),(parsed[2],parsed[3])]
        before,after=sorted(windows)
        for value in dates:cleaned=cleaned.replace(value,' ')
    elif len(months)==2:
        windows=[];jalali=int(months[0][:4])<1700
        for value in months:
            y,m=map(int,re.split('[-/]',value));windows.append(month_bounds(y,m,y<1700));cleaned=cleaned.replace(value,' ')
        before,after=sorted(windows)
    elif relative:
        base=now-timedelta(days=2 if 'پریروز' in text else 1 if 'دیروز' in text else 0)
        annual='پارسال' in text or bool(re.search(r'(?:یک\s*|1\s*)?سال\s*(?:پیش|یپش|قبل|گذشته)',text))
        if 'این هفته' in text:
            if annual:return FinancialRequest(operation='clarify',clarification='برای مقایسهٔ هفتگی سالانه، شروع و پایان هر دو هفته را مشخص کنید تا هفته‌های متفاوت تقویمی جابه‌جا نشوند.')
            start=now-timedelta(days=(now.weekday()+2)%7);after=(start,now)
            before=(start-timedelta(days=7),now-timedelta(days=7))
        elif any(word in text for word in ('این ماه','ماه جاری')):
            current=jdatetime.date.fromgregorian(date=now) if jalali else now
            start,_=month_bounds(current.year,current.month,jalali);after=(start,now)
            year=current.year-1 if annual or current.month==1 else current.year
            month=current.month if annual else (current.month-2)%12+1
            first,last=month_bounds(year,month,jalali)
            before=(first,min(last,first+timedelta(days=(now-start).days)))
        elif any(word in text for word in ('این سال','امسال','سال جاری')):
            current=jdatetime.date.fromgregorian(date=now) if jalali else now
            start,_=month_bounds(current.year,1,jalali);prior,_=month_bounds(current.year-1,1,jalali)
            after=(start,now);before=(prior,shift_year(now,jalali))
        elif 'ماه قبل' in text or 'ماه گذشته' in text:
            current=jdatetime.date.fromgregorian(date=now) if jalali else now
            year=current.year-int(current.month==1);month=(current.month-2)%12+1
            after=month_bounds(year,month,jalali)
            if annual:before=month_bounds(year-1,month,jalali)
            elif 'دو ماه قبل' in text:before=month_bounds(year-int(month==1),(month-2)%12+1,jalali)
            else:return FinancialRequest(operation='clarify',clarification='ماه قبل را با کدام دوره مقایسه کنم: ماه پیش از آن یا همان ماه سال قبل؟')
        else:
            after=(base,base)
            if annual:prior=shift_year(base,jalali)
            elif 'دیروز' in text and 'امروز' in text:after=(now,now);prior=now-timedelta(days=1)
            elif 'روز قبل' in text or 'روز گذشته' in text:prior=base-timedelta(days=1)
            elif 'هفته قبل' in text or 'هفته پیش' in text:prior=base-timedelta(days=7)
            elif not compare:prior=None
            else:return FinancialRequest(operation='clarify',clarification='مبنای مقایسه را مشخص کنید: دیروز، همین روز هفتهٔ قبل یا همین روز سال قبل؟')
            if prior:before=(prior,prior)
        # Remove resolved temporal phrases before interpreting identical filters.
        cleaned=re.sub(r'(?:یک|1)?\s*سال\s*(?:پیش|یپش|قبل|گذشته)|هفته\s*(?:قبل|پیش)|روز\s*(?:قبل|گذشته)|ماه\s*(?:قبل|گذشته|جاری)|امروز|پریروز|دیروز|این ماه|این هفته|این سال|امسال|پارسال|سال جاری|همین روز|روز مشابه|ماه مشابه|شمسی|میلادی',' ',cleaned)
    cleaned=re.sub(r'نسبت به|مقایسه|در برابر|بهتر(?:ه| است)?|بدتر(?:ه| است)?',' ',cleaned)
    cleaned=' '.join(cleaned.split())
    # No interpretation step may invent a geographic/customer filter.
    cleaned=cleaned.replace('درصد رشد','').replace('رشد','')
    suffix=' گزارش' if any(word in cleaned for word in ('فروش','خرید','سود','زیان','تعداد','تخفیف')) else ' گزارش فروش'
    base_plan=parse_clear_request(cleaned+suffix) if cleaned else FinancialRequest()
    if base_plan is None:return None
    if base_plan.operation=='clarify':return base_plan
    if base_plan.dimension!='store' or base_plan.conditions:
        return FinancialRequest(operation='clarify',clarification='این مقایسه برای کل فروشگاه یا فیلتر کد کالا، دسته، استان یا مشتری فعال است؛ برای رتبه‌بندی تغییر گروه‌ها باید دامنه را دقیق‌تر مشخص کنید.')
    from dataclasses import replace
    if relative and not compare:before=None
    if before is None:
        return replace(base_plan,operation='report',start_date=str(after[0]),end_date=str(after[1]),reference_date=str(now),comparison_calendar='jalali' if jalali else 'gregorian').checked()
    return replace(base_plan,operation='compare_windows',start_date=None,end_date=None,
        before_start=str(before[0]),before_end=str(before[1]),after_start=str(after[0]),after_end=str(after[1]),
        reference_date=str(now) if relative else None,comparison_calendar='jalali' if jalali else 'gregorian').checked()
