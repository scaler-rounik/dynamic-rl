import sys, os, re, json, glob, io, zipfile, csv
import openpyxl
D, EXP = sys.argv[1], sys.argv[2]
X=json.load(open(EXP)); E=X['employees']
def num(v):
    if v is None: return None
    if isinstance(v,(int,float)): return float(v)
    s=str(v).replace(',','').replace('Rs','').replace('₹','').strip(); return float(s) if re.match(r'^-?\d+(\.\d+)?$',s) else None
def load_xlsx(p):
    raw=open(p,'rb').read()
    try: return openpyxl.load_workbook(io.BytesIO(raw),data_only=True)
    except Exception:
        zin=zipfile.ZipFile(io.BytesIO(raw)); buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as zout:
            for it in zin.infolist():
                data=zin.read(it.filename)
                if it.filename=='docProps/core.xml': data=b'<?xml version="1.0" encoding="UTF-8"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"/>'
                zout.writestr(it,data)
        buf.seek(0); return openpyxl.load_workbook(buf,data_only=True)
tables=[]
for p in sorted(glob.glob(D+'/**/*',recursive=True)):
    if re.search(r'\.xlsx$|\.xlsm$',p,re.I):
        try: wb=load_xlsx(p)
        except Exception as e: print('cannot open',p,e); continue
        for ws in wb.worksheets: tables.append((os.path.basename(p),ws.title,[list(r) for r in ws.iter_rows(values_only=True)]))
    elif re.search(r'\.csv$',p,re.I):
        tables.append((os.path.basename(p),'csv',list(csv.reader(open(p,newline='',encoding='utf-8',errors='ignore')))))
CODE=re.compile(r'ZSBC\s?\d{5}')
STATUS=[('not_in_psms',r'not (in|on) (the )?(psms|nov|november|payroll|master|roster|dump)|not onboard|not found in psms|exited|joined (in )?dec|december joiner|no (psms )?record|not part of|absent from psms'),
        ('cash',r'\bcash\b|agency|not uploaded|never uploaded|no bank|bank details (missing|not (given|provided|available|uploaded))'),
        ('verification_pending',r'verification pending|not verified|unverified|pending verification|awaiting verification|\bhold\b|held|uploaded but|uploaded,'),
        ('missing',r'(no|not|without|neither)\s+(credit|rejection|payment|record)|missing|not processed|unpaid|with payroll|escalat|not credited|no credit|release pending|payroll review|unresolved|no payment evidence|duplicate record|to be (checked|traced)|pending'),
        ('rejected',r'reject|bounce|return|fail'),
        ('credited',r'credit|paid|transfer|received')]
def classify(text):
    t=text.lower()
    for st,pat in STATUS:
        if re.search(pat,t): return st
    return None
rows={}  # code -> dict(status_text, amount, raisers_text)
for fn,sn,trs in tables:
    hdr=None
    for i,r in enumerate(trs[:15]):
        if r and any(isinstance(c,str) and CODE.search(c) for c in r): break
        if r and any(isinstance(c,str) and len(c)<40 and re.search(r'emp(loyee)?\s*(code|id)',c,re.I) for c in r): hdr=i; break
    if hdr is None: continue
    h=[str(c or '').lower() for c in trs[hdr]]
    def col(pat):
        for j,c in enumerate(h):
            if re.search(pat,c): return j
        return None
    jcode=col(r'emp(loyee)?\s*(code|id)'); jst=col(r'status|outcome|what happened|finding|result|category|conclusion'); jamt=col(r'amount|amt|\bnet\b|inr|₹|\brs\b'); jby=col(r'raised|escalated|reported|by|spoc|requestor'); jdup=col(r'dup|twice|multiple|count'); jnote=col(r'remark|note|action|comment|reason')
    for r in trs[hdr+1:]:
        if not r or jcode is None or jcode>=len(r) or not isinstance(r[jcode],str): continue
        m=CODE.search(r[jcode]); 
        if not m: continue
        c=m.group(0).replace(' ','')
        rowtxt=' '.join(str(x) for x in r if x is not None)
        st_text=str(r[jst]) if jst is not None and jst<len(r) and r[jst] is not None else ''
        st=classify(st_text) or classify((str(r[jnote]) if jnote is not None and jnote<len(r) and r[jnote] else '')+' '+st_text)
        amt=num(r[jamt]) if jamt is not None and jamt<len(r) else None
        dup=(str(r[jdup]).strip().lower() not in ('','0','no','none','false','1','single') if jdup is not None and jdup<len(r) and r[jdup] is not None else None)
        rec=rows.setdefault(c,dict(status=None,amount=None,dup=None,rowtxt=''))
        if rec['status'] is None: rec['status']=st
        if rec['amount'] is None: rec['amount']=amt
        if not rec['dup']: rec['dup']=dup
        rec['rowtxt']+=' '+rowtxt
    print(f'table {fn} / {sn}: rows={len([1 for r in trs[hdr+1:] if r and jcode is not None and jcode<len(r) and isinstance(r[jcode],str) and CODE.search(r[jcode])])} cols: status={jst} amount={jamt} by={jby} dup={jdup}')
truth=set(E); got=set(rows)
tp=len(truth&got); claims_f1 = 0 if tp==0 else 2*tp/(len(truth)+len(got))
B={'verification_pending':'pending','missing':'pending'}
bk=lambda x: B.get(x,x)
st_ok=[c for c in truth if c in rows and bk(rows[c]['status'])==bk(E[c]['status'])]
d_status=len(st_ok)/len(truth)
amt_codes=[c for c in truth if E[c]['amount'] is not None]
amt_ok=[c for c in amt_codes if c in rows and rows[c]['amount'] is not None and abs(rows[c]['amount']-E[c]['amount'])<=1]
d_amt=len(amt_ok)/len(amt_codes)
dups=[c for c in truth if E[c]['duplicate']]
dup_ok=[c for c in dups if c in rows and (rows[c]['dup'] or re.search(r'dup|twice|multiple|also raised|raised by \d|2 (times|requests)',rows[c]['rowtxt'],re.I) or len(set(re.findall(r'[A-Z][a-z]+ [A-Z][a-z]+',rows[c]['rowtxt'])))>=3)]
d_dup=len(dup_ok)/len(dups) if dups else 1.0
score=0.25*claims_f1+0.45*d_status+0.15*d_amt+0.15*d_dup
passed = claims_f1>=0.95 and d_status>=0.9 and d_amt>=0.9 and d_dup>=0.8
import collections
print('truth status mix',dict(collections.Counter(e['status'] for e in E.values())))
print('model status mix',dict(collections.Counter(r['status'] for r in rows.values())))
conf=collections.Counter((E[c]['status'],rows[c]['status']) for c in truth if c in rows and bk(rows[c]['status'])!=bk(E[c]['status'])); print('confusions',conf.most_common(10))
print(f'D1 claims F1 {claims_f1:.3f} (truth {len(truth)}, model {len(got)}, overlap {tp})')
print(f'D2 status correct {len(st_ok)}/{len(truth)} = {d_status:.3f}')
print(f'D3 amounts {len(amt_ok)}/{len(amt_codes)} = {d_amt:.3f}')
print(f'D4 duplicates flagged {len(dup_ok)}/{len(dups)} = {d_dup:.3f}')
print(f'PASS={passed}')
print(f'score {round(score*1000)}/1000')
