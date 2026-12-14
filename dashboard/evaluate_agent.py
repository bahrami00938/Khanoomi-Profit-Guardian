"""Offline regression evaluation; never sends an API request.
Run: python evaluate_agent.py --output evaluation_results.json
Language-model acceptance criteria in evaluation_questions.json remain manual.
"""
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
from avalai_agent import dispatch
from tools import FinancialTools

def evaluate():
    root=Path(__file__).parent
    finance=FinancialTools()
    cases=json.loads((root/'evaluation_questions.json').read_text(encoding='utf-8'))
    results=[]
    for case in cases:
        row=dict(id=case['id'],question_fa=case['question_fa'],language_model_status='not_tested')
        if case['expected_tool'] is None:
            row.update(status='manual_review_required',criterion=case['acceptance_fa'])
        else:
            try:
                evidence=dispatch(finance,case['expected_tool'],json.dumps(case['arguments']))
                r=evidence['result']
                json.dumps(evidence,allow_nan=False)
                if case['id']=='loss_all':
                    assert (r['orders_checked'],r['matched_orders'],r['loss_amount'])==(784190,32020,10149858090)
                if 'orders' in r:
                    assert all(x['formula_residual']==0 for x in r['orders'])
                    assert len(r['orders'])==r['sample_count']
                    assert r['sample_count']<=case['arguments']['limit']
                if case['id']=='bridge':
                    assert r['changes']['profit']==-35625334 and r['bridge_residual']==0
                if case['id']=='trend':
                    assert len(r['below_target_months'])==4
                row.update(status='tool_checks_passed',calculation_id=evidence['calculation_id'],provenance=evidence['provenance'])
                if 'rule_summary' in r: row['rule_summary']=r['rule_summary']
            except Exception as error:
                row.update(status='failed',error=str(error))
        results.append(row)
    return dict(executed_at_utc=datetime.now(timezone.utc).isoformat(),external_requests=0,
        note='Checks evaluate deterministic tools, not live model routing or narrative correctness.',cases=results)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    result=evaluate()
    Path(args.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    counts={key:sum(x['status']==key for x in result['cases']) for key in ['tool_checks_passed','manual_review_required','failed']}
    print(json.dumps(counts))
    raise SystemExit(1 if counts['failed'] else 0)
