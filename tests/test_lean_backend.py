# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""End-to-end tests of the `sv2lean` backend on `cc_binary_to_gray`, with its free parameter.

They run `pulp-formal prepare` and `prove --backend sv2lean` on a copy of the fixture IP, with its
checked-in proofs. They are `sv2lean_only`: they need sv2lean (on the path, or installed next to
pulp-formal), Lake and sv2lean's built Lean package."""

import shutil
import subprocess

import pytest

from pulp_formal.report import UNVERIFIED, VERIFIED

from conftest import FixtureRun
from test_lean_admission import SV2LEAN, lake

OBLIGATIONS = ('interface', 'fragment', 'spec.domain_determinism', 'spec.determinism',
               'spec.domain', 'conformance')


class Run(FixtureRun):
    """pulp-formal on a copy of cc_binary_to_gray."""

    def __init__(self, tmp_path):
        super().__init__(tmp_path, 'cc_binary_to_gray', 'cc_binary_to_gray', 'sv2lean')

    def lean(self, cmd):
        """Run `prepare`, or `prove --backend sv2lean`."""
        return self.run(cmd, self.dut, '--scope', self.scope, '--flist', self.flist,
                        '--builddir', self.builddir, '--sv2lean', SV2LEAN, '--lake', lake(),
                        *(['--backend', 'sv2lean'] if cmd == 'prove' else []))


def statuses(report):
    return {o['obligation']: o['status'] for o in report['obligations'] if 'obligation' in o}


@pytest.mark.sv2lean_only
def test_prepare_writes_propositions_and_a_scaffold(tmp_path):
    run = Run(tmp_path)
    rc, out = run.lean('prepare')
    assert (rc, out) == (0, '')
    free = run.builddir / 'cc_binary_to_gray' / 'free'
    propositions = (free / 'lean' / 'Propositions.lean').read_text()
    scaffold = (free / 'Proofs.scaffold.lean').read_text()
    for t in ('domain_determinism', 'determinism', 'domain', 'legal_nonempty', 'conformance'):
        assert 'def {} : Prop :='.format(t) in propositions
        assert 'theorem {0} : Propositions.{0} := by'.format(t) in scaffold
    assert scaffold.count('\n  sorry\n') == 5
    assert not (free / 'PREPARE.md').exists()
    harness = run.builddir / 'cc_binary_to_gray' / 'harnesses' / 'conformance' / 'top.sv'
    assert 'module pf_conformance' in harness.read_text()
    # prepare proves nothing: its report does not replace that of prove.
    assert (run.builddir / 'cc_binary_to_gray' / 'prepare_report.json').is_file()
    assert not (run.builddir / 'cc_binary_to_gray' / 'report.json').exists()


@pytest.mark.sv2lean_only
def test_a_failed_prepare_points_to_its_report(tmp_path):
    run = Run(tmp_path)
    run.mutate('rtl/cc_binary_to_gray.sv', 'output logic [Width-1:0] z_o',
               'output logic [Width:0] z_o')
    rc, out = run.lean('prepare')
    assert rc == 1
    report = run.builddir / 'cc_binary_to_gray' / 'prepare_report.json'
    assert 'propositions not prepared, see {}'.format(report) in out and report.is_file()


@pytest.mark.sv2lean_only
def test_the_recorded_command_repeats_the_translation(tmp_path):
    run = Run(tmp_path)
    rc, out = run.lean('prepare')
    assert rc == 0, out
    free = run.builddir / 'cc_binary_to_gray' / 'free'

    def files():
        return {str(p.relative_to(free)): p.read_text()
                for p in (free / 'sv2lean').rglob('*') if p.is_file()}

    # The file list has only relative paths: it is the same wherever the repository is.
    assert (free / 'sources.f').read_text().splitlines()[-1] == '../harnesses/conformance/top.sv'
    translated = files()
    assert 'sv2lean/Gen/pf_conformance.lean' in translated
    shutil.rmtree(str(free / 'sv2lean'))
    subprocess.run(['sh', 'command.sh'], cwd=str(free), check=True)
    assert files() == translated


@pytest.mark.sv2lean_only
def test_checked_in_proofs_are_accepted_for_every_legal_width(tmp_path):
    run = Run(tmp_path)
    rc, out = run.lean('prove')
    assert rc == 0, out
    report = run.report()
    assert report['claim'] == VERIFIED
    assert statuses(report) == {ob: 'PROVEN' for ob in OBLIGATIONS}
    assert report['coverage']['parameters'] == {'Width': {'binding': 'free',
                                                          'sv_type': 'int unsigned'}}
    [legal] = report['coverage']['legality']['assumptions']
    line = 1 + (run.root / 'spec' / 'cc_binary_to_gray_spec.sv').read_text().split(
        'legal_width:')[0].count('\n')
    assert legal['id'] == 'legal_width'
    assert legal['source'].endswith('cc_binary_to_gray_spec.sv:{}:5'.format(line))
    assert report['domain']['scope_grid_unused'] == {'Width': {'range': [1, 64]}}
    # One free job, never one per configuration.
    assert {o.get('config') for o in report['obligations']} - {None} == {'free'}


@pytest.mark.sv2lean_only
def test_a_wrong_rtl_bit_is_not_accepted_while_the_spec_is_unchanged(tmp_path):
    run = Run(tmp_path)
    run.mutate('rtl/cc_binary_to_gray.sv', 'assign z_o   = a_i ^ a_ext[Width:1];',
               'assign z_o   = a_i | a_ext[Width:1];')
    rc, out = run.lean('prove')
    assert rc != 0
    report = run.report()
    assert report['claim'] == UNVERIFIED
    assert statuses(report)['conformance'] != 'PROVEN'


@pytest.mark.sv2lean_only
def test_a_changed_legality_invalidates_the_proofs(tmp_path):
    """The propositions are regenerated from the spec on every run: a proof of the old ones does
    not prove the new ones."""
    run = Run(tmp_path)
    run.mutate('spec/cc_binary_to_gray_spec.sv', "Width <= 32'h7FFF_FFFF", "Width <= 32'hFFFF_FFFF")
    rc, out = run.lean('prove')
    assert rc != 0
    assert run.report()['claim'] == UNVERIFIED


@pytest.mark.sv2lean_only
def test_the_scaffold_and_a_missing_proof_are_not_accepted(tmp_path):
    run = Run(tmp_path)
    assert run.lean('prepare')[0] == 0
    shutil.copy(str(run.builddir / 'cc_binary_to_gray' / 'free' / 'Proofs.scaffold.lean'),
                str(run.root / 'lean_proofs' / 'Proofs.lean'))
    rc, _ = run.lean('prove')
    assert rc != 0
    st = statuses(run.report())
    assert st['conformance'] == 'MISSING' and st['spec.domain'] == 'MISSING'
    (run.root / 'lean_proofs' / 'Proofs.lean').unlink()
    rc, _ = run.lean('prove')
    assert rc != 0
    assert statuses(run.report())['conformance'] == 'MISSING'


@pytest.mark.sv2lean_only
def test_a_sequential_ip_is_skipped(tmp_path):
    run = FixtureRun(tmp_path, 'counter', 'fixture_counter', 'sv2lean')
    rc, out = run.run('prove', run.dut, '--scope', run.scope, '--flist', run.flist,
                      '--builddir', run.builddir, '--backend', 'sv2lean', '--sv2lean', SV2LEAN)
    assert rc == 0
    assert 'skipped: the sv2lean backend does not check sequential IPs' in out
