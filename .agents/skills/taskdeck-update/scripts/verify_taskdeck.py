#!/usr/bin/env python3
"""
TaskDeck 自動検証スクリプト
- 単一HTML構造・外部依存ゼロチェック
- バージョン文字列9箇所の完全一致チェック
- JavaScript構文チェック (node --check + Python括弧/テンプレートリテラル検証)
- HTML ID重複チェック & getElementById参照先存在チェック
- 既知回帰ガードレールチェック
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile


def check_js_balance(js: str):
    n = len(js)
    stack = []
    errors = []
    prev_sig = ''

    def scan_template(i, ln):
        i += 1
        while i < n:
            c = js[i]
            if c == '\n':
                ln += 1
            if c == '\\':
                i += 2
                continue
            if c == '`':
                return i + 1, ln
            if c == '$' and i + 1 < n and js[i + 1] == '{':
                i, ln = scan_code(i + 2, ln, True)
                continue
            i += 1
        errors.append(f'Unclosed template literal near line {ln}')
        return i, ln

    def scan_code(i, ln, stop_brace=False):
        nonlocal prev_sig
        lb = 0
        while i < n:
            c = js[i]
            if c == '\n':
                ln += 1
                i += 1
                continue
            if c in ' \t\r':
                i += 1
                continue
            if c == '/' and i + 1 < n and js[i + 1] == '/':
                while i < n and js[i] != '\n':
                    i += 1
                continue
            if c == '/' and i + 1 < n and js[i + 1] == '*':
                i += 2
                while i + 1 < n and not (js[i] == '*' and js[i + 1] == '/'):
                    if js[i] == '\n':
                        ln += 1
                    i += 1
                i += 2
                continue
            if c == '/' and prev_sig in (
                '', '(', '[', '{', ',', ';', ':', '=', '!', '?',
                '&', '|', '~', '^', '+', '-', '*', '%', '<', '>'
            ):
                i += 1
                in_cls = False
                while i < n:
                    rc = js[i]
                    if rc == '\\':
                        i += 2
                        continue
                    if rc == '[':
                        in_cls = True
                    elif rc == ']':
                        in_cls = False
                    elif rc == '/' and not in_cls:
                        i += 1
                        while i < n and js[i].isalpha():
                            i += 1
                        break
                    i += 1
                prev_sig = 'R'
                continue
            if c in ("'", '"'):
                q = c
                i += 1
                while i < n:
                    if js[i] == '\\':
                        i += 2
                        continue
                    if js[i] == '\n':
                        ln += 1
                    if js[i] == q:
                        i += 1
                        break
                    i += 1
                prev_sig = 'S'
                continue
            if c == '`':
                i, ln = scan_template(i, ln)
                prev_sig = 'S'
                continue
            if c == '{':
                if stop_brace:
                    lb += 1
                else:
                    stack.append(('{', ln))
            elif c == '}':
                if stop_brace:
                    if lb == 0:
                        prev_sig = '}'
                        return i + 1, ln
                    lb -= 1
                else:
                    if not stack or stack[-1][0] != '{':
                        errors.append(f'Unmatched }} at script line {ln}')
                    else:
                        stack.pop()
            elif c in '([':
                stack.append((c, ln))
            elif c in ')]':
                want = '(' if c == ')' else '['
                if not stack or stack[-1][0] != want:
                    errors.append(f'Unmatched {c} at script line {ln}')
                else:
                    stack.pop()
            prev_sig = c
            i += 1
        return i, ln

    scan_code(0, 1, False)
    if stack:
        errors.append(f'Unclosed brackets remaining: {stack[:5]}')
    return errors


def verify(target_path: str) -> int:
    failures = []
    warnings = []

    if not os.path.isfile(target_path):
        print(f'[FAIL] Target file not found: {target_path}')
        return 1

    with open(target_path, 'r', encoding='utf-8') as f:
        html = f.read()

    size_bytes = len(html.encode('utf-8'))
    print(f'[INFO] Target: {target_path} ({size_bytes:,} bytes, {len(html.splitlines()):,} lines)')

    # 1. Basic HTML structure & single script block
    if not html.lstrip().startswith('<!DOCTYPE html>'):
        failures.append('Missing <!DOCTYPE html> at start of file')
    if '</html>' not in html:
        failures.append('Missing closing </html> tag')
    if size_bytes < 200_000:
        failures.append(f'File size suspiciously small ({size_bytes} bytes) — possible truncation')

    scripts = re.findall(r'<script>([\s\S]*?)</script>', html)
    if len(scripts) != 1:
        failures.append(f'Expected exactly 1 inline <script> block, found {len(scripts)}')
        js = scripts[0] if scripts else ''
    else:
        js = scripts[0]

    # 2. Zero external CDN dependencies
    ext_scripts = re.findall(r'<script\b[^>]*\bsrc\s*=\s*["\']https?://', html, re.I)
    ext_links = re.findall(r'<link\b[^>]*\bhref\s*=\s*["\']https?://', html, re.I)
    if ext_scripts or ext_links:
        failures.append(f'External CDN references detected (scripts={len(ext_scripts)}, links={len(ext_links)})')

    # 3. Version consistency across all 9 locations
    m_ver = re.search(r"const\s+APP_VERSION\s*=\s*['\"](v\d+(?:\.\d+)?)['\"]\s*;", js)
    if not m_ver:
        failures.append('Could not find `const APP_VERSION = ...;` in script')
        ver = None
    else:
        ver = m_ver.group(1)
        print(f'[INFO] APP_VERSION: {ver}')
        checks = [
            ('<title>', rf'<title>TaskDeck\s+{re.escape(ver)}\b'),
            ('Menu changelog label', rf'更新履歴\s*\(v1〜{re.escape(ver)}\)・最新版へ更新'),
            ('#mbHint', rf'id="mbHint">TaskDeck\s+{re.escape(ver)}<'),
            ('#verBadge', rf'id="verBadge"[^>]*>{re.escape(ver)}<'),
            ('#mLog title', rf'class="m-ttl">更新履歴\s*\(v1〜{re.escape(ver)}\)<'),
            ('#updCurVer', rf'id="updCurVer">{re.escape(ver)}<'),
            ('#mAbout title', rf'>TaskDeck\s+{re.escape(ver)}<'),
            ('APP_CHANGELOG[0]', rf'const\s+APP_CHANGELOG\s*=\s*\[\s*\{{\s*version:\s*[\'"]{re.escape(ver)}[\'"]'),
        ]
        for label, pat in checks:
            if not re.search(pat, html):
                failures.append(f'Version mismatch or missing in {label} (expected {ver})')

        # Check changelog second entry version doesn't linger in HTML header/UI before APP_CHANGELOG
        cl_vers = re.findall(r"\{\s*version:\s*['\"](v\d+(?:\.\d+)?)['\"]", js)
        if len(cl_vers) >= 2:
            prev_ver = cl_vers[1]
            before_cl = html.split('const APP_CHANGELOG = [')[0]
            # Strip comments inside CSS/HTML before checking stale version strings
            before_cl_clean = re.sub(r'/\*[\s\S]*?\*/', '', before_cl)
            before_cl_clean = re.sub(r'<!--[\s\S]*?-->', '', before_cl_clean)
            if re.search(rf'\b{re.escape(prev_ver)}\b', before_cl_clean):
                failures.append(f'Stale previous version `{prev_ver}` still present in HTML/UI before APP_CHANGELOG')

    # 4. JS syntax check (node --check if available + Python bracket/template scanner)
    bal_errors = check_js_balance(js)
    if bal_errors:
        failures.extend([f'JS balance error: {e}' for e in bal_errors])

    node_bin = shutil.which('node')
    if node_bin:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as tf:
                tf.write(js)
                tmp_path = tf.name
            proc = subprocess.run([node_bin, '--check', tmp_path], capture_output=True, text=True)
            if proc.returncode != 0:
                failures.append(f'node --check syntax error:\n{proc.stderr.strip()}')
            else:
                print('[PASS] node --check syntax verification')
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
    else:
        warnings.append('node not found; relied on built-in Python JS scanner')

    # 5. Static HTML duplicate ID check
    html_part = html.split('<script>')[0]
    static_ids = re.findall(r'\bid="([^"]+)"', html_part)
    dup_ids = sorted({x for x in static_ids if static_ids.count(x) > 1})
    if dup_ids:
        failures.append(f'Duplicate static HTML IDs found: {dup_ids}')

    # 6. getElementById reference integrity (static HTML IDs + dynamic JS IDs)
    all_declared_ids = set(static_ids)
    all_declared_ids.update(re.findall(r'\bid=["\']([A-Za-z_][A-Za-z0-9_-]*)["\']', js))
    all_declared_ids.update(re.findall(r'\.id\s*=\s*[\'"]([A-Za-z_][A-Za-z0-9_-]*)[\'"]', js))
    get_ids = set(re.findall(r"getElementById\(\s*['\"]([A-Za-z_][A-Za-z0-9_-]*)['\"]\s*\)", js))
    missing_ids = sorted(get_ids - all_declared_ids)
    if missing_ids:
        failures.append(f'document.getElementById references missing IDs: {missing_ids}')

    # 7. Known regression guardrails
    if re.search(r'\.t-card\.sel\b|\.sub-card\.sel\b|\.tree-row\.sel\b', html_part):
        failures.append('Regression: .sel class collision on ticket card/row detected')
    required_fns = [
        'normalizeData', 'pushUndo', 'markDirty', 'renderBoard',
        'renderSchedule', 'renderWeekPlanner', 'renderTree', 'renderGrid',
        'renderSearch', 'openNewDraft', 'openTicketDrawer', 'openTicketCtxMenu',
        'openSprintModal', 'checkUpdate', 'init'
    ]
    missing_fns = [fn for fn in required_fns if f'function {fn}(' not in js]
    if missing_fns:
        failures.append(f'Missing core functions: {missing_fns}')

    if warnings:
        for w in warnings:
            print(f'[WARN] {w}')

    if failures:
        print('\n=== VERIFICATION FAILED ===')
        for fmsg in failures:
            print(f'[FAIL] {fmsg}')
        return 1

    print(f'[PASS] Version sync (9/9): {ver}')
    print(f'[PASS] JS bracket/template balance & zero external CDN deps')
    print(f'[PASS] DOM IDs: {len(static_ids)} static IDs (0 duplicates), {len(get_ids)} getElementById refs (0 missing)')
    print(f'[PASS] Regression guardrails ({len(required_fns)} core functions verified)')
    print('\nALL CHECKS PASSED')
    return 0


if __name__ == '__main__':
    default_target = 'index.html'
    target = sys.argv[1] if len(sys.argv) > 1 else default_target
    sys.exit(verify(target))
