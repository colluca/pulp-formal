# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""The harnesses that all configurations share.

A harness's top declares the DUT's parameter port list as written in its source and forwards it
to the instances by name, so it is the same for every binding of the parameters. The top with the
values of a configuration, for Jasper, differs from it only in the defaults of the public
parameters. These tests need no backend: they read the declarations with slang's syntax (pyslang)
and elaborate the generated tops with slang."""

import re
import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES
from pulp_formal import bind, frontend, gate, harnesses
from pulp_formal.backends import FREE
from pulp_formal.report import FAILED, PROVEN, UNSUPPORTED
from pulp_formal.scope import configurations, load_scope

GRAY = 'cc_binary_to_gray'

# (fixture directory, DUT)
CASES = [('lzc', 'fixture_lzc'), ('counter', 'fixture_counter'), ('fifo', 'fixture_fifo'),
         (GRAY, GRAY)]


def job_of(tmp_path, fixture, dut):
    """The free job of `dut`."""
    root = tmp_path / 'ip'
    if not root.exists():
        shutil.copytree(str(FIXTURES / fixture), str(root))
    scope = load_scope(root / 'scope.yaml', root / 'sources.f', dut)
    return gate.Job(scope, {}, tmp_path / FREE, ['yosys'], ['sby'], 60, binding=FREE)


def harnesses_of(tmp_path, job):
    """{harness name: Harness} of the IP of `job`, as the gate generates them."""
    generated = gate.generate(job.scope, lambda: frontend.read_sources(job.scope['flist']),
                              tmp_path / 'harnesses')
    return {harnesses.OBLIGATIONS[ob]: harness for ob, harness in generated.items()}


def declare(job):
    """The Design of the free `job`, as the gate reads it."""
    return frontend.declare(job, bind.free(job))


@pytest.mark.parametrize('fixture,dut', CASES)
def test_a_configuration_changes_only_parameter_defaults(tmp_path, fixture, dut):
    job = job_of(tmp_path, fixture, dut)
    params = declare(job).decls[dut].params
    cfgs = list(configurations(job.scope))
    for name, harness in harnesses_of(tmp_path, job).items():
        assert harness.path.read_text() == harness.top(), name
        for cfg in (cfgs[0], cfgs[-1]):
            top = harness.top(cfg)
            for p in params:
                if p.public and p.name in cfg:
                    assert top.count(p.declaration(cfg[p.name])) == 1, (name, p)
                    top = top.replace(p.declaration(cfg[p.name]), p.declaration())
            assert top == harness.top(), name
        # Parameters are forwarded by name, never given values in an instantiation.
        assert not re.search(r'\.\w+\((?!\w+\))', ' '.join(
            re.findall(r'#\((.*?)\) i_', harness.top()))), name


@pytest.mark.parametrize('kind,spec,prefixes', [
    ('executable', 'fixture_lzc_spec', {'domain': set(), 'conformance': {'dut_', 'spec_'},
                                        'determinism': {'a_', 'b_'}}),
    ('predicate', 'fixture_lzc_predicate', {'domain': set(), 'conformance': set(),
                                            'determinism': set(), 'uniqueness': {'a_', 'b_'}})])
def test_only_outputs_that_two_instances_have_get_a_prefix(tmp_path, kind, spec, prefixes):
    job = job_of(tmp_path, 'lzc', 'fixture_lzc')
    job.scope.update(spec=spec, spec_kind=kind)
    generated = harnesses_of(tmp_path, job)
    for name, expected in prefixes.items():
        top = generated[name].top()
        assert set(re.findall(r'\.in_i\((\w*)in_i\)', top)) == {''}, name
        assert set(re.findall(r'\.cnt_o\((\w*)cnt_o\)', top)) == (expected or {''}), name


def test_concrete_tops_elaborate_with_the_values_of_the_configuration(tmp_path):
    """slang elaborates each top of cc_binary_to_gray with the instances at the configuration's
    values and the ports as wide as the DUT's, both the shared top, with the values given to
    slang, and the top with the values as defaults."""
    pyslang = pytest.importorskip('pyslang')
    from pyslang import ast, syntax
    generated = harnesses_of(tmp_path, job_of(tmp_path, GRAY, GRAY))
    for width in (1, 7, 64):
        tops = [(name, top, overrides) for name, harness in generated.items()
                for top, overrides in ((harness.top(), ['Width={}'.format(width)]),
                                       (harness.top({'Width': width}), []))]
        for name, source, overrides in tops:
            opts = ast.CompilationOptions()
            opts.paramOverrides = overrides
            # slang keeps views of these strings: they must outlive the compilation.
            top_name = 'pf_' + name
            opts.topModules = {top_name}
            comp = ast.Compilation(pyslang.Bag([opts]))
            sources = [(FIXTURES / GRAY / f).read_text() for f in (
                'rtl/cc_binary_to_gray.sv', 'spec/cc_binary_to_gray_spec.sv')] + [source]
            tree = syntax.SyntaxTree.fromText('\n'.join(sources))
            comp.addSyntaxTree(tree)
            [top] = comp.getRoot().topInstances
            assert not [d for d in comp.getAllDiagnostics() if d.isError()], name
            assert {p.name: p.type.bitWidth for p in top.body.portList} == {'a_i': width}
            for m in top.body:
                if m.kind == ast.SymbolKind.Instance:
                    [w] = [p for p in m.body.parameters if p.name == 'Width']
                    assert str(w.value) == "32'd{}".format(width)


def test_free_interface_of_cc_binary_to_gray_is_proven(tmp_path):
    job = job_of(tmp_path, GRAY, GRAY)
    design = declare(job)
    res = frontend.free_interface(design, 'executable')
    assert res['status'] == PROVEN, res
    assert "parameters ['Width'], free" in res['detail']


def test_free_interface_distinguishes_text_from_mismatch(tmp_path):
    job = job_of(tmp_path, 'lzc', 'fixture_lzc')
    spec = tmp_path / 'ip' / 'spec' / 'fixture_lzc_spec.sv'
    text = spec.read_text()
    m = re.search(r'output\s+logic\s+(\[[^\]]*\])\s+cnt_o', text)
    assert m, 'anchor'
    # The same width written differently: not proven equal, not refuted either.
    spec.write_text(text.replace(m.group(0), m.group(0).replace(m.group(1), '[(' + m.group(1)[
        1:-1].split(':')[0] + '):0]')))
    res = frontend.free_interface(declare(job), 'executable')
    assert res['status'] == UNSUPPORTED, res
    # A port the DUT does not have is a genuine mismatch.
    spec.write_text(text.replace(m.group(0), m.group(0) + ',\n  output logic extra_o'))
    res = frontend.free_interface(declare(job), 'executable')
    assert res['status'] == FAILED, res


def test_free_design_refuses_specs_of_submodules(tmp_path):
    job = job_of(tmp_path, 'pick', 'fixture_pick_pair')
    # Its separate spec has no submodules, so there is nothing to bind.
    assert 'bind ' not in Path(bind.free(job)).read_text().split('\n', 1)[1]
    job.scope.update(spec_kind='rtl', spec='fixture_pick_pair')
    with pytest.raises(bind.BindError) as e:
        bind.free(job)
    assert e.value.status == UNSUPPORTED and 'fixture_pick' in str(e.value)
