"""Run the first scenario and save the complete traceable result."""
import json
from pathlib import Path
import sys
from tools import FinancialTools

def main():
    sys.stdout.reconfigure(encoding='utf-8')
    tools=FinancialTools()
    result=tools.explain_profit_change(7,'2025-10','2025-11')
    output=Path(__file__).resolve().parent/'reports'
    output.mkdir(exist_ok=True)
    (output/'category_7_2025_10_vs_11.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    r=result['result']
    print('دستهٔ ۷: نوامبر ۲۰۲۵ نسبت به اکتبر ۲۰۲۵')
    print(f"تغییر فروش خالص: {r['changes']['net_revenue']:,} واحد")
    print(f"تغییر سود: {r['changes']['profit']:,} واحد")
    print('\nاثر عوامل بر سود:')
    for f in r['factors']:
        print(f"{f['label_fa']}: {f['profit_effect']:+,}")
    print(f"\nاختلاف کنترل: {r['bridge_residual']}")
    print('گزارش کامل:',output/'category_7_2025_10_vs_11.json')

if __name__=='__main__':
    main()
