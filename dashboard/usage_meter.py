"""Per-question provider usage and billing ledger. Never stores prompts or keys."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import RLock
from uuid import UUID
from contextlib import contextmanager
import copy, json, sqlite3, time
import requests

def number(value):
    try:
        n=Decimal(str(value))
        return n if n.is_finite() and n>=0 else None
    except (InvalidOperation,ValueError,TypeError):return None

def count(value):
    return value if type(value) is int and value>=0 else None

def tokens(usage):
    if not isinstance(usage,dict):usage={}
    return dict(input=count(usage.get('input_tokens',usage.get('prompt_tokens'))),
        output=count(usage.get('output_tokens',usage.get('completion_tokens'))),
        cached=count((usage.get('input_tokens_details') or usage.get('prompt_tokens_details') or {}).get('cached_tokens')),
        reasoning=count((usage.get('output_tokens_details') or usage.get('completion_tokens_details') or {}).get('reasoning_tokens')))

class UsageMeter:
    def __init__(self):self.calls=[];self.started=time.perf_counter()
    def wrap(self,transport):
        def measured(url,**kwargs):
            body=kwargs.get('json') or {};name=((body.get('text') or {}).get('format') or {}).get('name','model')
            call=dict(index=len(self.calls)+1,stage=str(name)[:120],model=str(body.get('model',''))[:120],status=None,
                transaction_id=None,tokens=tokens({}),estimated_cost=None,billed_cost=None,duration_ms=0)
            self.calls.append(call);started=time.perf_counter()
            try:
                response=transport(url,**kwargs);call['status']=response.status_code
                headers=getattr(response,'headers',{}) or {}
                tid=headers.get('avalai-request-id')
                try:call['transaction_id']=str(UUID(tid)) if isinstance(tid,str) else None
                except ValueError:pass
                try:data=response.json()
                except (ValueError,TypeError,AttributeError):data={}
                if isinstance(data,dict):
                    call['tokens']=tokens(data.get('usage'))
                    estimate=data.get('estimated_cost') or (data.get('usage') or {}).get('estimated_cost')
                    if isinstance(estimate,dict):
                        call['estimated_cost']={k:str(number(estimate[k])) for k in ('unit','irt') if number(estimate.get(k)) is not None}
                return response
            except Exception:
                call['status']='network_error';raise
            finally:call['duration_ms']=round((time.perf_counter()-started)*1000)
        measured.__wrapped__=transport
        return measured
    def summary(self):
        result=summarize(self.calls,round((time.perf_counter()-self.started)*1000))
        if hasattr(self,'queue_stats'):result['provider_queue']=self.queue_stats()
        return result

def summarize(calls,duration_ms=0):
    # Reasoning is a subset of output; cached tokens are a subset of input.
    totals={k:sum(c['tokens'].get(k) or 0 for c in calls) for k in ('input','output','cached','reasoning')}
    complete=all(c['tokens']['input'] is not None and c['tokens']['output'] is not None for c in calls)
    billed=[c['billed_cost'] for c in calls if c.get('billed_cost') is not None]
    exact=len(billed)==len(calls)
    estimated=[c['estimated_cost'] for c in calls if c.get('estimated_cost')]
    def estimate(key):
        values=[number(c.get(key)) for c in estimated]
        return str(sum(values,Decimal(0))) if len(estimated)==len(calls) and all(v is not None for v in values) else None
    def summed(key):
        values=[number(c.get(key)) for c in billed]
        return str(sum(values,Decimal(0))) if all(v is not None for v in values) else None
    return dict(model_calls=len(calls),failed_calls=sum(c['status']!=200 for c in calls),tokens=totals,
        total_tokens=totals['input']+totals['output'],tokens_complete=complete,duration_ms=duration_ms,
        billing_status='local_zero' if not calls else 'confirmed' if exact else 'pending_or_unavailable',
        estimated_cost_unit=estimate('unit'),estimated_cost_irt=estimate('irt'),
        confirmed_calls=len(billed),cost_unit=summed('unit') if exact else None,
        confirmed_subtotal_unit=summed('unit'),paid_irt=summed('paid_irt') if exact else None,
        paid_grant_irt=summed('paid_grant_irt') if exact else None,calls=copy.deepcopy(calls))

class UsageLedger:
    def __init__(self,path=None):
        self.path=Path(path or Path(__file__).parent/'.runtime'/'model_usage.sqlite3');self.lock=RLock()
    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=10)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS questions (request_id TEXT PRIMARY KEY, created_at TEXT, outcome TEXT, measurement TEXT)')
            yield db
            db.commit()
        except Exception:
            db.rollback();raise
        finally:db.close()
    def save(self,rid,measurement,outcome):
        with self.lock,self.connect() as db:
            db.execute('INSERT INTO questions VALUES (?,?,?,?) ON CONFLICT(request_id) DO UPDATE SET outcome=excluded.outcome, measurement=excluded.measurement',
                (str(rid),datetime.now(timezone.utc).isoformat(),str(outcome),json.dumps(measurement,ensure_ascii=False)))
    def get(self,rid):
        with self.lock,self.connect() as db:
            row=db.execute('SELECT measurement FROM questions WHERE request_id=?',(str(rid),)).fetchone()
        return json.loads(row[0]) if row else None
    def reconcile(self,rid,api_key,transport=None):
        with self.lock:
            report=self.get(rid)
            if report is None:raise ValueError('گزارش مصرف این سؤال موجود نیست.')
            ids=list(dict.fromkeys(c['transaction_id'] for c in report['calls'] if c.get('transaction_id') and c.get('billed_cost') is None))
            if not ids:return report
            try:
                response=(transport or requests.post)('https://api.avalai.ir/user/v1/transactions/lookup',
                    headers={'Authorization':'Bearer '+api_key},json={'transaction_ids':ids},timeout=(5,45),allow_redirects=False)
                if response.status_code!=200:return {**report,'lookup_status':'unavailable','lookup_http_status':response.status_code}
                payload=response.json();transactions=payload.get('transactions',[])
                for tx in transactions:
                    if tx.get('id') not in ids:continue
                    cost=tx.get('cost') or {}
                    # Live accounts may debit IRT even though cost.unit is also supplied.
                    if cost.get('currency') not in ('UNIT','IRT') or number(cost.get('unit')) is None:continue
                    safe={k:str(number(cost[k])) for k in ('unit','paid_unit','paid_irt','paid_grant_irt') if number(cost.get(k)) is not None}
                    safe['debit_currency']=cost['currency']
                    for call in report['calls']:
                        if call.get('transaction_id')==tx['id']:
                            call['billed_cost']=safe
                            actual=tx.get('tokens') or {}
                            for name,field in (('input','prompt'),('output','completion'),('cached','cached'),('reasoning','reasoning')):
                                if call['tokens'].get(name) is None and count(actual.get(field)) is not None:call['tokens'][name]=actual[field]
                result=summarize(report['calls'],report['duration_ms']);result['lookup_status']='checked'
                if 'provider_queue' in report:result['provider_queue']=report['provider_queue']
                with self.connect() as db:db.execute('UPDATE questions SET measurement=? WHERE request_id=?',(json.dumps(result,ensure_ascii=False),str(rid)))
                return result
            except (requests.RequestException,ValueError,TypeError,AttributeError):return {**report,'lookup_status':'unavailable'}

ledger=UsageLedger()
