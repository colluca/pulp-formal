# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""How a report derives its claim."""

import pytest

from pulp_formal.report import (ERROR, FAILED, MISSING, PARTIALLY_VERIFIED, PROVEN,
                                RTL_AS_SPEC_FOR_DECLARED_CONFIGURATIONS, UNVERIFIED,
                                VERIFIED_FOR_DECLARED_CONFIGURATIONS, Report)


def report(scope_ok, obligations, kind='executable'):
    r = Report({})
    r.set_scope({'spec_kind': kind} if scope_ok else None, error='invalid scope')
    r.add([{'id': c + ':conformance', 'config': c, 'status': s} for c, s in obligations])
    return r


@pytest.mark.parametrize('scope_ok, obligations, claim', [
    (True, [('a', PROVEN), ('b', PROVEN)], VERIFIED_FOR_DECLARED_CONFIGURATIONS),
    (True, [('a', PROVEN), ('b', MISSING)], PARTIALLY_VERIFIED),
    (True, [('a', PROVEN), ('b', FAILED)], PARTIALLY_VERIFIED),
    (True, [('a', FAILED), ('b', MISSING)], UNVERIFIED),
    (False, [('a', MISSING)], UNVERIFIED),
])
def test_claim(scope_ok, obligations, claim):
    r = report(scope_ok, obligations)
    assert r.claim == claim
    assert bool(r.blockers) == (claim != VERIFIED_FOR_DECLARED_CONFIGURATIONS)


@pytest.mark.parametrize('scope_ok, obligations, claim', [
    (True, [('a', PROVEN), ('b', PROVEN)], RTL_AS_SPEC_FOR_DECLARED_CONFIGURATIONS),
    # Never PARTIALLY_VERIFIED: nothing was verified.
    (True, [('a', PROVEN), ('b', MISSING)], UNVERIFIED),
    (True, [('a', PROVEN), ('b', FAILED)], UNVERIFIED),
    (False, [('a', MISSING)], UNVERIFIED),
])
def test_rtl_as_spec_is_never_verified(scope_ok, obligations, claim):
    r = report(scope_ok, obligations, kind='rtl')
    assert r.claim == claim
    assert bool(r.blockers) == (claim != RTL_AS_SPEC_FOR_DECLARED_CONFIGURATIONS)


def test_only_an_invalid_scope_is_reported_among_the_obligations():
    assert report(True, []).obligations == []
    assert report(False, []).obligations == [
        {'id': 'scope', 'status': ERROR, 'detail': 'invalid scope'}]


def test_proven_configurations():
    r = report(True, [('a', PROVEN), ('b', FAILED), ('c', PROVEN)])
    assert r.proven_configurations == ['a', 'c']


def test_wall_time_runs_from_the_creation_of_the_report(monkeypatch):
    clock = iter([10.0, 93.25])
    monkeypatch.setattr('pulp_formal.report.time.monotonic', lambda: next(clock))
    assert Report({}).to_dict()['wall_time'] == 83.2
