"""Local stage-level diagnostics. Never persist credentials or transport payloads."""
import hashlib,json,sqlite3,uuid
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path

def stage_results(report):
    status=report.get('status')
    plan=report.get('execution_plan')
    return {
      'planning': 'failed' if status=='planning_failed' else 'validated' if plan else 'bounded_route',
      'tool_selection': 'failed' if status=='planning_failed' else 'contract_validated_not_independently_graded' if plan else 'not_independently_evaluated',
      'calculation': 'failed' if report.get('execution_error') else 'executed' if report.get('evidence') else 'not_run',
      'answer': 'failed' if report.get('coverage_error') else 'needs_input' if status=='needs_clarification' else 'not_independently_evaluated',
    }

def persist(question,report,path=None):
    trace_id=str(uuid.uuid4())
    stages=stage_results(report)
    # Whitelist analytical fields. No API key, headers, raw provider body or narrative draft.
    fields=('execution_plan','request_plan','interpretation','invalid_interpretation',
            'planning_validation_error','execution_error','coverage_error','planner_attempts',
            'execution_trace','dialogue_state','agent_mode','status','planner_attempt_log')
    payload={key:report[key] for key in fields if key in report}
    payload['stages']=stages
    target=Path(path) if path else Path(__file__).parent/'.runtime'/'planner_audit.sqlite3'
    try:
        target.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(target,timeout=5)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS planner_events (trace_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, question_hash TEXT NOT NULL, payload TEXT NOT NULL)')
            db.execute('INSERT INTO planner_events VALUES (?,?,?,?)',(trace_id,datetime.now(timezone.utc).isoformat(),hashlib.sha256(question.encode()).hexdigest(),json.dumps(payload,ensure_ascii=False,allow_nan=False)))
            db.commit()
        return {'trace_id':trace_id,'recorded':True,'stages':stages}
    except (OSError,sqlite3.Error,TypeError,ValueError):
        return {'trace_id':trace_id,'recorded':False,'stages':stages}
