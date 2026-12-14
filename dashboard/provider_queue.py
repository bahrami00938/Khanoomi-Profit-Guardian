"""Bounded FIFO admission for local provider calls, shared across sessions.

One worker process only. Keys are hashed, credentials and prompts are never retained.
Provider headers remain authoritative; local spacing cannot guarantee remote capacity.
"""
from collections import deque
from dataclasses import dataclass,field
from threading import Condition,Lock
from urllib.parse import urlsplit
import hashlib,math,os,re,time
from service_limits import ModelServiceError,retry_seconds

def finite(value):
    try:n=float(value)
    except (ValueError,TypeError):return None
    return n if math.isfinite(n) and n>=0 else None

def reset_seconds(value):
    if not isinstance(value,(str,int,float)):return None
    s=str(value).strip().lower()
    if re.fullmatch(r'(?:\d+(?:\.\d+)?(?:ms|s|m|h))+',s):
        return sum(float(n)*{'ms':.001,'s':1,'m':60,'h':3600}[u] for n,u in re.findall(r'(\d+(?:\.\d+)?)(ms|s|m|h)',s))
    n=finite(s)
    if n is not None:return max(0,n-time.time()) if n>1_000_000_000 else n
    return retry_seconds(s)

@dataclass
class WaitBudget:
    max_seconds:float=150
    waited:float=0
    def reset(self):self.waited=0
    def stats(self):return {'wait_ms':round(self.waited*1000),'max_wait_seconds':self.max_seconds}

@dataclass
class Bucket:
    condition:Condition=field(default_factory=Condition)
    tickets:deque=field(default_factory=deque)
    active:bool=False
    next_at:float=0
    token_reset_at:float=0
    tokens_remaining:float|None=None
    rpm:float=3
    touched:float=0

class ProviderQueue:
    def __init__(self,rpm=3,max_wait=75,max_pending=8,clock=time.monotonic):
        self.rpm=max(.1,float(rpm));self.max_wait=max_wait;self.max_pending=max_pending;self.clock=clock
        self.buckets={};self.lock=Lock()
    def bucket(self,headers):
        key=hashlib.sha256(str(headers.get('Authorization','')).encode()).hexdigest()
        with self.lock:
            now=self.clock()
            if len(self.buckets)>=128:
                for k,v in list(self.buckets.items()):
                    if not v.active and not v.tickets and now-v.touched>600:del self.buckets[k]
            if key not in self.buckets:
                if len(self.buckets)>=128:raise ModelServiceError('ظرفیت صف سرویس پر است؛ کمی بعد تلاش کنید.',429,'queue_capacity')
                self.buckets[key]=Bucket(rpm=self.rpm)
            b=self.buckets[key];b.touched=now;return b
    def observe(self,b,response):
        now=self.clock();headers=getattr(response,'headers',{}) or {}
        # Never retain any provider header other than numeric admission state.
        h={str(k).lower():v for k,v in headers.items()} if hasattr(headers,'items') else {}
        rpm=finite(h.get('x-ratelimit-limit-requests'))
        if rpm and rpm<b.rpm:b.rpm=rpm
        for suffix in ('requests','project-requests'):
            if finite(h.get('x-ratelimit-remaining-'+suffix))==0:
                delay=reset_seconds(h.get('x-ratelimit-reset-'+suffix))
                b.next_at=max(b.next_at,now+(delay if delay is not None else 60)+.5)
        token_limits=[]
        for suffix in ('tokens','project-tokens'):
            remaining=finite(h.get('x-ratelimit-remaining-'+suffix))
            delay=reset_seconds(h.get('x-ratelimit-reset-'+suffix))
            if remaining is not None:token_limits.append((remaining,now+(delay if delay is not None else 60)+.5))
        if token_limits:b.tokens_remaining,b.token_reset_at=min(token_limits,key=lambda p:p[0])
        if response.status_code==429:
            delay=retry_seconds(h.get('retry-after'))
            if delay is None:delay=max(filter(lambda v:v is not None,[reset_seconds(h.get('x-ratelimit-reset-requests')),reset_seconds(h.get('x-ratelimit-reset-tokens')),60]))
            b.next_at=max(b.next_at,now+delay+.5)
        elif response.status_code in (502,503,504):
            delay=retry_seconds(h.get('retry-after'))
            b.next_at=max(b.next_at,now+(delay if delay is not None else 3))
    def execute(self,transport,url,kwargs,budget):
        b=self.bucket(kwargs.get('headers',{}));ticket=object();started=self.clock()
        # This is only a minimum output reservation, not an input token estimate.
        required=finite((kwargs.get('json') or {}).get('max_output_tokens')) or 1
        with b.condition:
            if len(b.tickets)>=self.max_pending:raise ModelServiceError('صف مدل پر است؛ کمی بعد تلاش کنید.',429,'queue_full')
            b.tickets.append(ticket)
            try:
                while True:
                    now=self.clock()
                    if b.token_reset_at<=now:b.tokens_remaining=None
                    delay=max(0,b.next_at-now)
                    if b.tokens_remaining is not None and b.tokens_remaining<required:delay=max(delay,b.token_reset_at-now)
                    room=min(self.max_wait-(now-started),budget.max_seconds-budget.waited)
                    if room<0 or delay>room:
                        raise ModelServiceError('زمان انتظار ظرفیت مدل از مهلت این تحلیل بیشتر شد؛ محاسبات آماده در صورت وجود نمایش داده می‌شوند. کمی بعد تلاش کنید.',429,'queue_wait_budget',max(0,delay))
                    if not b.active and b.tickets[0] is ticket and delay<=0:break
                    before=self.clock();b.condition.wait(min(max(delay,.05),.5,max(room,.001)));budget.waited+=max(0,self.clock()-before)
                b.tickets.popleft();b.active=True;b.next_at=max(b.next_at,now+60/b.rpm+1)
            except BaseException:
                if ticket in b.tickets:b.tickets.remove(ticket)
                b.condition.notify_all();raise
        try:
            response=transport(url,**kwargs)
            with b.condition:self.observe(b,response)
            return response
        finally:
            with b.condition:b.active=False;b.touched=self.clock();b.condition.notify_all()

def configured_rpm():
    rpm=finite(os.getenv('AVALAI_REQUESTS_PER_MINUTE','3'))
    return rpm if rpm and rpm<=30000 else 3

provider_queue=ProviderQueue(rpm=configured_rpm())

def managed_transport(transport,queue=None):
    """All production POST paths pass here, including legacy planners.

    Use a test transport without this wrapper to preserve isolated calculator tests.
    """
    queue=queue or provider_queue;budget=WaitBudget()
    def send(url,**kwargs):
        u=urlsplit(url)
        if u.scheme!='https' or u.hostname not in ('api.avalai.ir','api.avalapis.ir','api.avalai.org'):
            raise ModelServiceError('دامنهٔ سرویس مدل مجاز نیست.',400,'provider_domain')
        # At most two actual attempts. Admission and Retry-After happen before each.
        for attempt in range(2):
            response=queue.execute(transport,url,kwargs,budget)
            if response.status_code==200:return response
            try:
                e=response.json().get('error',{});code=str(e.get('code') or e.get('type') or '') if isinstance(e,dict) else ''
            except (ValueError,AttributeError):code=''
            quota=response.status_code==402 or any(w in code.lower() for w in ('quota','credit','billing','balance'))
            if quota:raise ModelServiceError('اعتبار یا سهمیه سرویس کافی نیست؛ وضعیت حساب را بررسی کنید.',response.status_code,code)
            if response.status_code in (429,502,503,504) and attempt==0:continue
            if response.status_code in (429,502,503,504):raise ModelServiceError('ظرفیت سرویس پس از انتظار هم فراهم نشد؛ گزارش محاسباتی در صورت وجود نمایش داده می‌شود.',response.status_code,code)
            raise ModelServiceError('خطای ارتباط با سرویس مدل؛ کد وضعیت '+str(response.status_code),response.status_code,code)
    send._avalai_managed=True
    send.__wrapped__=getattr(transport,'__wrapped__',transport)
    send.reset_queue_budget=budget.reset
    def set_wait_budget(seconds):
        value=finite(seconds)
        if value is None or value<=0 or value>150:raise ValueError('مهلت صف باید بین صفر و ۱۵۰ ثانیه باشد.')
        budget.max_seconds=value
    send.set_queue_wait_budget=set_wait_budget
    send.queue_stats=lambda:{**budget.stats(),'configured_rpm':queue.rpm}
    return send
