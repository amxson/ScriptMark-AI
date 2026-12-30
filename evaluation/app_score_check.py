"""Runs the application's own scorer on the fresh test set (must reproduce experiment.py)."""
import sys
sys.path[:0]=['backend','evaluation']
from types import SimpleNamespace as N
from app.pipeline import scoring
from scoring_test import QUESTIONS, TEST
def q(k):
    p,m,a,c=QUESTIONS[k]; return N(prompt=p,max_mark=m,model_answer=a,criteria=[N(description=d,weight=w) for d,w in c])
errs=[];right=wrong=0
for k,ans,v,kind in TEST:
    r=scoring.score_answer(q(k),ans)
    got=''.join('1' if e['status']=='met' else '0' for e in r['evidence'])
    errs.append(abs(r['score']-sum(c.weight for c,x in zip(q(k).criteria,v) if x=='1')))
    right+=sum(a==b for a,b in zip(got,v)); wrong+=sum(a=='1' and b=='0' for a,b in zip(got,v))
print(scoring.model_name(), 'MAE %.2f correct %d wrong %d'%(sum(errs)/len(errs),right,wrong))
