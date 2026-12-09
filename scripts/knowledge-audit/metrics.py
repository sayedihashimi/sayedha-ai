import json,os,re,sys,statistics as st,collections
ROOT=os.path.expanduser('~/.claude/projects')
def human(d):
    if d.get('type')!='user' or d.get('isMeta'): return None
    c=d['message'].get('content')
    if isinstance(c,str): return c
    if isinstance(c,list) and not any(isinstance(b,dict) and b.get('type')=='tool_result' for b in c):
        return ' '.join(b.get('text','') for b in c if isinstance(b,dict))
SCRIPT=re.compile(r"(sed -i|python[^\n]*(write|replace)|Set-Content|Out-File|>\s*\S*\.md\b|cat\s*>\s*\S*\.md|\.write\()",re.I)
KN=re.compile(r'(memory|features)[/\][^\s"\']*\.md|decisions\.md|research\.md|open-questions\.md|status\.md',re.I)
def scan(path):
    recs=[json.loads(l) for l in open(path,encoding='utf-8') if l.strip()]
    segs=[];cur=None
    for d in recs:
        if d.get('isSidechain'): continue
        h=human(d)
        if h is not None and not h.startswith('<local-command') and 'Caveat:' not in h[:40]:
            cur={'bash':[],'mem':[],'kw':[]};segs.append(cur);continue
        if cur is None or d.get('type')!='assistant': continue
        for b in d['message'].get('content',[]):
            if not isinstance(b,dict) or b.get('type')!='tool_use': continue
            inp=b.get('input',{})
            if b['name'] in('Bash','PowerShell'):
                c=inp.get('command','')
                if SCRIPT.search(c) and KN.search(c): cur['bash'].append(c[:160].replace('\n',' | '))
            fp=(inp.get('file_path') or '').replace(chr(92),'/')
            if b['name'] in('Write','Edit','MultiEdit'):
                if re.search(r'\.claude/projects/[^/]+/memory/',fp): cur['mem'].append(fp)
                elif KN.search(fp): cur['kw'].append(fp)
    return segs
def report(fn,label):
    d=json.load(open(fn));R=d['rows'];S=d['sessions']
    tot=sum(v['wcost'] for v in S.values())
    cache={}
    print(f'=== {label}: {len(S)} sessions, {len(R)} runs')
    for sk in('update-knowledge','work-on-feature'):
        rs=[r for r in R if r['skill']==sk]
        sc=0;mem=0;ex=[]
        for r in rs:
            p=os.path.join(ROOT,r['sess'])
            if not os.path.exists(p): continue
            if p not in cache: cache[p]=scan(p)
            s=cache[p][r['idx']] if r['idx']<len(cache[p]) else {'bash':[],'mem':[]}
            if s['bash']: sc+=1; ex+=s['bash'][:1]
            if s['mem']: mem+=1
        print(f"{sk}: n={len(rs)} share={sum(r['wcost'] for r in rs)/tot:.1%} med_calls={st.median(r['calls'] for r in rs)} max_calls={max(r['calls'] for r in rs)} "
              f"med_secs={st.median(r['secs'] for r in rs)} med_out={st.median(r['out'] for r in rs)} med_writes={st.median(len(r['writes']) for r in rs)} script_edit_runs={sc} builtin_mem_runs={mem}")
        for e in ex[:6]: print('    $',e)
    # knowledge writes outside skill turns vs inside
    kin=kout=memout=0
    for rel in S:
        p=os.path.join(ROOT,rel)
        if not os.path.exists(p): continue
        segs=cache.get(p) or scan(p); cache[p]=segs
        idxs={r['idx'] for r in R if r['sess']==rel and r['skill']=='update-knowledge'}
        for i,s in enumerate(segs):
            if i in idxs: kin+=len(s['kw'])
            else: kout+=len(s['kw']); memout+=len(s['mem'])
    print(f'knowledge writes: in /update-knowledge={kin}, during normal work={kout}; built-in memory writes outside skill={memout}')
report(sys.argv[1],sys.argv[2])
