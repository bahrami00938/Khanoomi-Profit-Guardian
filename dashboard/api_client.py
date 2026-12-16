"""Streamlit-side HTTP client. Financial computation stays behind FastAPI."""
import os
from uuid import UUID
from urllib.parse import urlsplit
import requests
import json

class BackendError(ValueError):
    def __init__(self,message,status=None):super().__init__(message);self.status=status

def base_url():
    value=os.getenv('FINANCE_API_URL','http://127.0.0.1:8000').rstrip('/')
    u=urlsplit(value)
    if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost') or u.username or u.password:raise BackendError('آدرس API باید سرویس محلی همین رایانه باشد.')
    return value

def call(method,path,*,payload=None,api_key='',transport=None):
    headers={'X-AvalAI-Key':api_key} if api_key else {}
    try:r=(transport or requests.request)(method,base_url()+path,json=payload,headers=headers,timeout=(3,420),allow_redirects=False)
    except requests.RequestException:raise BackendError('اتصال به بک‌اند برقرار نشد؛ داشبورد را با run_dashboard.bat اجرا کنید. پس از خطای زمان انتظار، برای جلوگیری از درخواست تکراری نتیجهٔ نشست را بررسی کنید.') from None
    try:body=r.json()
    except ValueError:raise BackendError('پاسخ بک‌اند قابل‌خواندن نیست.',r.status_code) from None
    if r.status_code>=400:raise BackendError(body.get('detail','خطای سرویس تحلیل مالی.'),r.status_code)
    return body

def ask(question,request_id,session_id,history,model,base_url_value,api_key='',explain_with_model=False):
    ids=[m['request_id'] for m in history if m.get('role')=='assistant' and m.get('report') and m.get('request_id')]
    result=call('POST','/api/chat',payload=dict(question=question,request_id=request_id,session_id=session_id,history_ids=ids[-8:] if session_id else [],model=(model.strip() or None) if isinstance(model,str) else model,base_url=base_url_value,explain_with_model=explain_with_model),api_key=api_key)
    if UUID(result.get('request_id',''))!=UUID(request_id) or result.get('report',{}).get('question')!=question.strip():raise BackendError('پاسخ API مربوط به همین سؤال نیست؛ نمایش داده نشد.')
    return result

def ask_live(question,request_id,session_id,history,model,base_url_value,api_key='',explain_with_model=False,on_progress=None):
    ids=[m['request_id'] for m in history if m.get('role')=='assistant' and m.get('report') and m.get('request_id')]
    payload=dict(question=question,request_id=request_id,session_id=session_id,history_ids=ids[-8:] if session_id else [],model=(model.strip() or None) if isinstance(model,str) else model,base_url=base_url_value,explain_with_model=explain_with_model)
    try:
        with requests.post(base_url()+'/api/chat/stream',json=payload,headers={'X-AvalAI-Key':api_key} if api_key else {},timeout=(3,420),allow_redirects=False,stream=True) as response:
            if response.status_code>=400:
                status=response.status_code
                try:detail=response.json().get('detail')
                except (ValueError,AttributeError):detail=None
                if isinstance(detail,list):
                    fields=sorted({str(item.get('loc',['request'])[-1]) for item in detail if isinstance(item,dict)})
                    message='ساختار درخواست با API سازگار نیست؛ فیلدهای نیازمند اصلاح: '+', '.join(fields)
                elif isinstance(detail,str):message=detail
                elif status==404:message='مسیر گفتگوی زنده در بک‌اند پیدا نشد؛ نسخهٔ بک‌اند و رابط را هماهنگ و سرویس را دوباره اجرا کنید.'
                else:message='درخواست تحلیل توسط بک‌اند رد شد.'
                raise BackendError(message+' (HTTP '+str(status)+')',status)
            response.encoding='utf-8'
            for line in response.iter_lines(chunk_size=None,decode_unicode=True):
                if not line:continue
                event=json.loads(line)
                if event.get('type')=='progress':
                    from execution_progress import LABELS
                    stage=event.get('stage')
                    if on_progress and stage in LABELS:on_progress({**event,'label':LABELS[stage]})
                elif event.get('type')=='error':raise BackendError(event.get('detail','خطای سرویس تحلیل.'),event.get('status'))
                elif event.get('type')=='result':
                    result=event['data']
                    if UUID(result.get('request_id',''))!=UUID(request_id) or result.get('report',{}).get('question')!=question.strip():raise BackendError('پاسخ مربوط به همین سؤال نیست؛ نمایش داده نشد.')
                    return result
    except requests.RequestException:raise BackendError('ارتباط با سرویس تحلیل قطع شد؛ برای جلوگیری از اجرای دوباره، درخواست خودکار تکرار نشد.') from None
    except (json.JSONDecodeError,KeyError):raise BackendError('پاسخ سرویس تحلیل قابل‌خواندن نیست.') from None
    raise BackendError('ارتباط پیش از دریافت پاسخ نهایی پایان یافت.')

def provider_check(api_key,base_url_value,model):return call('POST','/api/provider/check',payload=dict(base_url=base_url_value,model=model),api_key=api_key)
