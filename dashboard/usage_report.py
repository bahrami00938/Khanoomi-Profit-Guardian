"""Export measured requests; optionally refresh billing, never calls a model."""
import argparse,csv,json
from usage_meter import ledger

def main():
    p=argparse.ArgumentParser();p.add_argument('--reconcile',action='store_true');p.add_argument('--output',default='model_usage_report.csv');a=p.parse_args()
    with ledger.connect() as db:rows=db.execute('SELECT request_id,created_at,outcome,measurement FROM questions ORDER BY created_at').fetchall()
    key=''
    if a.reconcile:
        from avalai_agent import local_settings
        key=local_settings()['api_key']
    result=[]
    for rid,date,outcome,raw in rows:
        s=ledger.reconcile(rid,key) if a.reconcile else json.loads(raw)
        result.append(dict(request_id=rid,created_at=date,outcome=outcome,model_calls=s['model_calls'],failed_calls=s['failed_calls'],input_tokens=s['tokens']['input'],output_tokens=s['tokens']['output'],total_tokens=s['total_tokens'],tokens_complete=s['tokens_complete'],billing_status=s['billing_status'],cost_UNIT=s['cost_unit'],confirmed_subtotal_UNIT=s['confirmed_subtotal_unit'],paid_IRT=s['paid_irt'],grant_IRT=s['paid_grant_irt'],duration_ms=s['duration_ms']))
    if result:
        with open(a.output,'w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(result[0]));writer.writeheader();writer.writerows(result)
    print(json.dumps({'questions':len(result),'confirmed':sum(r['billing_status'] in ('confirmed','local_zero') for r in result),'pending':sum(r['billing_status']=='pending_or_unavailable' for r in result),'output':a.output},ensure_ascii=False))

if __name__=='__main__':main()
