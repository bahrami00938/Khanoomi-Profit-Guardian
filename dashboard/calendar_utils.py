"""Validated Jalali UI dates, Gregorian computation dates."""
import re
import jdatetime

def to_jalali(value):return jdatetime.date.fromgregorian(date=value).strftime('%Y/%m/%d')

def from_jalali(value):
    if not isinstance(value,str):raise ValueError('تاریخ شمسی نامعتبر است.')
    value=value.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩','01234567890123456789')).strip()
    if not re.fullmatch(r'\d{4}/\d{2}/\d{2}',value):raise ValueError('تاریخ شمسی را به شکل 1404/08/01 وارد کنید.')
    try:return jdatetime.date(*map(int,value.split('/'))).togregorian()
    except ValueError:raise ValueError('این روز در تقویم شمسی معتبر نیست.') from None
