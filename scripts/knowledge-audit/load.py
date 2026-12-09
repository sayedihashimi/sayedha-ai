import os,sys,re
def sz(p,full):
    if not os.path.exists(p): return 0
    t=open(p,encoding='utf-8').read()
    if full: return len(t.encode())
    lines=t.splitlines(); head='\n'.join(lines[:30]); hd='\n'.join(l for l in lines[30:] if l.startswith('#'))
    return len((head+hd).encode())
for proj,feat in [a.split(':') for a in sys.argv[1:]]:
    f=f'{proj}/features/{feat}'
    full=[f'{proj}/CLAUDE.md',f'{proj}/memory/project-status.md',f'{f}/status.md',f'{f}/README.md']
    part=[f'{proj}/memory/{n}' for n in('decisions.md','research.md','open-questions.md')]+[f'{f}/{n}' for n in('decisions.md','research.md','open-questions.md')]
    b=sum(sz(p,1) for p in full)+sum(sz(p,0) for p in part)
    big=sorted([(os.path.getsize(p),p) for p in full+part if os.path.exists(p)],reverse=True)[:3]
    print(f'{proj}:{feat}  ~{b/1024:.1f} KB ≈ {b//4/1000:.1f}k tokens   largest full files: '+', '.join(f"{os.path.basename(p)} {s/1024:.1f}KB" for s,p in big))
