"""Bounded multi-entity financial tools. Models only choose typed parameters."""
import json
from financial_query import aggregate
from financial_summary import period_bounds
from sales_growth import year_pairs

CATALOG={
 'period_profit_comparison':'مقایسه دو سال کامل برای store/product/category/brand/supplier؛ years دو سال صریح یا [] برای سال‌های کامل پوشش. metric=profit/net_revenue/margin_percent، مرتب‌سازی بر اساس تغییر همان شاخص نه مقدار مطلق؛ direction و limit حفظ می‌شود. conditions شامل profit_change_negative برای افت سود و sales_change_positive برای رشد فروش، یا profit_negative برای سود منفی دوره دوم. همه عوامل حسابداری و تطبیق دقیق سود ارائه می‌شوند؛ نبود افت صریح اعلام می‌شود.',
 'batch_margin_scenario':'سناریوی همه کالاهای دارای حاشیه کمتر از margin_threshold به target_margin با ثابت‌ماندن فروش خالص و سایر عوامل؛ product/report/profit، conditions=[margin_below_target]. تمام کالاهای منطبق محاسبه می‌شوند؛ limit فقط نمایش است. بدون کد کالا هم مجاز است، فروش و تقاضا پیش‌بینی نمی‌شوند.'}

def validate_request(tool,q,step):
 q.checked()
 if q.operation not in ('report','rank') or q.secondary_dimension or q.discount_analysis or q.discount_state!='all' or q.discount_min is not None or q.discount_max is not None:raise ValueError('این ابزار تجمیع گروه کامل می‌خواهد؛ فیلتر نرخ ردیفی یا بعد دوم پشتیبانی نمی‌شود.')
 if any((q.before_month,q.after_month,q.before_start,q.before_end,q.after_start,q.after_end)) or step['percent'] is not None or step['bind_from'] is not None:raise ValueError('پارامتر اضافی مقایسه/سناریو پشتیبانی نمی‌شود.')
 if tool=='period_profit_comparison':
  if q.dimension not in ('store','product','category','brand','supplier') or q.metric not in ('profit','net_revenue','margin_percent'):raise ValueError('بعد یا شاخص مقایسه پشتیبانی نمی‌شود.')
  if not set(q.conditions)<={'profit_change_negative','sales_change_positive','profit_negative'}:raise ValueError('شرط مقایسه سالانه نامعتبر است.')
  if step['target_margin'] is not None or step['years'] and (len(step['years'])!=2 or step['years']!=sorted(set(step['years']))):raise ValueError('دو سال متمایز و مرتب لازم است.')
 else:
  if q.dimension!='product' or q.metric!='profit' or q.conditions!=['margin_below_target'] or step['years']:raise ValueError('سناریو نیازمند product/profit و شرط margin_below_target است.')
  target=step['target_margin']
  if type(target) not in (int,float) or not 0<=target<100:raise ValueError('حاشیه هدف معتبر لازم است.')

def load(a,q,start,end):
 population=json.dumps({k:getattr(q,k) for k in ('province_ids','city_ids','customer_ids','age_min','age_max','genders','brand_ids','supplier_ids','campaign_ids')},sort_keys=True)
 return aggregate(a.engine.signature(q),start,end,q.dimension,tuple(q.category_ids),tuple(q.product_ids),population)

def compare_rows(before,after,metric,conditions):
 b={r['key']:r for r in before};a={r['key']:r for r in after};rows=[]
 for key in sorted(set(a)|set(b),key=str):
  old=b.get(key,{});new=a.get(key,{})
  changes={name:new.get(name,0)-old.get(name,0) for name in ('net_revenue','profit')}
  if 'profit_change_negative' in conditions and changes['profit']>=0:continue
  if 'sales_change_positive' in conditions and changes['net_revenue']<=0:continue
  if 'profit_negative' in conditions and new.get('profit',0)>=0:continue
  factors={name:(new.get(name,0)-old.get(name,0))*sign for name,sign in [('revenue',1),('cogs',-1),('operating_cost',-1),('refund',-1),('recovered_cost',1),('shipping_charge',1)]}
  if sum(factors.values())!=changes['profit']:raise ValueError('تطبیق عوامل سود برقرار نیست؛ پاسخ متوقف شد.')
  v0=old.get(metric);v1=new.get(metric)
  delta=v1-v0 if v0 is not None and v1 is not None else None
  rows.append({'key':key,'group_values':new.get('group_values',old.get('group_values',{})),'before':old,'after':new,'changes':changes,'metric_change':delta,'factors':factors,'bridge_residual':0})
 return rows

def margin_rows(rows,threshold,target):
 selected=[r for r in rows if r.get('net_revenue',0)>0 and r.get('margin_percent') is not None and r['margin_percent']<threshold]
 return [{'product_id':r['key'],'net_revenue':r['net_revenue'],'current_profit':r['profit'],'current_margin':r['margin_percent'],'scenario_profit':r['net_revenue']*target/100,'profit_change':r['net_revenue']*target/100-r['profit']} for r in selected]

def run(a,tool,q,step,question):
 validate_request(tool,q,step);start,end,notice=a.engine.period(q)
 facts=[];comparisons=[];checked=0
 if tool=='period_profit_comparison':
  pairs=year_pairs(start,end,q.comparison_calendar,step['years'])
  if not pairs:raise ValueError('دو سال کامل در دامنه وجود ندارد؛ سال ناقص جایگزین نشده است.')
  for y0,y1 in pairs:
   b,n=load(a,q,*period_bounds(str(y0),q.comparison_calendar));checked+=n
   c,n=load(a,q,*period_bounds(str(y1),q.comparison_calendar));checked+=n
   rows=compare_rows(b,c,q.metric,q.conditions)
   rows.sort(key=lambda r:r['metric_change'] if r['metric_change'] is not None else float('-inf'),reverse=q.direction=='desc')
   for r in rows[:q.limit]:
    facts.append({'گروه':r['key'],'سال مبنا':y0,'سال مقایسه':y1,'فروش مبنا':r['before'].get('net_revenue',0),'فروش دوره':r['after'].get('net_revenue',0),'سود مبنا':r['before'].get('profit',0),'سود دوره':r['after'].get('profit',0),'تغییر سود':r['changes']['profit'],'تغییر شاخص':r['metric_change']})
   comparisons.append({'before_year':y0,'after_year':y1,'matched_groups':len(rows),'rows':rows[:q.limit]})
  answer='مقایسهٔ '+('سال‌های کامل شمسی' if q.comparison_calendar=='jalali' else 'سال‌های کامل میلادی')+'؛ '+ '، '.join(f'{y1} نسبت به {y0}' for y0,y1 in pairs)+'.'
  if not facts:answer+=' هیچ گروهی با تمام شرط‌های سؤال یافت نشد؛ نبود افت به معنی نبود داده نیست.'
  else:
   for f in facts:answer+=f"\n\nگروه {f['گروه']}: سود از {f['سود مبنا']:,} به {f['سود دوره']:,} واحد؛ تغییر سود {f['تغییر سود']:+,} واحد."
  answer+='\n\nمرتب‌سازی بر اساس تغییر شاخص است. عوامل در شواهد محاسبات ثبت شده‌اند؛ این تجزیه، علت تجاری یا اثر قطعی تورم/تخفیف را اثبات نمی‌کند.'
  result={'comparisons':comparisons,'facts':facts,'lines_checked':checked,'source_start':start,'source_end':end}
 else:
  all_rows,checked=load(a,q,start,end)
  selected=margin_rows(all_rows,q.margin_threshold,step['target_margin']);selected.sort(key=lambda r:r['profit_change'],reverse=True)
  gain=sum(r['profit_change'] for r in selected)
  facts=[{'کد کالا':r['product_id'],'سود فعلی':r['current_profit'],'سود سناریو':r['scenario_profit'],'تغییر سود':r['profit_change']} for r in selected[:q.limit]]
  answer=f"برای {len(selected):,} کالا با حاشیه زیر {q.margin_threshold:g}٪، رسیدن به حاشیه {step['target_margin']:g}٪ با فروش خالص ثابت، سود مشارکتی را در مجموع {gain:,.2f} واحد تغییر می‌دهد."
  answer+='\n\nهمهٔ کالاهای منطبق در جمع محاسبه شده‌اند؛ تعداد نمایش جمع را محدود نمی‌کند. این فقط شکاف حسابداری است؛ تحقق آن به تغییر قیمت یا هزینه و بررسی تقاضا نیاز دارد و پیش‌بینی نیست.'
  result={'facts':facts,'selected_products':len(selected),'profit_change':gain,'rows':selected[:q.limit],'lines_checked':checked,'threshold':q.margin_threshold,'target_margin':step['target_margin'],'source_start':start,'source_end':end}
 ev=a.finance._advanced_envelope(tool,{**q.as_dict(),'years':step['years'],'target_margin':step['target_margin']},result)
 return {'status':'answered','question':question,'answer':answer+'\n\nمبلغ‌ها اسمی و به واحد هستند. '+notice,'verified_facts':facts or [{'شاخص':'تعداد گروه منطبق','مقدار':0}],'evidence':[ev],'evidence_run_ids':[ev['run_id']],'request_plan':q.as_dict(),'provider':'Python','model':None}
