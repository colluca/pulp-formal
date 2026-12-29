# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""Admission of Lean proofs: a theorem counts only if the trusted checker accepts it.

The checker owns everything but the proof module: it regenerates the propositions from the current
sources (SVLean, then `lean_backend`), builds them in a fresh workspace against the pinned
semantic library (SVLean.Core), and only then adds the proof module. A required theorem is accepted
when:

1. the proof module passes the static checks below (imports, forbidden commands);
2. the module compiles;
3. the audit (`audit.lean`) finds the theorem, finds its type definitionally equal to the
   proposition, and finds only the approved axioms (`propext`, `Quot.sound`,
   `Classical.choice`) in everything it depends on. In particular, it finds no `sorry` and no
   compiled evaluation;
4. `leanchecker`, which comes with Lean, accepts the module: it passes every declaration of the
   compiled module to the kernel again;
5. the trusted sources, and their compiled `.olean` files, are byte-identical before the
   proof module is built and after the checks, so the proof saw, and left, the propositions the
   checker generated.

A proof module can define its own commands, and use them to add a theorem that the kernel never
saw, or to change what other commands do. So steps 3 and 4 run in processes of their own, which
only read the compiled module.

What this does not do is isolate the machine from the proof module, which can run code with the
user's rights while it compiles, and so change the tools themselves. The static checks refuse the
usual ways to do so, but they are not a sandbox: check proofs from a source that you do not trust
in a container.
"""

import hashlib
import json
import re
import shutil
from pathlib import Path

from .report import ERROR, MISSING, PROVEN, TIMEOUT
from .util import run_cmd

# The modules a proof may import: the propositions, the generated programs, the semantics,
# ASIClib, and Lean's own standard library.
ALLOWED_IMPORTS = re.compile(r'^(Propositions|Gen(\.\S+)?|SVLean\.Core(\.\S+)?|ASIClib\.\S+|'
                             r'Std(\.\S+)?|Init(\.\S+)?)$')
# Commands a proof never needs, which run code at elaboration time or add trust.
FORBIDDEN = [
    (re.compile(r'#eval\b'), '#eval'), (re.compile(r'#exit\b'), '#exit'),
    (re.compile(r'\brun_(cmd|elab|meta|tac)\b'), 'run_cmd/run_elab/run_meta/run_tac'),
    (re.compile(r'\bimplemented_by\b'), 'implemented_by'), (re.compile(r'\bextern\b'), 'extern'),
    (re.compile(r'\bunsafe\b'), 'unsafe'), (re.compile(r'\b(builtin_)?initialize\b'), 'initialize'),
    (re.compile(r'@\[\s*(builtin_)?init\b'), '@[init]'),
    (re.compile(r'^\s*axiom\b', re.M), 'axiom'),
    (re.compile(r'\bnative_decide\b'), 'native_decide'),
    (re.compile(r'set_option\s+(debug|trust|maxRecDepth\s+\d{7,})'), 'set_option debug/trust'),
]
# The audit of the compiled proof module, a Lean script.
AUDIT = Path(__file__).resolve().parent / 'audit.lean'
APPROVED_AXIOMS = ('propext', 'Quot.sound', 'Classical.choice')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(paths):
    """{path: sha256} of the files `paths` that exist."""
    return {str(p): sha256(p) for p in sorted(paths, key=str) if Path(p).is_file()}


def static_check(text):
    """Problems of the proof module's source, before anything runs it."""
    problems = []
    for line in text.splitlines():
        m = re.match(r'^\s*import\s+(.*)$', line)
        if m:
            for name in m.group(1).split():
                if not ALLOWED_IMPORTS.match(name):
                    problems.append('import of {} (allowed: Propositions, Gen.*, SVLean.Core*, '
                                    'ASIClib.*, Std*)'.format(name))
    stripped = re.sub(r'/-.*?-/', ' ', text, flags=re.S)
    stripped = re.sub(r'--[^\n]*', ' ', stripped)
    for pattern, what in FORBIDDEN:
        if pattern.search(stripped):
            problems.append('forbidden command: ' + what)
    return problems


def admit(workspace, proof, theorems, trusted, lake, timeout, env=None):
    """{theorem: result} for `theorems`, [(theorem name, proposition name)], proven in the module
    `proof` (a path), in the Lake `workspace` where the propositions are already built. `trusted`
    are the source files whose bytes must not change; their `.olean` files are fixed too."""
    workspace = Path(workspace)
    log_dir = workspace / 'admission'
    shutil.rmtree(str(log_dir), ignore_errors=True)
    log_dir.mkdir()

    def every(status, detail, evidence=None):
        return {t: {'status': status, 'detail': detail, 'evidence': evidence, 'axioms': None}
                for t, _ in theorems}
    if not Path(proof).is_file():
        return every(MISSING, 'no proof module at {}'.format(proof))
    text = Path(proof).read_text()
    problems = static_check(text)
    if problems:
        (log_dir / 'static.txt').write_text('\n'.join(problems) + '\n')
        return every(ERROR, 'proof module refused before it ran: ' + '; '.join(problems),
                     str(log_dir / 'static.txt'))
    oleans = [workspace / '.lake' / 'build' / 'lib' / 'lean' / (
        str(Path(p).relative_to(workspace).with_suffix('')) + '.olean')
        for p in trusted if _inside(p, workspace)]
    before = fingerprint(list(trusted) + oleans)
    shutil.copy(str(proof), str(workspace / 'Proofs.lean'))
    rc, out = run_cmd(lake + ['build', 'Proofs'], workspace, timeout, env)
    (log_dir / 'build.log').write_text(out)
    if rc is None:
        return every(TIMEOUT, 'the proof module did not compile within {} s'.format(timeout),
                     str(log_dir / 'build.log'))
    if rc != 0:
        errors = [l for l in out.splitlines() if 'error' in l][:5]
        return every(ERROR, 'the proof module does not compile: ' + ' | '.join(errors),
                     str(log_dir / 'build.log'))
    shutil.copy(str(AUDIT), str(workspace / 'Audit.lean'))
    rc, out = run_cmd(lake + ['env', 'lean', '--run', 'Audit.lean'] +
                      [name for pair in theorems for name in pair], workspace, timeout, env)
    (log_dir / 'audit.log').write_text(out)
    replay_rc, replay = run_cmd(lake + ['env', 'leanchecker', 'Proofs'], workspace, timeout, env)
    (log_dir / 'leanchecker.log').write_text(replay)
    after = fingerprint(list(trusted) + oleans)
    if after != before:
        changed = sorted(set(before.items()) ^ set(after.items()))
        return every(ERROR, 'trusted files changed while the proof was built: {}'.format(
            sorted({p for p, _ in changed})), str(log_dir / 'audit.log'))
    for code, what, log in ((rc, 'audit', 'audit.log'),
                            (replay_rc, 'check with leanchecker', 'leanchecker.log')):
        if code is None:
            return every(TIMEOUT, 'the {} did not finish within {} s'.format(what, timeout),
                         str(log_dir / log))
    if rc != 0:
        return every(ERROR, 'the audit failed: ' + out.strip()[-500:], str(log_dir / 'audit.log'))
    if replay_rc != 0:
        return every(ERROR, 'the kernel does not accept the compiled proof module: ' +
                     replay.strip()[-500:], str(log_dir / 'leanchecker.log'))
    verdicts = {v['theorem']: v for v in map(json.loads, out.splitlines())}
    results = {}
    for thm, proposition in theorems:
        axioms = verdicts[thm].get('axioms')
        problem = verdicts[thm].get('error')
        unapproved = [a for a in axioms or [] if a not in APPROVED_AXIOMS]
        if unapproved:
            problem = '{} depends on the axioms {}'.format(thm, unapproved)
        results[thm] = {
            'status': MISSING if problem else PROVEN, 'evidence': str(log_dir / 'audit.log'),
            'axioms': axioms,
            'detail': 'not accepted: ' + problem if problem else '{} proves {}; axioms {}'.format(
                thm, proposition, axioms or 'none')}
    return results


def _inside(path, root):
    try:
        Path(path).relative_to(root)
        return True
    except ValueError:
        return False
