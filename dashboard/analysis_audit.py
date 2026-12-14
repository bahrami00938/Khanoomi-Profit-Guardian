"""Small local audit events; no raw questions, reports, keys or financial amounts."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,logging
from logging.handlers import RotatingFileHandler
from threading import Lock
_lock=Lock();_logger=None

def classify(report=None,error=None):
    report=report or {}
    if error is not None:
        from service_limits import ModelServiceError
        return ('provider','failed') if isinstance(error,ModelServiceError) else ('application','failed')
    if report.get('status')=='planning_failed':return 'plan_validation','failed'
    if report.get('execution_error'):return 'calculation','failed'
    if report.get('status')=='needs_clarification':return 'clarification','needs_input'
    if report.get('status')=='data_unavailable':return 'data_coverage','unavailable'
    if report.get('semantic_status')=='provider_unavailable_bounded_fallback':return 'provider','answered_with_fallback'
    if report.get('narrative_status')=='verified_calculation_fallback':return 'narrative','answered_with_fallback'
    return 'complete','answered'

def make_event(request_id,question,report=None,error=None,duration_ms=0):
    stage,outcome=classify(report,error);r=report or {}
    return dict(timestamp=datetime.now(timezone.utc).isoformat(),request_id=str(request_id),question_sha256=hashlib.sha256(question.encode()).hexdigest(),stage=stage,outcome=outcome,duration_ms=duration_ms,planner_attempts=r.get('planner_attempts',0),route=r.get('agent_mode'),evidence_count=len(r.get('evidence',[])),missing_fields=r.get('dialogue_state',{}).get('missing_fields',[]))

def record(event):
    global _logger
    try:
        with _lock:
            if _logger is None:
                path=Path(__file__).parent/'.runtime';path.mkdir(exist_ok=True)
                log=logging.getLogger('financial_agent_audit');log.setLevel(logging.INFO);log.propagate=False
                handler=RotatingFileHandler(path/'agent_events.jsonl',maxBytes=2_000_000,backupCount=1,encoding='utf-8');handler.setFormatter(logging.Formatter('%(message)s'));log.addHandler(handler);_logger=log
            _logger.info(json.dumps(event,ensure_ascii=False))
    except OSError:
        # Observability failure must never fabricate or replace an answer.
        pass
