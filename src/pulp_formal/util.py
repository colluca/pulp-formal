# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""Subprocess helpers, and HDL source files."""

import os
import shlex
import subprocess

# Files that hold HDL sources.
HDL_SUFFIXES = ('.sv', '.svh', '.v', '.vh')
# Defined while reading the sources, by the slang frontend and by every backend: they then all
# read the same code.
DEFINES = ('SYNTHESIS',)


def run_cmd(cmd, cwd, timeout, env=None, record=None):
    """Run a command; returns (returncode, or None on timeout, and the combined output).
    `record` is a file in `cwd` to write the command to first, as a shell script that runs it
    again from there, also without the environment variables that `env` leaves out."""
    if record is not None:
        unset = [] if env is None else sorted(set(os.environ) - set(env))
        lines = [['unset', name] for name in unset] + [cmd]
        record.write_text(''.join(
            ' '.join(shlex.quote(arg) for arg in line) + '\n' for line in lines))
    try:
        p = subprocess.run(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout, universal_newlines=True, env=env)
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        return None, out


def tool_version(cmd, flag):
    """Last line a tool prints for its version flag, or a note why there is none."""
    try:
        p = subprocess.run(cmd + [flag], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 'unavailable: {}'.format(e)
    lines = [l.strip() for l in p.stdout.splitlines() if l.strip() and not l.startswith('#')]
    return lines[-1] if lines else 'unknown'
