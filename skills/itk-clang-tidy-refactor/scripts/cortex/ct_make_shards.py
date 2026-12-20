import json, os, sys
root = os.path.expanduser('~/clangtidy-incubator')
cc = json.load(open(f'{root}/node/build-survey/compile_commands.json'))
src = f'{root}/node/src/Modules/'
files = sorted({e['file'] for e in cc if e['file'].startswith(src)})
w = {'cortex': 40, 'caudate': 40, 'dendrite': 10, 'gyrus': 60, 'hj': 40, 'putamen': 28}
order = [n for n, k in w.items() for _ in range(k)]
os.makedirs(f'{root}/shards', exist_ok=True)
out = {n: [] for n in w}
for i, f in enumerate(files):
    out[order[i % len(order)]].append(f)
for n, fs in out.items():
    open(f'{root}/shards/shard_{n}.txt', 'w').write('\n'.join(fs) + '\n')
    print(n, len(fs))
print('total', len(files))
