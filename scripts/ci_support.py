#!/usr/bin/env python3
"""Small CI adapters. No repository/account configuration or deployment calls."""
import argparse
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r'\d+\.\d+\.\d+\Z')
# Exact success summaries emitted by the npm test suites, in package.json order.
# Keep suite identity/counts, so an omitted suite cannot be hidden by another's total.
FRONTEND_SUMMARIES = {
    'dom': 'TOTAL 32 passed',
    'workflows': 'TOTAL 33 workflow tests passed',
    'controls': 'TOTAL 15 control tests passed',
    'media': 'TOTAL 29 media and news tests passed',
    'recovery': 'TOTAL 42 recovery edge tests passed (Node/jsdom)',
    'users-data': 'TOTAL 62 user data checks passed (Node/jsdom)',
    'enterprise': 'TOTAL 13 enterprise preview tests passed',
    'boundaries': 'TOTAL 75 refactor boundary checks passed (Node/jsdom)',
    'bulk-publish': 'TOTAL 7 catalog bulk publish checks passed (Node/jsdom)',
    'login': 'TOTAL 48 passed, 0 failed (Node/jsdom static login demo)',
    'presentation': 'TOTAL 52 presentation checks passed',
    'pagination': 'TOTAL 254 pagination checks passed (Node/jsdom)',
    'extensions': 'TOTAL 5 extensions guide tests passed',
    'palettes': 'TOTAL 248 palette checks passed',
    'icons': 'TOTAL 361 icon checks passed',
    'analytics': 'TOTAL 64 analytics checks passed',
    'chart-libraries': 'TOTAL 78 chart library checks passed',
    'analysis-lab': 'TOTAL 63 analysis lab checks passed',
    'shared-css': 'TOTAL 4 shared login CSS checks passed',
    'navigation': 'TOTAL 25 preview navigation scenarios passed',
    'flows': 'TOTAL 78 flow demo checks passed',
    'interactive-workbench': 'TOTAL 1 interactive workbench integration scenario passed',
}
FRONTEND_COUNTS = {name: int(summary.split()[1]) for name, summary in FRONTEND_SUMMARIES.items()}
FRONTEND_TOTAL = sum(FRONTEND_COUNTS.values())
NAVIGATION_TOTAL = 123
ENHANCEMENT_TOTAL = 120
COMMAND_PALETTE_TOTAL = 25
PRINT_TOTAL = 26
MESSAGE_TOTAL = 26
MARKDOWN_TOTAL = 15
DAILY_CHART_TOTAL = 5
CATEGORY_CHART_TOTAL = 4
APPEARANCE_TOTAL = 36
CAPTCHA_TOTAL = 16
CAPTCHA_DIALOG_TOTAL = 16
THEME_JS_TOTAL = NAVIGATION_TOTAL + COMMAND_PALETTE_TOTAL + APPEARANCE_TOTAL + ENHANCEMENT_TOTAL + PRINT_TOTAL + MESSAGE_TOTAL + MARKDOWN_TOTAL + DAILY_CHART_TOTAL + CATEGORY_CHART_TOTAL + CAPTCHA_TOTAL + CAPTCHA_DIALOG_TOTAL

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frontend_contract(root=ROOT):
    """Require the npm test command to execute exactly the registered suites."""
    scripts = read(Path(root) / 'package.json').get('scripts', {})
    if not isinstance(scripts, dict) or not isinstance(scripts.get('test'), str):
        raise ValueError('Missing npm test script for frontend suite contract')
    names = ['format:check', 'check', *('test:' + name for name in FRONTEND_SUMMARIES)]
    commands = [part.strip() for part in scripts['test'].split('&&')]
    if commands != ['npm run ' + name for name in names]:
        raise ValueError('npm test script sequence differs from frontend suite contract')
    if any(not isinstance(scripts.get(name), str) or not scripts[name].strip() for name in names):
        raise ValueError('Missing npm script definition for frontend suite contract')
    return list(FRONTEND_SUMMARIES)


def check_node_summaries(logs):
    """Read the exact suite contract only; this is not a complete CI receipt."""
    frontend_contract()
    logs = Path(logs)
    for name, pattern, summaries in [
        ('frontend', r'^TOTAL\b.*$', list(FRONTEND_SUMMARIES.values())),
        ('navigation', r'^\d+ (?:navigation|command palette|appearance) DOM scenarios .+$', [
            f'{NAVIGATION_TOTAL} navigation DOM scenarios passed (3 Django script versions).',
            f'{COMMAND_PALETTE_TOTAL} command palette DOM scenarios passed.',
            f'{APPEARANCE_TOTAL} appearance DOM scenarios passed (3 Django script versions).',
        ]),
        ('enhancements', r'^(?:TOTAL\b.*|\d+ (?:print|message|markdown|daily chart|category chart) DOM scenarios .+)$', [
            f'TOTAL {ENHANCEMENT_TOTAL} changelist enhancement tests passed',
            f'{PRINT_TOTAL} print DOM scenarios passed.',
            f'{MESSAGE_TOTAL} message DOM scenarios passed.',
            f'{MARKDOWN_TOTAL} markdown DOM scenarios passed.',
            f'{DAILY_CHART_TOTAL} daily chart DOM scenarios passed.',
            f'{CATEGORY_CHART_TOTAL} category chart DOM scenarios passed.',
        ]),
        ('captcha', r'^TOTAL\b.*$', [f'TOTAL {CAPTCHA_TOTAL} CAPTCHA enhancement tests passed']),
        ('captcha-dialog', r'^(?:1\.\.\d+|# (?:tests|pass|fail|cancelled|skipped|todo) \d+)$', [
            f'1..{CAPTCHA_DIALOG_TOTAL}', f'# tests {CAPTCHA_DIALOG_TOTAL}',
            f'# pass {CAPTCHA_DIALOG_TOTAL}', '# fail 0', '# cancelled 0', '# skipped 0', '# todo 0',
        ]),
    ]:
        content = (logs / (name + '.log')).read_text(encoding='utf-8')
        if re.findall(pattern, content, re.M) != summaries or re.search(r'^(?:FAIL|FAILED|not ok)\b', content, re.M):
            raise ValueError('Missing, duplicate, or failed Node test evidence: ' + name)
    return {'kind': 'node-suite-contract', 'status': 'passed', 'frontend': FRONTEND_TOTAL,
            'frontend_suites': dict(FRONTEND_COUNTS), 'theme_js': THEME_JS_TOTAL,
            'boundary': 'Suite summaries only; no install, runtime, step, or complete CI evidence.'}


def plan(scope, root=ROOT):
    if scope not in ('quick', 'full'):
        raise ValueError('scope must be quick or full')
    config = read(root / 'ci/matrix.json')
    cells = read(root / 'django-theme/scripts/test-matrix.json')['cells']
    if len({(x['python'], x['django']) for x in cells}) != len(cells):
        raise ValueError('Duplicate Python/Django cells')
    for cell in cells:
        if not all(VERSION.fullmatch(x) for x in cell.values()):
            raise ValueError('Expected exact Python/Django versions')
    allowed = {(x['python'], x['django']) for x in cells}
    quick = config['quick_python']
    if any((x['python'], x['django']) not in allowed or type(x['captcha']) is not bool for x in quick):
        raise ValueError('Quick cells must be an explicit subset of the canonical matrix')
    if len({(x['python'], x['django']) for x in quick}) != len(quick):
        raise ValueError('Duplicate quick cell')
    nodes = config['node']
    if len({x['node'] for x in nodes}) != len(nodes) or any(not VERSION.fullmatch(x['node']) or not VERSION.fullmatch(x['npm']) for x in nodes):
        raise ValueError('Expected unique exact Node/npm versions')
    selected = [x for x in nodes if x['node'] == config['quick_node']]
    if len(selected) != 1:
        raise ValueError('Quick Node must select one full-matrix row')
    return {'scope': scope, 'python': {'include': [dict(x, captcha=True) for x in cells] if scope == 'full' else quick},
            'node': {'include': nodes if scope == 'full' else selected}}

def safe_new_directory(path):
    path = Path(path).resolve()
    path.mkdir(parents=True, exist_ok=False)
    return path

def sidebars(wheelhouse, output):
    config = read(ROOT / 'ci/matrix.json')
    output = safe_new_directory(output)
    rows = []
    for version, expected in config['django_wheels'].items():
        wheel = Path(wheelhouse) / expected['filename']
        if digest(wheel) != expected['sha256']:
            raise ValueError('Django wheel checksum mismatch: ' + version)
        with zipfile.ZipFile(wheel) as archive:
            names = [n for n in archive.namelist() if n.endswith('.dist-info/METADATA')]
            if len(names) != 1 or BytesParser().parsebytes(archive.read(names[0]))['Version'] != version:
                raise ValueError('Django wheel version mismatch')
            try:
                content = archive.read('django/contrib/admin/static/admin/js/nav_sidebar.js')
                filters = archive.read('django/contrib/admin/static/admin/js/filters.js')
            except KeyError as error:
                raise ValueError(f'Django {version} wheel lacks required admin asset: {error.args[0]}') from None
        dest = output / ('django-' + version + '.js')
        dest.write_bytes(content)
        filter_dest = output / ('django-' + version + '-filters.js')
        filter_dest.write_bytes(filters)
        rows.append({'django': version, 'wheel_sha256': digest(wheel), 'file': dest.name, 'sha256': digest(dest),
                     'filters_file': filter_dest.name, 'filters_sha256': digest(filter_dest)})
    (output / 'provenance.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
    return rows

def ranged_wheel(output, sdist=None):
    """Build the one official sdist-only dependency; no unpinned build isolation."""
    config = read(ROOT / 'ci/matrix.json')['ranged_response']
    output = safe_new_directory(output)
    source = output / 'django-ranged-response-0.2.0.tar.gz'
    if sdist:
        source.write_bytes(Path(sdist).read_bytes())
        origin = 'local copy, checked against pinned official PyPI digest'
    else:
        with urllib.request.urlopen(config['metadata_url'], timeout=60) as response:
            metadata = json.load(response)
        match = [x for x in metadata['urls'] if x['packagetype'] == 'sdist' and x['digests']['sha256'] == config['sha256']]
        if len(match) != 1 or not match[0]['url'].startswith('https://files.pythonhosted.org/'):
            raise ValueError('Pinned official source was not found')
        origin = match[0]['url']
        with urllib.request.urlopen(origin, timeout=60) as response:
            source.write_bytes(response.read())
    if digest(source) != config['sha256']:
        raise ValueError('ranged-response source checksum mismatch')
    subprocess.run([sys.executable, '-m', 'pip', '--disable-pip-version-check', 'wheel', '--no-index', '--no-deps',
                    '--no-build-isolation', '--wheel-dir', str(output), str(source)], check=True)
    wheels = list(output.glob('*.whl'))
    if len(wheels) != 1:
        raise ValueError('Expected one ranged-response wheel')
    result = {'source': origin, 'source_sha256': config['sha256'], 'wheel': wheels[0].name, 'wheel_sha256': digest(wheels[0])}
    (output / 'provenance.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def slider_wheel(output, sdist=None):
    """Build the reviewed provider from a checksum-pinned public source archive."""
    config = read(ROOT / 'ci/matrix.json')['slider_source']
    version = read(ROOT / 'django-theme/scripts/test-matrix.json')['slider']['nova-slider-captcha']
    if config['version'] != version or not config['url'].endswith('/' + config['commit']):
        raise ValueError('Slider source/version pins disagree')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = output / 'nova-slider-source.tar.gz'
    if source.exists() or list(output.glob('nova_slider_captcha-*.whl')):
        raise ValueError('Slider support already exists; use a fresh output directory')
    data = Path(sdist).read_bytes() if sdist else None
    if data is None:
        with urllib.request.urlopen(config['url'], timeout=60) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != config['sha256']:
        raise ValueError('Slider source checksum mismatch')
    source.write_bytes(data)
    subprocess.run([sys.executable, '-m', 'pip', '--disable-pip-version-check', 'wheel', '--no-index', '--no-deps',
                    '--no-build-isolation', '--wheel-dir', str(output), str(source)], check=True)
    wheels = list(output.glob('nova_slider_captcha-*.whl'))
    if len(wheels) != 1:
        raise ValueError('Expected one slider provider wheel')
    with zipfile.ZipFile(wheels[0]) as archive:
        names = [name for name in archive.namelist() if name.endswith('.dist-info/METADATA')]
        if len(names) != 1 or BytesParser().parsebytes(archive.read(names[0]))['Version'] != version:
            raise ValueError('Slider wheel version mismatch')
    result = {**config, 'wheel': wheels[0].name, 'wheel_sha256': digest(wheels[0])}
    (output / 'slider-provenance.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def dependency_pins(profiles, scope=None):
    manifest = read(ROOT / 'django-theme/scripts/test-matrix.json')
    pins = {}
    if scope:
        versions = list(dict.fromkeys(cell['django'] for cell in manifest['cells']))
        pins['Django'] = versions if scope == 'full' else versions[-1:]
    for profile in profiles:
        for name, version in manifest[profile].items():
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or not re.fullmatch(r'\d+(?:\.\d+)+', version):
                raise ValueError('Invalid dependency pin')
            pins[name] = [version]
    return [f'{name}=={version}' for name, versions in pins.items() for version in versions]

def collect_python(run_root, output, commit, cell, captcha):
    """Only reports/logs; never upload venvs, caches, harnesses, or test DBs."""
    report = read(Path(run_root) / 'results.json')
    expected = {f'{cell}/{profile}/{mode}' for profile in (['core', 'captcha'] if captcha else ['core']) for mode in ['source', 'wheel']}
    actual = report['results']
    if report['status'] != 'passed' or len(actual) != len(expected) or {x['id'] for x in actual} != expected or any(x['status'] != 'passed' for x in actual):
        raise ValueError('Matrix evidence is incomplete or failed')
    output = safe_new_directory(output)
    compact = {'kind': 'python', 'commit': commit, 'cell': cell, 'captcha': captcha, 'status': 'passed',
               'wheel_sha256': report['wheel']['sha256'], 'results': []}
    for result in actual:
        entry = {'id': result['id'], 'status': result['status'], 'python': result['actual']['python'], 'django': result['actual']['django'],
                 'profile': result['expected']['profile'], 'mode': result['expected']['mode'], 'steps': {}}
        for name, step in result['steps'].items():
            if step['status'] != 'passed' or step['exit_code'] != 0:
                raise ValueError('Step did not pass')
            entry['steps'][name] = {k: step[k] for k in ['exit_code', 'status', 'tests_run', 'unittest_summary'] if k in step}
            # These allowlisted logs contain synthetic test data only.
            if name in ('tests', 'check', 'migrations', 'pipcheck'):
                target = result['id'].replace('/', '_') + '-' + name + '.log'
                (output / target).write_bytes(Path(step['log']).read_bytes())
        compact['results'].append(entry)
    (output / 'report.json').write_text(json.dumps(compact, indent=2) + '\n', encoding='utf-8')
    return compact

def collect_node(logs, output, commit, node, npm):
    logs = Path(logs)
    expected = next((x for x in read(ROOT / 'ci/matrix.json')['node'] if x['node'] == node), None)
    if expected is None or expected['npm'] != npm:
        raise ValueError('Unknown Node/npm pair')
    version = read(logs / 'runtime.json')
    if version['node'] != 'v' + node or version['npm'] != npm:
        raise ValueError('Actual Node/npm mismatch')
    steps = read(logs / 'steps.json')
    required = {'npm-version','install','dependency-tree','frontend','navigation','enhancements','captcha','captcha-dialog'}
    if len(steps) != len(required) or {x['name'] for x in steps} != required or any(x['exitCode'] != 0 or x.get('signal') or x.get('error') for x in steps):
        raise ValueError('Incomplete Node commands')
    inputs = read(logs / 'inputs.json')
    if inputs != {name:digest(ROOT / name) for name in ['package.json','package-lock.json']}:
        raise ValueError('Node test inputs differ from checkout')
    check_node_summaries(logs)
    output = safe_new_directory(output)
    for name in ['frontend.log', 'navigation.log', 'enhancements.log', 'captcha.log', 'captcha-dialog.log', 'runtime.json', 'dependency-tree.json']:
        (output / name).write_bytes((logs / name).read_bytes())
    result = {'kind': 'node', 'commit': commit, 'node': node, 'npm': npm, 'status': 'passed', 'frontend': FRONTEND_TOTAL, 'frontend_suites': dict(FRONTEND_COUNTS), 'theme_js': THEME_JS_TOTAL,
              'package_lock_sha256': digest(ROOT / 'package-lock.json')}
    (output / 'report.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result

def verify_reports(reports, scope, commit, wheel_sha):
    frontend_contract()
    wanted = plan(scope)
    python = {f"{x['python']}/{x['django']}": x for x in wanted['python']['include']}
    nodes = {x['node']: x for x in wanted['node']['include']}
    found_python, found_node = {}, {}
    for path in Path(reports).rglob('report.json'):
        row = read(path)
        if row.get('commit') != commit or row.get('status') != 'passed':
            raise ValueError('Report source/status mismatch')
        if row['kind'] == 'python':
            key = row['cell']
            if key not in python or key in found_python or row['captcha'] != python[key]['captcha'] or row['wheel_sha256'] != wheel_sha:
                raise ValueError('Unexpected, duplicate, or mismatched Python report')
            expected = {f'{key}/{p}/{m}' for p in (['core', 'captcha'] if row['captcha'] else ['core']) for m in ['source', 'wheel']}
            if len(row['results']) != len(expected) or {x['id'] for x in row['results']} != expected or any(x['status'] != 'passed' for x in row['results']):
                raise ValueError('Incomplete Python variants')
            for result in row['results']:
                if result['python'] != python[key]['python'] or result['django'] != python[key]['django'] or result['id'] != f"{key}/{result['profile']}/{result['mode']}":
                    raise ValueError('Actual Python variant identity mismatch')
                tests = result['steps'].get('tests', {})
                if tests.get('tests_run', 0) <= 0 or not tests.get('unittest_summary', '').startswith('OK'):
                    raise ValueError('No successful Python test evidence')
                if set(result['steps']) != {'venv','install','pipcheck','provenance','check','migrations','tests'} or any(x['status'] != 'passed' or x['exit_code'] != 0 for x in result['steps'].values()):
                    raise ValueError('Incomplete Python steps')
            found_python[key] = row
        elif row['kind'] == 'node':
            key = row['node']
            if key not in nodes or key in found_node or row['npm'] != nodes[key]['npm'] or row['frontend'] != FRONTEND_TOTAL or row.get('frontend_suites') != FRONTEND_COUNTS or row['theme_js'] != THEME_JS_TOTAL or row['package_lock_sha256'] != digest(ROOT / 'package-lock.json'):
                raise ValueError('Unexpected, duplicate, or mismatched Node report')
            found_node[key] = row
        else:
            raise ValueError('Unknown report kind')
    if set(found_python) != set(python) or set(found_node) != set(nodes):
        raise ValueError('Missing required matrix reports')
    return {'status': 'passed', 'scope': scope, 'commit': commit, 'python_cells': len(python),
            'python_variants': sum(len(x['results']) for x in found_python.values()), 'node_versions': len(nodes)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('plan');p.add_argument('--scope', choices=['quick','full'], required=True)
    p = sub.add_parser('sidebars');p.add_argument('--wheelhouse', type=Path, required=True);p.add_argument('--output', type=Path, required=True)
    p = sub.add_parser('ranged-wheel');p.add_argument('--output', type=Path, required=True);p.add_argument('--sdist', type=Path)
    p = sub.add_parser('slider-wheel');p.add_argument('--output', type=Path, required=True);p.add_argument('--sdist', type=Path)
    p = sub.add_parser('dependency-pins');p.add_argument('--profile', choices=['core','captcha','security','slider','upstream'], action='append', required=True);p.add_argument('--scope', choices=['quick','full'])
    p = sub.add_parser('collect-python');p.add_argument('--run-root', type=Path, required=True);p.add_argument('--output', type=Path, required=True);p.add_argument('--commit', required=True);p.add_argument('--cell', required=True);p.add_argument('--captcha', choices=['true','false'], required=True)
    p = sub.add_parser('collect-node');p.add_argument('--logs', type=Path, required=True);p.add_argument('--output', type=Path, required=True);p.add_argument('--commit', required=True);p.add_argument('--node', required=True);p.add_argument('--npm', required=True)
    p = sub.add_parser('check-node-summaries');p.add_argument('--logs', type=Path, required=True)
    p = sub.add_parser('verify-reports');p.add_argument('--reports', type=Path, required=True);p.add_argument('--scope', choices=['quick','full'], required=True);p.add_argument('--commit', required=True);p.add_argument('--wheel', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'dependency-pins':
        print('\n'.join(dependency_pins(args.profile, args.scope)))
        return
    if args.command == 'plan':
        result = plan(args.scope)
        for k,v in result.items(): print(k+'='+ (v if isinstance(v,str) else json.dumps(v,separators=(',',':'))))
        return
    if args.command == 'sidebars': result = sidebars(args.wheelhouse,args.output)
    elif args.command == 'ranged-wheel': result = ranged_wheel(args.output,args.sdist)
    elif args.command == 'slider-wheel': result = slider_wheel(args.output,args.sdist)
    elif args.command == 'collect-python': result = collect_python(args.run_root,args.output,args.commit,args.cell,args.captcha=='true')
    elif args.command == 'collect-node': result = collect_node(args.logs,args.output,args.commit,args.node,args.npm)
    elif args.command == 'check-node-summaries': result = check_node_summaries(args.logs)
    else: result = verify_reports(args.reports,args.scope,args.commit,digest(args.wheel))
    print(json.dumps(result,indent=2))

if __name__ == '__main__':
    main()
