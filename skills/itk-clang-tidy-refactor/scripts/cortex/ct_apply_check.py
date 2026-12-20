import collections, glob, os, sys, yaml
import re
check, wt = sys.argv[1], sys.argv[2]
home = os.path.expanduser('~/clangtidy-incubator')
srcroot = f'{home}/node/src/'
Loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
reps = collections.defaultdict(set)
for p in sorted(glob.glob(f'{home}/results/survey/fixes_*.yaml')):
    d = yaml.load(open(p), Loader=Loader) or {}
    for diag in d.get('Diagnostics', []):
        if diag['DiagnosticName'] != check:
            continue
        for r in diag['DiagnosticMessage'].get('Replacements') or []:
            if r['FilePath'].startswith(srcroot + 'Modules/') and '/ThirdParty/' not in r['FilePath']:
                reps[r['FilePath']].add((r['Offset'], r['Length'], r['ReplacementText']))
    del d

def target_name(data, off, ln):
    tail = data[off + ln: off + ln + 600].decode('utf-8', 'replace')
    head = data[off: off + ln].decode('utf-8', 'replace')
    m = re.search(r'([A-Za-z_][\w:]*|operator\s*[^\s(]+)\s*\(', head + tail)
    return (m.group(1) if m else ''), (head + tail)[:300]

entries = set()
if check == 'misc-use-internal-linkage':
    for p in glob.glob(f'{home}/node/build-survey/Modules/**/*Driver.cxx', recursive=True):
        entries.update(re.findall(r'extern int (\w+)\(int, ?char', open(p).read()))
skipped = collections.defaultdict(list)
hdr_ids = set()
if check == 'misc-use-internal-linkage':
    for ext in ('h', 'hxx', 'hpp', 'h.in', 'hxx.in'):
        for p in glob.glob(f'{srcroot}Modules/**/*.{ext}', recursive=True):
            hdr_ids.update(re.findall(r'[A-Za-z_]\w*', open(p, errors='replace').read()))

def keep(path, data, off, ln):
    if check == 'modernize-use-equals-default':
        before = data[max(0, off - 400):off].decode('utf-8', 'replace').rstrip()
        last = before.rsplit('\n', 1)[-1].lstrip()
        if last.startswith((':', ',')):
            skipped['init-list'].append(f'{path[len(srcroot):]}')
            return False
        return True
    if check != 'misc-use-internal-linkage':
        return True
    name, ctx = target_name(data, off, ln)
    first = ctx.split('{')[0].split(';')[0]
    why = None
    if name in entries: why = 'test-entry'
    elif '_EXPORT' in first: why = 'exported'
    elif 'operator' in name: why = 'operator'
    elif '::' in name: why = 'member'
    elif 'Register__Private' in name: why = 'factory-register'
    elif name.split('::')[-1] in hdr_ids: why = 'named-in-header'
    if why:
        skipped[why].append(f'{path[len(srcroot):]}: {name}')
        return False
    return True

bad = 0
for path, rs in list(reps.items()):
    data = open(path, 'rb').read()
    rs = {(o, l, 'Self::' if (('type-parameter-' in t or '<' in t) and data[o:o + l] == b'this->') else t) for o, l, t in rs}
    rs = {r for r in rs if 'type-parameter-' not in r[2] and keep(path, data, r[0], r[1])}
    if not rs:
        del reps[path]
        continue
    reps[path] = rs
for path, rs in reps.items():
    data = open(path, 'rb').read()
    rs = sorted(rs, reverse=True)
    last = None
    for off, ln, txt in rs:
        if last is not None and off + ln > last:
            bad += 1
            continue
        data = data[:off] + txt.encode() + data[off + ln:]
        last = off
    out = wt + '/' + path[len(srcroot):]
    open(out, 'wb').write(data)
print(f'{check}: {len(reps)} files, {bad} overlapping replacements skipped')

for why, items in skipped.items():
    print(why, len(items))
open(wt + '/../' + os.path.basename(wt) + '.skipped.txt', 'w').write(''.join(f'{w}\t{i}\n' for w, its in skipped.items() for i in its))

if check == 'misc-use-internal-linkage':
    p = wt + '/Modules/Core/Common/src/itkSmapsFileParser.cxx'
    t = open(p).read()
    old = 'bool ITKCommon_EXPORT\nci_equal(char a, char b)'
    assert old in t
    open(p, 'w').write(t.replace(old, 'static bool\nci_equal(char a, char b)'))
    print('ci_equal made static')
