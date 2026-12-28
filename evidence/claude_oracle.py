from fractions import Fraction
import csv,json,random,subprocess,sys,tempfile
from pathlib import Path
r=random.Random(2881);script=Path(sys.argv[1]).resolve();actual=[]
def text(value):
 n=value*1000000;assert n.denominator==1
 n=n.numerator;q,rem=divmod(abs(n),1000000)
 return ('-' if n<0 else '')+str(q)+(('.'+f'{rem:06d}'.rstrip('0')) if rem else '')
with tempfile.TemporaryDirectory() as t:
 p=Path(t)/'m.json';obs=Path(t)/'raw.csv'
 for i in range(40):
  rows=[f'R{j}' for j in range(r.randint(1,6))];cols=[f'C{j}' for j in range(r.randint(1,5))]
  observations=[(r.choice(rows),r.choice(cols),Fraction(r.randrange(-20000000,20000000),1000000)) for j in range(r.randint(0,60))]
  table={(a,b):sum((v for x,y,v in observations if (a,b)==(x,y)),Fraction()) for a in rows for b in cols}
  rt={a:sum((v for (x,y),v in table.items() if x==a),Fraction()) for a in rows}
  ct={b:sum((v for (x,y),v in table.items() if y==b),Fraction()) for b in cols}
  grand=sum(rt.values(),Fraction())
  with obs.open('w',newline='') as f:
   w=csv.writer(f);w.writerow(('row','column','value'));w.writerows((a,b,text(v)) for a,b,v in observations)
  base={'schema_version':1,'rows':rows,'columns':cols,'evidence':'complete','claims':{'cells':[{'row':a,'column':b,'value':text(v)} for (a,b),v in table.items()],'row_totals':[{'row':a,'value':text(v)} for a,v in rt.items()],'column_totals':[{'column':b,'value':text(v)} for b,v in ct.items()],'grand_total':text(grand)}}
  for fault in ('none','missing','incomplete','cell','grand','axis_conflict'):
   d=json.loads(json.dumps(base));c=d['claims'];expected='PASS' if fault=='none' else 'REVIEW' if fault in ('missing','incomplete') else 'FAIL'
   if fault=='missing':c['grand_total']=None
   if fault=='incomplete':d['evidence']='unknown'
   if fault=='cell':c['cells'][0]['value']=text(Fraction(c['cells'][0]['value'])+Fraction(1,1000000))
   if fault=='grand':d['evidence']='incomplete';c['row_totals']=[];c['column_totals']=[];c['grand_total']=text(grand+1)
   if fault=='axis_conflict':d['evidence']='unknown';c['grand_total']=None;c['cells']=[];c['row_totals'][0]['value']=text(Fraction(c['row_totals'][0]['value'])-1)
   p.write_text(json.dumps(d));proc=subprocess.run([sys.executable,str(script),str(p),str(obs)],capture_output=True,text=True)
   a=json.loads(proc.stdout); assert a['status']==expected and proc.returncode=={'PASS':0,'REVIEW':1,'FAIL':2}[expected],(fault,a)
   if fault=='none':assert Fraction(a['observed_grand_total'])==grand
   actual.append({'trial':i,'fault':fault,'expected':expected,'observed':a['status'],'exit':proc.returncode})
print(json.dumps({'cases':len(actual),'rows':actual},sort_keys=True))
