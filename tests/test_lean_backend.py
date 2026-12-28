# Copyright 2026 ETH Zurich and University of Bologna.
# Solderpad Hardware License, Version 0.51, see LICENSE for details.
# SPDX-License-Identifier: SHL-0.51
"""End-to-end tests of the `sv2lean` backend on `cc_binary_to_gray`, with its free parameter.

They run `pulp-formal prepare` and `prove --backend sv2lean` on a copy of the fixture IP, with its
checked-in proofs, and on the example IP of the tutorial. They are `sv2lean_only`: they need
sv2lean (on the path, or installed next to pulp-formal), Lake and sv2lean's built Lean package."""

import shutil
from pathlib import Path

import pytest

from pulp_formal.report import UNVERIFIED, VERIFIED

from conftest import FIXTURES, FixtureRun
from test_lean_admission import SV2LEAN, lake

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'

OBLIGATIONS = ('interface', 'fragment', 'spec.domain_determinism', 'spec.determinism',
               'spec.domain', 'conformance')


class Run(FixtureRun):
    """pulp-formal on a copy of the IP `dut`, in the directory of the same name in `parent`."""

    def __init__(self, tmp_path, dut='cc_binary_to_gray', parent=FIXTURES):
        super().__init__(tmp_path, dut, dut, 'sv2lean', parent)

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
    assert rc == 0, out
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
def test_the_proofs_of_the_tutorial_are_accepted(tmp_path):
    """The proofs of examples/cc_lzc, which the tutorial checks. There Bender writes the file
    list; here the test does, so that it does not need Bender."""
    run = Run(tmp_path, 'cc_lzc', EXAMPLES)
    run.flist.write_text('rtl/cc_pkg.sv\nrtl/cc_lzc.sv\nspec/cc_lzc_spec.sv\n')
    rc, out = run.lean('prove')
    assert rc == 0, out
    assert run.report()['claim'] == VERIFIED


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
