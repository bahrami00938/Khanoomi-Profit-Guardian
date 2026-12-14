"""Separate semantic evaluation sets. Provider blocks are not passed tests."""
import argparse,copy,json,sys,time,tomllib
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from financial_assistant import FinancialAssistant
from tools import FinancialTools
from dialogue_agent import ask_interpretation,validate_interpretation,ComparisonReferenceRequired
from conversation_state import finalize_report
from service_limits import ModelServiceError
from analysis_audit import classify

def grade(expected,interpretation,plan):
    errors=[]
    if plan['status']!=expected['status']:errors.append('status')
    relation=interpretation.get('relation')
    if expected.get('relation')=='related' and relation=='new':errors.append('relation')
    if expected.get('relation')=='new' and relation!='new':errors.append('relation')
    if plan['status']=='ready':
        if not plan['steps']:errors.append('missing_tool')
        else:
            request=plan['steps'][0]['request']
            for k,v in expected.items():
                if k not in ('status','relation') and request.get(k)!=v:errors.append(k)
    return errors

def main():
    p=argparse.ArgumentParser();p.add_argument('--split',choices=['fixed','holdout'],required=True);p.add_argument('--mode',choices=['planner','full'],default='planner');p.add_argument('--limit',type=int,default=3);p.add_argument('--cases');p.add_argument('--data-dir',type=Path,default=ROOT/'data');p.add_argument('--settings',type=Path,default=ROOT/'avalai_settings.toml');p.add_argument('--output',type=Path);args=p.parse_args()
    if not 1<=args.limit<=20:p.error('limit must be 1..20')
    cases=json.loads((ROOT/('semantic_eval_'+args.split+'.json')).read_text(encoding='utf-8'))['cases']
    if args.cases:cases=[c for c in cases if c['id'] in args.cases.split(',')]
    cases=cases[:args.limit]
    cfg=tomllib.loads(args.settings.read_text(encoding='utf-8'))
    a=FinancialAssistant(FinancialTools(args.data_dir),api_key=cfg.get('api_key',''),model=cfg.get('model',''),base_url=cfg.get('base_url',''),planner_enabled=True)
    seed=a.run('کدوم ماه ها فروش بیشتر ولی سود کمتر داشتن؟',[])
    histories={'decline':[dict(role='user',content=seed['question']),dict(role='assistant',report=seed)]}
    pending=finalize_report(dict(status='needs_clarification',question='علتش چیه؟',answer='کدام دوره؟',evidence=[],dialogue_state=dict(relation='continue',answer_kind='diagnostic',missing_fields=['comparison_periods'])), 'علتش چیه؟',histories['decline'])
    histories['pending_decline']=histories['decline']+[dict(role='user',content=pending['question']),dict(role='assistant',report=pending)]
    output=args.output or ROOT/'.runtime'/('semantic_'+args.split+'.json')
    output.parent.mkdir(exist_ok=True,parents=True)
    runs=json.loads(output.read_text(encoding='utf-8')) if output.exists() else []
    run=dict(timestamp=datetime.now(timezone.utc).isoformat(),split=args.split,mode=args.mode,cases=[])
    for case in cases:
        h=copy.deepcopy(histories.get(case['seed'],[]));entry=dict(id=case['id'],question=case['question'],expected=case['expected']);started=time.perf_counter()
        try:
            if args.mode=='planner':
                error=None
                for attempt in range(2):
                    try:
                        item=ask_interpretation(a,case['question'],h,error)
                        plan,scope=validate_interpretation(item,case['question'],h,a.finance.manifest);break
                    except ComparisonReferenceRequired as e:plan={'status':'clarify','steps':[],'clarification':str(e)};scope=None;break
                    except (ValueError,TypeError,KeyError) as e:
                        if attempt==1:raise
                        item=getattr(e,'interpretation',locals().get('item',{}))
                        error=dict(message=str(e),invalid_interpretation=item)
                entry.update(interpretation=item,validated_plan=plan,scope=scope,errors=grade(case['expected'],item,plan))
            else:
                r=a.run(case['question'],h);entry['report']=r
                if r['status']=='answered':plan=r.get('execution_plan') or {'status':'ready','steps':[{'request':r.get('request_plan',{})}]}
                else:plan={'status':'clarify' if r['status']=='needs_clarification' else r['status'],'steps':[]}
                item=r.get('interpretation') or r.get('context_state',{})
                entry['errors']=grade(case['expected'],item,plan);entry['stage']=classify(r)[0]
            entry['outcome']='passed' if not entry['errors'] else 'failed'
            if entry['errors']:entry['stage']='understanding' if set(entry['errors'])&{'relation','metric','dimension'} else 'context' if set(entry['errors'])&{'before_month','after_month','display_calendar'} else 'tool_selection_or_parameters'
        except ModelServiceError as e:entry.update(outcome='blocked',stage='provider',error=str(e))
        except Exception as e:entry.update(outcome='failed',stage='plan_validation',error=str(e),invalid_interpretation=getattr(e,'interpretation',locals().get('item',{})))
        entry['duration_ms']=round((time.perf_counter()-started)*1000);run['cases'].append(entry);print(case['id'],entry['outcome'],entry.get('errors') or entry.get('error',''),flush=True)
        run['summary']={k:sum(x['outcome']==k for x in run['cases']) for k in ('passed','failed','blocked')};run['summary']['planned_cases']=len(cases)
        output.write_text(json.dumps(runs+[run],ensure_ascii=False,indent=2),encoding='utf-8')
        if entry['outcome']=='blocked':break
    print(json.dumps(run['summary']),flush=True)

if __name__=='__main__':main()
