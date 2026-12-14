"""Bounded provider retries; never log response bodies or credentials."""
import hashlib
import math
import time
import random
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

_cooldowns = {}

class ModelServiceError(ValueError):
    def __init__(self, message, status_code, error_code='', retry_after=None):
        super().__init__(message)
        self.status_code=status_code
        self.error_code=error_code
        self.retry_after=retry_after

def retry_seconds(value):
    try:
        seconds=float(value)
    except (ValueError,TypeError):
        try:seconds=(parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds()
        except (ValueError,TypeError,OverflowError):return None
    return max(0,seconds) if math.isfinite(seconds) else None

def post_model(transport,url,**kwargs):
    if getattr(transport,'_avalai_managed',False) is True:return transport(url,**kwargs)
    # Key cooldown by account without retaining its secret in the dictionary.
    key=hashlib.sha256((url+kwargs['headers'].get('Authorization','')).encode()).hexdigest()
    remaining=_cooldowns.get(key,0)-time.monotonic()
    if remaining>0:
        raise ModelServiceError(f'سرویس هنوز در زمان انتظار است؛ حدود {math.ceil(remaining)} ثانیه دیگر تلاش کنید.',429,'local_cooldown',remaining)
    for attempt in range(2):
        response=transport(url,**kwargs)
        if response.status_code==200:return response
        try:
            error=response.json().get('error',{})
            code=str(error.get('code') or error.get('type') or '') if isinstance(error,dict) else ''
        except (ValueError,AttributeError):code=''
        delay=retry_seconds(getattr(response,'headers',{}).get('Retry-After'))
        quota=response.status_code==402 or any(x in code.lower() for x in ('quota','credit','billing','balance'))
        if quota:
            raise ModelServiceError('اعتبار یا سهمیه سرویس کافی نیست؛ وضعیت حساب را بررسی کنید.',response.status_code,code)
        transient=response.status_code in (429,502,503,504)
        wait=delay if delay is not None else 2+random.uniform(0,1)
        if transient and attempt==0 and wait<=8:
            time.sleep(wait)
            continue
        if transient:
            cooldown=delay if delay is not None else 30
            _cooldowns[key]=time.monotonic()+cooldown
            raise ModelServiceError(f'سرویس موقتاً درخواست را نپذیرفت؛ حدود {math.ceil(cooldown)} ثانیه دیگر تلاش کنید.',response.status_code,code,cooldown)
        raise ModelServiceError('خطای ارتباط با سرویس مدل؛ کد وضعیت '+str(response.status_code),response.status_code,code)
