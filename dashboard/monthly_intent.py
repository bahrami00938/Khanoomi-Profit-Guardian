"""Deterministic presentation of monthly evidence, without imposing a margin filter."""
import re

def normalize(text):
    return ' '.join(text.replace('ي','ی').replace('ك','ک').replace('\u200c',' ').split())

def monthly_intent(question):
    text=normalize(question)
    if any(word in text for word in ('کالا','محصول')) and 'فروش' in text and any(word in text for word in ('بیشترین','بالاترین','پرفروش','پر فروش','بیشتر')):
        return 'product_ranking'
    if any(word in text for word in ('سفارش','کالا','محصول')):
        return 'other_dimension'
    if 'ماه' in text and not any(x in text for x in ('سفارش','محصول','کالا')) and (('سود' in text and 'منفی' in text) or 'زیان ده' in text or 'زیانده' in text):
        return 'negative_profit'
    margin=('حاشیه' in text or 'زیان' in text) and any(x in text for x in ('پایین','کم','ضعیف','زیان','زیر'))
    if margin:
        return 'weak_margin'
    more_by_month=('ماه' in text and any(x in text for x in ('فروش بیشتر','فروش بالاتر','فروش زیاد'))
                   and not any(x in text for x in ('نسبت به','ماه قبل','مقایسه')))
    if more_by_month:
        return 'sales_ranking'
    if 'فروش' in text and any(x in text for x in ('بیشترین','پرفروش','پر فروش','بالاترین','زیادترین','کمترین','کم فروش','کمفروش')):
        return 'sales_ranking'
    return 'trend'

def ranked_months(result, question):
    text=normalize(question)
    field='revenue' if any(x in text for x in ('قبل از بازپرداخت','قبل از مرجوعی','ناخالص')) else 'net_revenue'
    low=any(x in text for x in ('کمترین','کم فروش','کمفروش'))
    count=5
    numbers=text.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789'))
    found=re.search(r'(?<!\d)(\d{1,2})\s*(?:ماه|تا|مورد)',numbers)
    if found:
        count=max(1,min(50,int(found[1])))
    for word,value in [('یک',1),('دو',2),('سه',3),('چهار',4),('پنج',5),('ده',10)]:
        if re.search(r'\b'+word+r'\s+(?:ماه|تا|مورد)\b',text):count=value
    rows=[row for row in result['monthly'] if row['complete_calendar_month']]
    rows.sort(key=lambda row:(row[field] if low else -row[field],row['month']))
    return rows[:count],field,low

MONTHS=['ژانویه','فوریه','مارس','آوریل','مه','ژوئن','ژوئیه','اوت','سپتامبر','اکتبر','نوامبر','دسامبر']
def month_name(value,calendar="gregorian"):
    year,month=value.split('-')
    names=['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند'] if calendar=='jalali' else MONTHS
    return names[int(month)-1]+' '+year

def rank_answer(result,question):
    rows,field,low=ranked_months(result,question)
    label='فروش خالص پس از بازپرداخت' if field=='net_revenue' else 'فروش پس از تخفیف، قبل از بازپرداخت'
    scope='کل فروشگاه' if result.get('category_id') is None else 'دستهٔ '+str(result['category_id'])
    if not rows:return 'برای رتبه‌بندی فروش، ماه کامل در این بازه موجود نیست.',[]
    text=('کم‌فروش‌ترین' if low else 'پرفروش‌ترین')+' ماه در '+scope+'، **'+month_name(rows[0]['month'])+'** با '+format(rows[0][field],',')+' واحد '+label+' بوده است.'
    text+='\n\n'+ '\n\n'.join(f'{index}. **{month_name(row["month"])}** — {row[field]:,} واحد' for index,row in enumerate(rows,1))
    text+='\n\nرتبه‌بندی بر مبنای '+label+' در ماه‌های کامل همین بازه است؛ ماه‌ها میلادی و مبلغ‌ها اسمی‌اند. این رتبه‌بندی به معنی بیشترین سود نیست.'
    facts=[{'رتبه':i,'ماه میلادی':month_name(row['month']),label:row[field]} for i,row in enumerate(rows,1)]
    return text,facts

def negative_profit_months(result, question):
    text=normalize(question)
    complete=[row for row in result['monthly'] if row['complete_calendar_month']]
    average=sum(row['net_revenue'] for row in complete)/len(complete) if complete else None
    high=any(word in text for word in ('بیشتر','بالا','زیاد','پرفروش','پر فروش','بیشترین'))
    compare_previous=any(word in text for word in ('ماه قبل','ماه قبلی','ماه گذشته'))
    by_month={row['month']:row for row in complete}
    selected=[]
    for row in complete:
        if row['profit']>=0:continue
        if high:
            if compare_previous:
                year,month=map(int,row['month'].split('-'))
                prior=f'{year-1:04d}-12' if month==1 else f'{year:04d}-{month-1:02d}'
                if prior not in by_month or row['net_revenue']<=by_month[prior]['net_revenue']:continue
            elif row['net_revenue']<=average:continue
        selected.append(row)
    selected.sort(key=lambda row:(-row['net_revenue'],row['month']))
    return selected,complete,average,high,compare_previous


def negative_profit_answer(result, question):
    selected,complete,average,high,previous=negative_profit_months(result,question)
    scope='کل فروشگاه' if result.get('category_id') is None else 'دستهٔ '+str(result['category_id'])
    if not complete:return 'در این بازه ماه کامل برای بررسی سود منفی وجود ندارد.',[]
    negative=[row for row in complete if row['profit']<0]
    if not selected:
        if not negative:
            text='در '+scope+'، **هیچ‌کدام از '+str(len(complete))+' ماه کامل سود مشارکتی منفی نداشته‌اند**؛ بنابراین ماهی با فروش بیشتر و سود منفی وجود ندارد.'
        else:
            text='در '+scope+' ماه زیان‌ده وجود دارد، اما **هیچ ماهی هم‌زمان شرط فروش بیشتر و سود منفی را ندارد**.'
        facts=[{'شاخص':'تعداد ماه‌های کامل بررسی‌شده','مقدار':len(complete)},
               {'شاخص':'تعداد ماه‌های کامل با سود منفی','مقدار':len(negative)},
               {'شاخص':'تعداد ماه‌های منطبق با سؤال','مقدار':0}]
    else:
        text='در '+scope+'، '+str(len(selected))+' ماه با این شرایط وجود دارد:\n\n'
        text+='\n\n'.join('• **'+month_name(row['month'])+'** — فروش خالص '+format(row['net_revenue'],',')+' واحد؛ سود مشارکتی **'+format(row['profit'],',')+' واحد**.' for row in selected)
        facts=[{'ماه میلادی':month_name(row['month']),'فروش خالص':row['net_revenue'],'سود مشارکتی':row['profit']} for row in selected]
    if high:
        text+='\n\nمعیار فروش بیشتر: '+('افزایش فروش خالص نسبت به ماه کاملِ قبل.' if previous else 'فروش خالص بالاتر از میانگین ماه‌های کامل همین بازه ('+format(average,',.0f')+' واحد).')
    text+=' سود منفی یعنی سود مشارکتی کمتر از صفر؛ حاشیهٔ سود پایین یا کاهش سود الزاماً به معنی زیان نیست. ماه‌های ناقص در این بررسی کنار گذاشته شده‌اند.'
    return text,facts


def refresh_saved_rankings(messages):
    """Repair old ranking prose from its existing evidence, without API calls."""
    question=None
    updated=0
    for message in messages:
        if message.get('role')=='user':
            question=message.get('content')
            continue
        report=message.get('report',{})
        original=report.get('question') or question
        if not original:
            continue
        intent=monthly_intent(original)
        if intent not in ('sales_ranking','negative_profit'):
            continue
        version_key='loss_presentation_version' if intent=='negative_profit' else 'ranking_presentation_version'
        if report.get(version_key)==1:
            continue
        refs=report.get('evidence_run_ids')
        evidence=next((ev for ev in reversed(report.get('evidence',[]))
            if ev.get('tool')=='analyze_category_trend'
            and (not refs or ev.get('run_id') in refs)
            and 'monthly' in ev.get('result',{})),None)
        if evidence is None:
            continue
        renderer=negative_profit_answer if intent=='negative_profit' else rank_answer
        answer,facts=renderer(evidence['result'],original)
        message['content']=answer
        report.update(answer=answer,verified_facts=facts,question=original,
            **{version_key:1})
        if report.get('response_mode')=='local_calculation':
            report['notice']='نتیجه بر اساس شواهد محاسباتی همین سؤال است؛ تفسیر نهایی مدل لازم نبوده است.'
        updated+=1
    return updated


def display_month(value,calculation_calendar='gregorian',display_calendar='native'):
    if display_calendar in ('native',calculation_calendar):return month_name(value,calculation_calendar)
    import pandas as pd
    import jdatetime
    if calculation_calendar=='gregorian':
        period=pd.Period(value,freq='M')
        start,end=period.start_time.date(),period.end_time.date()
        label=lambda day:jdatetime.date.fromgregorian(date=day).strftime('%Y/%m/%d')
        return label(start)+' تا '+label(end)+' شمسی'
    y,m=map(int,value.split('-'));start=jdatetime.date(y,m,1)
    stop=jdatetime.date(y+1,1,1) if m==12 else jdatetime.date(y,m+1,1)
    from datetime import timedelta
    return start.togregorian().isoformat()+' تا '+(stop.togregorian()-timedelta(days=1)).isoformat()+' میلادی'
