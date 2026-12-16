"""Local read-only HTTP boundary for the existing financial assistant."""
from collections import OrderedDict
from dataclasses import dataclass,field
from functools import lru_cache
from threading import Lock,BoundedSemaphore,Thread
from queue import SimpleQueue,Empty
from typing import Literal
from uuid import UUID,uuid4
import copy,json,math,time
from fastapi import FastAPI,HTTPException,Header
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse,StreamingResponse
from pydantic import BaseModel,ConfigDict,Field
from financial_assistant import FinancialAssistant
from tools import FinancialTools
from avalai_agent import local_settings,ALLOWED_BASE_URLS,check_connection,AgentError
from service_limits import ModelServiceError

SERVICE='revenue-guardians-api'
class ChatInput(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    question:str=Field(min_length=1,max_length=2000)
    request_id:UUID
    session_id:UUID|None=None
    history_ids:list[UUID]=Field(default_factory=list,max_length=16)
    model:str|None=Field(default=None,min_length=1,max_length=120)
    explain_with_model:bool=False
    base_url:Literal['https://api.avalai.ir/v1','https://api.avalapis.ir/v1','https://api.avalai.org/v1']|None=None

class ProviderInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    model:str|None=Field(default=None,max_length=120)
    base_url:Literal['https://api.avalai.ir/v1','https://api.avalapis.ir/v1','https://api.avalai.org/v1']|None=None

@dataclass
class Session:
    touched:float=field(default_factory=time.monotonic)
    turns:OrderedDict=field(default_factory=OrderedDict)
    lock:Lock=field(default_factory=Lock)

class SessionStore:
    def __init__(self,max_sessions=100,ttl=3600):
        self.items={};self.lock=Lock();self.max_sessions=max_sessions;self.ttl=ttl
    def get(self,session_id):
        with self.lock:
            now=time.monotonic()
            for k,v in list(self.items.items()):
                if now-v.touched>self.ttl and not v.lock.locked():del self.items[k]
            if session_id is not None:
                key=str(session_id)
                if key not in self.items:raise HTTPException(410,'نشست گفتگو منقضی شده؛ یک گفتگوی تازه شروع کنید.')
            else:
                if len(self.items)>=self.max_sessions:raise HTTPException(503,'ظرفیت نشست‌ها پر است؛ بعداً تلاش کنید.')
                key=str(uuid4());self.items[key]=Session()
            self.items[key].touched=now
            return key,self.items[key]
    def delete(self,key):
        with self.lock:
            item=self.items.get(key)
            if item and item.lock.locked():raise HTTPException(409,'پردازش این گفتگو هنوز تمام نشده است.')
            self.items.pop(key,None)

@lru_cache(maxsize=1)
def finance():return FinancialTools()

def clean_json(value):
    if isinstance(value,dict):return {str(k):clean_json(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [clean_json(v) for v in value]
    if isinstance(value,float) and not math.isfinite(value):return None
    if hasattr(value,'item'):return clean_json(value.item())
    if hasattr(value,'isoformat'):return value.isoformat()
    return value

def create_app(finance_factory=finance,assistant_factory=FinancialAssistant,settings_factory=local_settings,audit_sink=None,usage_ledger=None):
    app=FastAPI(title='Revenue Guardians · API مالی',version='1.2.1',description='تحلیل فقط‌خواندنی؛ محاسبات مالی با پایتون، بدون ابزار پرداخت یا تغییر داده.')
    app.state.sessions=SessionStore();app.state.capacity=BoundedSemaphore(2)
    @app.exception_handler(RequestValidationError)
    async def validation_error(request,error):
        # Do not echo request input, authentication headers or configuration.
        fields=sorted({'.'.join(str(x) for x in item.get('loc',())) for item in error.errors()})
        return JSONResponse(status_code=422,content={'detail':'فیلد نامعتبر درخواست: '+', '.join(fields)})
    @app.get('/health')
    def health():return {'service':SERVICE,'version':'1.2.1','status':'ok','financial_access':'read_only',
                         'planner':'integrated_contract_v3','clear_queries':'local_python_first','queue_wait_budget_seconds':25}
    @app.get('/api/summary')
    def summary(category_id:int|None=None,month:str|None=None):
        if category_id is not None and category_id not in range(1,8):raise HTTPException(422,'کد دسته باید از ۱ تا ۷ باشد.')
        f=finance_factory()
        if month is not None:
            try:return f.get_financial_summary(category_id,month)
            except ValueError as e:
                audit(error=e);raise HTTPException(422,str(e)) from None
        frame=f.frame if category_id is None else f.frame.loc[f.frame.category_l1_id.eq(category_id)]
        columns=['revenue','cogs','operating_cost','refund','recovered_cost','shipping_charge','profit','net_revenue','quantity']
        totals={k:int(frame[k].sum()) for k in columns};totals['margin_percent']=totals['profit']/totals['net_revenue']*100 if totals['net_revenue']>0 else None
        return f._envelope('api_financial_summary',{'category_id':category_id,'month':None},totals)
    @app.post('/api/provider/check')
    def provider_check(body:ProviderInput,x_avalai_key:str|None=Header(default=None,max_length=4096)):
        cfg=settings_factory()
        try:return check_connection(x_avalai_key or cfg['api_key'],body.base_url or cfg['base_url'],body.model or cfg['model'])
        except AgentError as e:raise HTTPException(502,str(e)) from None
    @app.delete('/api/sessions/{session_id}')
    def delete_session(session_id:UUID):
        app.state.sessions.delete(str(session_id));return {'deleted':True,'financial_data_changed':False}
    @app.post('/api/chat')
    def chat(body:ChatInput,x_avalai_key:str|None=Header(default=None,max_length=4096)):
        started=time.perf_counter()
        def audit(report=None,error=None):
            if audit_sink:
                from analysis_audit import make_event
                audit_sink(make_event(body.request_id,body.question,report,error,round((time.perf_counter()-started)*1000)))
        if body.session_id is None and body.history_ids:raise HTTPException(409,'برای درخواست اول، سابقهٔ نشست دیگری را ارسال نکنید.')
        key,session=app.state.sessions.get(body.session_id)
        if not session.lock.acquire(blocking=False):raise HTTPException(409,'درخواست قبلی همین گفتگو هنوز در حال پردازش است.')
        acquired=False;agent=None;rid=None;outcome='failed'
        try:
            rid=str(body.request_id);history_ids=[str(x) for x in body.history_ids]
            signature=(body.question,tuple(history_ids),body.model,body.base_url,body.explain_with_model)
            if rid in session.turns:
                old=session.turns[rid]
                if old['signature']!=signature:raise HTTPException(409,'شناسهٔ درخواست برای سؤال دیگری استفاده شده است.')
                return {'session_id':key,'request_id':rid,'report':old['report'],'replayed':True}
            if len(set(history_ids))!=len(history_ids) or any(x not in session.turns for x in history_ids):raise HTTPException(409,'سابقهٔ گفتگو با نشست بک‌اند تطبیق ندارد؛ گفتگوی تازه شروع کنید.')
            history=[]
            for hid in history_ids:
                turn=session.turns[hid]
                history.extend([{'role':'user','content':turn['question']},{'role':'assistant','report':copy.deepcopy(turn['report'])}])
            acquired=app.state.capacity.acquire(blocking=False)
            if not acquired:raise HTTPException(429,'دو تحلیل در حال اجراست؛ کمی بعد تلاش کنید.')
            cfg=settings_factory()
            agent=assistant_factory(finance_factory(),api_key=x_avalai_key or cfg['api_key'],model=body.model or cfg['model'],base_url=body.base_url or cfg['base_url'],planner_enabled=True,narrative_enabled=body.explain_with_model)
            agent.strict_planning=True
            agent.semantic_planning_enabled=True
            agent.integrated_planning_enabled=True
            # Interactive callers should not spend minutes waiting for remote
            # capacity. Respect provider resets; fail promptly instead of racing
            # the rate limit or sleeping through a long reset interval.
            transport=getattr(agent,'transport',None)
            if getattr(transport,'_avalai_managed',False) is True:
                transport.set_queue_wait_budget(25)
            try:r=agent.run(body.question,history=history)
            except ModelServiceError as e:
                audit(error=e);raise HTTPException(503,str(e)) from None
            except ValueError as e:
                audit(error=e);raise HTTPException(422,str(e)) from None
            except Exception as e:
                audit(error=e);raise HTTPException(500,'خطای داخلی در تحلیل همین درخواست؛ پاسخ قبلی جایگزین نشده است.') from None
            from execution_contract import checked_tool_report
            try:checked_tool_report(r)
            except ValueError:raise HTTPException(500,'شواهد گزارش معتبر نیست؛ پاسخ نمایش داده نشد.') from None
            if r.get('question',body.question).strip()!=body.question:raise HTTPException(500,'پاسخ با سؤال جاری مطابقت ندارد.')
            r=clean_json({**r,'question':body.question,'request_id':rid,'delivery':'fastapi'})
            audit(report=r)
            session.turns[rid]={'question':body.question,'report':r,'signature':signature}
            while len(session.turns)>80:session.turns.popitem(last=False)
            session.touched=time.monotonic()
            outcome=r.get('status','answered')
            return {'session_id':key,'request_id':rid,'report':r,'replayed':False}
        finally:
            from usage_meter import UsageMeter
            meter=getattr(agent,'usage_meter',None)
            if usage_ledger is not None and isinstance(meter,UsageMeter) and rid:
                try:usage_ledger.save(rid,meter.summary(),outcome)
                except (OSError, __import__('sqlite3').Error):pass
            if acquired:app.state.capacity.release()
            session.lock.release()
            if body.session_id is None and not session.turns:
                app.state.sessions.delete(key)
    @app.post('/api/chat/stream')
    def chat_stream(body:ChatInput,x_avalai_key:str|None=Header(default=None,max_length=4096)):
        events=SimpleQueue()
        def work():
            from execution_progress import progress_scope,emit
            count=0
            def progress(event):
                nonlocal count
                if count<60:
                    events.put({'type':'progress',**event});count+=1
            try:
                with progress_scope(progress):
                    emit('understanding')
                    result=chat(body,x_avalai_key)
                    emit('preparing_answer')
                    events.put({'type':'result','data':result})
            except HTTPException as error:
                events.put({'type':'error','status':error.status_code,'detail':error.detail})
            except Exception:
                events.put({'type':'error','status':500,'detail':'خطای داخلی در تحلیل همین درخواست.'})
        def stream():
            Thread(target=work,daemon=True).start()
            while True:
                try:event=events.get(timeout=5)
                except Empty:
                    yield json.dumps({'type':'heartbeat'})+'\n';continue
                yield json.dumps(event,ensure_ascii=False,allow_nan=False)+'\n'
                if event['type'] in ('result','error'):break
        return StreamingResponse(stream(),media_type='application/x-ndjson',headers={'Cache-Control':'no-store','X-Accel-Buffering':'no'})

    @app.post('/api/sessions/{session_id}/usage/{request_id}/refresh')
    def refresh_usage(session_id:UUID,request_id:UUID,x_avalai_key:str|None=Header(default=None,max_length=4096)):
        key,session=app.state.sessions.get(session_id)
        if not session.lock.acquire(blocking=False):raise HTTPException(409,'تحلیل همین گفتگو هنوز تمام نشده است.')
        try:
            turn=session.turns.get(str(request_id))
            if turn is None:raise HTTPException(404,'این سؤال متعلق به نشست نیست.')
            if usage_ledger is None:raise HTTPException(503,'ثبت هزینه فعال نیست.')
            try:usage=usage_ledger.reconcile(request_id,x_avalai_key or settings_factory()['api_key'])
            except ValueError as e:raise HTTPException(404,str(e)) from None
            turn['report']['model_usage']=usage
            return usage
        finally:session.lock.release()
    return app

from analysis_audit import record
from usage_meter import ledger
app=create_app(audit_sink=record,usage_ledger=ledger)
