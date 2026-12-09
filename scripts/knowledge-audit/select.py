import json,glob,os,sys,re
ROOT=os.path.expanduser('~/.claude/projects'); since=sys.argv[1]; excl=sys.argv[2:]
out=[];allk=[]
for p in glob.glob(ROOT+'/*/*.jsonl'):
    if any(os.path.basename(p).startswith(e) for e in excl): continue
    first=None; hit=False
    for l in open(p,encoding='utf-8'):
        if first is None and '"timestamp"' in l:
            try: first=json.loads(l).get('timestamp')
            except: pass
        if re.search(r'<command-name>/?(update-knowledge|work-on-feature)</command-name>',l): hit=True
    rel=os.path.relpath(p,ROOT).replace(os.sep,'/')
    if first and first>=since:
        allk.append(rel)
        if hit: out.append(rel)
open('files.txt','w').write(''.join(f'x x {r}\n' for r in out))
open('all_since.txt','w').write('\n'.join(allk))
print(len(out),'skill sessions;',len(allk),'sessions since',since)
