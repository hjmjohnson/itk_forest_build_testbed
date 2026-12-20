import collections, glob, os, sys, yaml
root = os.path.expanduser('~/clangtidy-incubator')
Loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
seen = set()
files = collections.defaultdict(set)
count = collections.Counter()
errors = collections.Counter()
for p in sorted(glob.glob(f'{root}/results/survey/fixes_*.yaml')):
    d = yaml.load(open(p), Loader=Loader) or {}
    for diag in d.get('Diagnostics', []):
        name = diag['DiagnosticName']
        m = diag['DiagnosticMessage']
        if name == 'clang-diagnostic-error':
            errors[m['FilePath']] += 1
        reps = m.get('Replacements') or []
        for note in [m]:
            pass
        if not reps:
            continue
        key = (name, m['FilePath'], m['FileOffset'])
        if key in seen:
            continue
        seen.add(key)
        if '/src/Modules/' not in m['FilePath'] or '/ThirdParty/' in m['FilePath']:
            continue
        count[name] += 1
        files[name].add(m['FilePath'])
with open(f'{root}/results/survey/summary.tsv', 'w') as f:
    for n, c in count.most_common():
        f.write(f'{n}\t{c}\t{len(files[n])}\n')
        print(f'{n}\t{c}\t{len(files[n])}')
print('checks with fixes:', len(count), ' TUs with compile errors:', len(errors), file=sys.stderr)
