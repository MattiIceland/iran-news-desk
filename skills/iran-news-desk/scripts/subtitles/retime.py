import json,wave,numpy as np,sys
THR=float(sys.argv[1]) if len(sys.argv)>1 else -50
w=wave.open(sys.argv[2]);a=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768
fr=100; e=np.sqrt(np.convolve(a**2,np.ones(400)/400,'same')[::160]); db=20*np.log10(e+1e-9)
sp=db>THR
def runs_of(x,val):
  r=[];k=0
  while k<len(x):
    if x[k]==val:
      j=k
      while j<len(x) and x[j]==val: j+=1
      r.append([k,j]); k=j
    else: k+=1
  return r
for k,j in runs_of(sp,False):
  if j-k<25 and k>0 and j<len(sp): sp[k:j]=True     # pauses under 0.25 s are part of speech
cues=json.load(open(sys.argv[3])); out=[]
for i,c in enumerate(cues):
  s,t=int(round(c['start']*fr)),int(round(c['end']*fr)); seg=sp[s:t]
  rs=runs_of(seg,True)
  if not rs: print('NO SPEECH',i,c['big']); continue
  m=[rs[0]]
  for r in rs[1:]:
    if r[0]-m[-1][1]<120: m[-1][1]=r[1]
    else: m.append(r)
  m=[r for r in m if r[1]-r[0]>=20] or m
  for r0,r1 in m:
    out.append(dict(c,start=round((s+r0)/fr,2),end=round(min((s+r1)/fr+0.1,c['end']),2),img=i))
json.dump(out,open(sys.argv[4],'w'),ensure_ascii=False,indent=0)
d=[(round(o['start']-cues[o['img']]['start'],2)) for o in out]
print(len(cues),'->',len(out),'start shifts: median',np.median(d),'max',max(d))
print('split:',[ (o['img'],o['start'],o['end']) for o in out if sum(1 for p in out if p['img']==o['img'])>1])
