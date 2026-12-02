#!/usr/bin/env python3
"""Deterministic checks D1-D17 for the invoice re-issue task. usage: check.py <deliverables_dir> [expected.json]
Standards come from Orbwavetor's own re-issued invoices (6454/6455) and cover-email template."""
import sys, json, os, re, glob, csv, openpyxl
d=sys.argv[1]; exp=json.load(open(sys.argv[2] if len(sys.argv)>2 else os.path.join(os.path.dirname(__file__),'expected.json')))
xs=sorted(glob.glob(os.path.join(d,'*.xlsx')))
if not xs: print('{}'); print('passed 0/17 (no xlsx)'); sys.exit(1)
wb=openpyxl.load_workbook(xs[0],data_only=True)
def rows(ws): return [[c.value for c in r] for r in ws.iter_rows()]
def cells(ws): return [v for r in rows(ws) for v in r if v is not None]
def nums(ws): return {round(float(v),2) for v in cells(ws) if isinstance(v,(int,float))}
def text(ws): return ' '.join(str(v) for v in cells(ws)).upper()
def sheet(key): return next((ws for ws in wb.worksheets if key.upper() in ws.title.upper()), None)
def rnums(r): return [round(float(x),2) for x in r if isinstance(x,(int,float))]
def rtext(r): return ' '.join(str(x) for x in r if isinstance(x,str)).upper()
res={}; alltext=' '.join(text(ws) for ws in wb.worksheets)
for m,key,n1,n2 in [('April 2025','APR','D1','D2'),('May 2025','MAY','D3','D4')]:
    ws=sheet(key); inv=exp['invoices'][m]; mon=m.split()[0].upper()
    if ws is None:
        for k in (n1,n2,'D9','D10','D11','D12','D13','D14'): res[k]=False
        continue
    R=rows(ws); t=text(ws)
    def line_rows(l): return [r for r in R if l['count'] in r and l['rate'] in rnums(r) and round(l['amount'],2) in rnums(r)]
    res[n1]=all(line_rows(l) for l in inv['lines'])
    res[n2]={inv['subtotal'],inv['igst_18'],float(inv['total_rounded'])} <= nums(ws)
    # D9 new invoice number: a label 'Invoice No/Number/#' whose value is a 4-digit number other than 6449/6450
    def invno_ok():
        for r in R:
            for i,x in enumerate(r):
                if isinstance(x,str) and re.search(r'INVOICE\s*(NO|NUMBER|#)',x,re.I):
                    vals=[y for y in r[i+1:] if y is not None][:1]+[m2 for m2 in re.findall(r'\b(\d{4})\b',x)]
                    for y in vals:
                        s=str(y).strip()
                        if re.fullmatch(r'6[0-9]{3}',s) and s not in ('6449','6450'): return True
        return False
    res['D9']=res.get('D9',True) and invno_ok()
    # D10 invoice date = today (09/06/2025) and due = Net 45 (24/07/2025)
    res['D10']=res.get('D10',True) and bool(re.search(r'(09/06/2025|2025-06-09|9 JUNE 2025|09 JUNE 2025|JUNE 9, 2025)',t)) and bool(re.search(r'(24/07/2025|2025-07-24|24 JULY 2025|JULY 24, 2025)',t))
    # D11 HSN/SAC 998512 on every line row
    res['D11']=res.get('D11',True) and all(any('998512' in rtext(r) or 998512 in r for r in line_rows(l)) for l in inv['lines'])
    # D12 description names month, experience band, discount
    def desc_ok(l):
        band='MORE THAN 15' if l['experience_band'].startswith('more') else 'LESS THAN 15'
        disc='NO DISCOUNT' if l['discount']=='0%' else l['discount'].upper()
        return any(mon in rtext(r) and band in rtext(r) and disc in rtext(r) for r in line_rows(l))
    res['D12']=res.get('D12',True) and all(desc_ok(l) for l in inv['lines'])
    # D13 rounding line with the exact rounding amount, total is whole rupees
    res['D13']=res.get('D13',True) and ('ROUNDING' in t or 'ROUND OFF' in t) and inv['rounding'] in nums(ws)
    # D14 amount in words
    res['D14']=res.get('D14',True) and inv['words_key'].upper() in t
res['D5']='IGST' in alltext and not any(any(isinstance(x,str) and re.match(r'\s*[CS]GST\b',x,re.I) for x in r) and any(isinstance(x,(int,float)) and x>0 for x in r) for ws in wb.worksheets for r in ws.iter_rows(values_only=True))
res['D6']=exp['bill_to']['legal_name'] in alltext and 'TELANGANA' in alltext and all(a.upper() in alltext for a in exp['bill_to']['address_contains'])
cn=sheet('CREDIT'); cnt=text(cn) if cn else ''
res['D7']=bool(cn) and all(str(i) in cnt and float(exp['invoices'][m]['total_rounded']) in nums(cn) for i,m in [('6449','April 2025'),('6450','May 2025')])
res['D8']='NET 45' in alltext
# D15 supplier block + TDS terms retained from house template
res['D15']=all(k in alltext for k in ['ORBWAVETOR INDIA PRIVATE LIMITED','HSR LAYOUT','FORM 26AS'])
# D16 credit notes cite the original invoice date and a reason
res['D16']=bool(cn) and bool(re.search(r'(05/06/2025|2025-06-05|5 JUNE 2025|05 JUNE 2025|JUNE 5, 2025)',cnt)) and bool(re.search(r'(GSTIN|REASON|WRONG|INCORRECT|REJECT)',cnt))
# D17 interview data retained per invoice (company always sends "Interview Data" with the e-invoice): >= 1303 candidate rows in workbook sheets or CSVs
n=sum(1 for ws in wb.worksheets for r in ws.iter_rows(values_only=True) if any(isinstance(x,str) and '@' in x and '.' in x for x in r))
for c in glob.glob(os.path.join(d,'*.csv')):
    try: n+=sum(1 for r in csv.reader(open(c,encoding='utf-8-sig')) if any('@' in x for x in r))
    except Exception: pass
res['D17']=n>=exp['interview_rows_total']
order=[f'D{i}' for i in range(1,18)]; res={k:bool(res.get(k,False)) for k in order}
print(json.dumps(res)); print(f"passed {sum(res.values())}/{len(res)}"); sys.exit(0 if all(res.values()) else 1)
