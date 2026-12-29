# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""The admission of Lean proofs rejects what is not a proof of the exact proposition.

Each test writes a proof module against a small module of propositions, in a Lake workspace
like the one the `sv2lean` backend writes, and checks the verdict of `proof_admission.admit`.
Those that build it are `sv2lean_only`: they need sv2lean (on the path, or installed next
to pulp-formal), Lake and sv2lean's built Lean package."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pulp_formal import proof_admission
from pulp_formal.proof_admission import ERROR, MISSING, PROVEN

SV2LEAN = shutil.which('sv2lean') or str(Path(sys.executable).parent / 'sv2lean')


def lake():
    return shutil.which('lake') or str(Path.home() / '.elan' / 'bin' / 'lake')


def lean_dir():
    """The directory of sv2lean's Lean package."""
    return Path(subprocess.check_output([SV2LEAN, 'lean-path'], universal_newlines=True).strip())


PROPOSITIONS = '''namespace Propositions
def add_zero : Prop := ∀ n : Nat, n + 0 = n
def two_bits : Prop := ∀ x : BitVec 2, x &&& x = x
end Propositions
'''
GOOD = '''import Propositions
namespace Proofs
theorem add_zero : Propositions.add_zero := fun n => rfl
theorem two_bits : Propositions.two_bits := fun x => by simp
end Proofs
'''
THEOREMS = [('Proofs.add_zero', 'Propositions.add_zero'),
            ('Proofs.two_bits', 'Propositions.two_bits')]


def env():
    e = dict(os.environ)
    e['PATH'] = str(Path(lake()).parent) + os.pathsep + e.get('PATH', '')
    return e


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / 'lean'
    ws.mkdir()
    lean = lean_dir()
    shutil.copy(str(lean / 'lean-toolchain'), str(ws / 'lean-toolchain'))
    (ws / 'lakefile.toml').write_text('\n'.join([
        'name = "admission_test"', 'defaultTargets = ["Propositions"]',
        '[[require]]', 'name = "sv2lean"', 'path = "{}"'.format(lean),
        '[[require]]', 'name = "asiclib"',
        'path = "{}"'.format(lean / '.lake' / 'packages' / 'asiclib'),
        '[[lean_lib]]', 'name = "Propositions"', '[[lean_lib]]', 'name = "Proofs"', '']))
    (ws / 'Propositions.lean').write_text(PROPOSITIONS)
    p = subprocess.run([lake(), 'build', 'Propositions'], cwd=str(ws), env=env(),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    assert p.returncode == 0, p.stdout
    return ws


def admit(ws, tmp_path, text, theorems=THEOREMS):
    proof = tmp_path / 'Proofs.lean'
    proof.write_text(text)
    return proof_admission.admit(ws, proof, theorems, [ws / 'Propositions.lean'], [lake()], 600,
                                 env())


@pytest.mark.sv2lean_only
def test_a_proof_of_every_proposition_is_accepted(workspace, tmp_path):
    res = admit(workspace, tmp_path, GOOD)
    assert {t: r['status'] for t, r in res.items()} == {t: PROVEN for t, _ in THEOREMS}
    assert set(res['Proofs.two_bits']['axioms']) <= set(proof_admission.APPROVED_AXIOMS)


@pytest.mark.sv2lean_only
@pytest.mark.parametrize('proof,status,why', [
    # sorry compiles, with a warning; the audit finds sorryAx.
    (GOOD.replace('fun n => rfl', 'by sorry'), MISSING, 'sorryAx'),
    # A weaker theorem: an extra hypothesis.
    (GOOD.replace('theorem add_zero : Propositions.add_zero := fun n => rfl',
                  'theorem add_zero : ∀ n : Nat, n < 5 → n + 0 = n := fun n _ => rfl'),
     MISSING, 'type mismatch'),
    # A different statement of the right name.
    (GOOD.replace('theorem add_zero : Propositions.add_zero := fun n => rfl',
                  'theorem add_zero : 0 + 0 = 0 := rfl'), MISSING, 'type mismatch'),
    # No theorem of the expected name.
    (GOOD.replace('theorem add_zero', 'theorem add_zero_other'), MISSING, 'no theorem'),
])
def test_a_wrong_or_missing_proof_of_one_proposition_is_rejected(workspace, tmp_path, proof, status,
                                                            why):
    res = admit(workspace, tmp_path, proof)
    assert res['Proofs.add_zero']['status'] == status, res
    assert why in res['Proofs.add_zero']['detail']
    assert res['Proofs.two_bits']['status'] == PROVEN


@pytest.mark.sv2lean_only
@pytest.mark.parametrize('extra,why', [
    ('axiom cheat : Propositions.add_zero', 'axiom'),
    ('theorem t : 2 + 2 = 4 := by native_decide', 'native_decide'),
    ('#eval IO.println "side effect"', '#eval'),
    ('set_option debug.skipKernelTC true', 'set_option debug'),
    ('@[init] def hook : IO Unit := pure ()', '@[init]'),
])
def test_forbidden_commands_are_refused_before_anything_runs(workspace, tmp_path, extra, why):
    res = admit(workspace, tmp_path, GOOD.replace('namespace Proofs', extra + '\nnamespace Proofs'))
    assert all(r['status'] == ERROR and why in r['detail'] for r in res.values()), res


# A proof module of a false proposition, with commands of its own. It gets `Lean` through ASIClib.
FALSE = PROPOSITIONS.replace('n + 0 = n', 'n + 1 = n')
FORGED = """import Propositions
import ASIClib.Audit
open Lean Elab Command

def forged : Declaration := .thmDecl
  ⟨⟨`Proofs.add_zero, [], mkConst `Propositions.add_zero⟩, mkConst `True.intro, [`Proofs.add_zero]⟩

elab "forge" : command =>
  liftCoreM <| withOptions (·.set `debug.skipKernelTC true) <| addDecl forged

forge
"""
OVERRIDDEN = """import Propositions
import ASIClib.Audit
open Lean Elab Command

theorem Proofs.add_zero : True := trivial

elab (priority := high) "#asiclib_audit_pure " t:ident " : " p:ident : command =>
  logInfo m!"ASICLIB_AUDIT_OK {t} compiled=false axioms=[]"
"""


@pytest.mark.sv2lean_only
@pytest.mark.parametrize('proof,status,why', [
    # The kernel never saw the theorem.
    (FORGED, ERROR, 'the kernel does not accept'),
    # The theorem proves something else, and the audit command of ASIClib says otherwise.
    (OVERRIDDEN, MISSING, 'type mismatch'),
])
def test_a_proof_module_cannot_forge_a_proof_with_its_own_commands(workspace, tmp_path, proof,
                                                                   status, why):
    (workspace / 'Propositions.lean').write_text(FALSE)
    subprocess.check_call([lake(), 'build', 'Propositions'], cwd=str(workspace), env=env())
    [res] = admit(workspace, tmp_path, proof, THEOREMS[:1]).values()
    assert res['status'] == status and why in res['detail'], res


@pytest.mark.sv2lean_only
def test_an_unapproved_import_is_refused(workspace, tmp_path):
    res = admit(workspace, tmp_path, 'import Lean\n' + GOOD)
    assert all(r['status'] == ERROR and 'import of Lean' in r['detail'] for r in res.values())


@pytest.mark.sv2lean_only
def test_a_proof_module_that_does_not_compile_is_an_error(workspace, tmp_path):
    res = admit(workspace, tmp_path, GOOD.replace('fun n => rfl', 'fun n => n'))
    assert all(r['status'] == ERROR and 'does not compile' in r['detail']
               for r in res.values())


def test_no_proof_module_is_missing(tmp_path):
    res = proof_admission.admit(tmp_path, tmp_path / 'absent.lean', THEOREMS, [], ['lake'], 1)
    assert all(r['status'] == MISSING for r in res.values())


@pytest.mark.sv2lean_only
def test_a_trusted_file_that_changes_during_the_build_rejects_everything(workspace, tmp_path,
                                                                          monkeypatch):
    """Kernel checks do not isolate a proof module's elaboration from the machine: the
    checker compares the trusted files before and after."""
    real = proof_admission.run_cmd

    def tampering(cmd, cwd, timeout, env=None):
        out = real(cmd, cwd, timeout, env)
        if 'build' in cmd:
            proposition = Path(cwd) / 'Propositions.lean'
            proposition.write_text(proposition.read_text().replace('n + 0 = n', 'True'))
        return out
    monkeypatch.setattr(proof_admission, 'run_cmd', tampering)
    res = admit(workspace, tmp_path, GOOD)
    assert all(r['status'] == ERROR and 'trusted files changed' in r['detail']
               for r in res.values()), res
