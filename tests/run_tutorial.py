# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0
"""Follow docs/tutorial.md: run its commands, and check that it shows what they give.

    docker run --rm -v "$PWD:/src:ro" pulp-formal \\
        bash -c 'cp -r /src/docs /src/examples /src/tests . && python3 tests/run_tutorial.py'

The tutorial changes the files of its example, so this runs it on a copy, in the container.

It goes through the code blocks of the tutorial in order, from the root of the repository. What it
does with a block depends on the comment on the line before it, which the rendered page hides:

    <!-- file: PATH -->     write the block to PATH, as the reader is told to
    <!-- patch: PATH -->    apply the block, a diff without line numbers, to PATH
    <!-- excerpt: PATH -->  check that PATH has the block
    <!-- fails -->          run the block, and check that its last command fails
    <!-- skip -->           do nothing: the block is for the reader's own machine

Without a comment, an `sh` block is run and must succeed, and a block without a language is the
output of the commands before it. Any other block is an error, so that none goes unchecked.

In an output or an excerpt, a line `...` stands for anything, also for nothing. Excerpts are
compared without comments, line breaks and indentation, so the tutorial can leave out the former
and choose the latter. Those of shell scripts (`.sh`) keep all but the line breaks and indentation,
as `--` starts an option there.

It needs only Python, and the tools that the tutorial runs.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TUTORIAL = ROOT / 'docs' / 'tutorial.md'
# What the tutorial builds, in the directory of its example.
BUILDDIR = ROOT / 'examples' / 'tzc' / 'build'

BLOCK = re.compile(r'(?:^<!-- (?P<mark>[a-z]+)(?:: (?P<path>\S+))? -->\n)?'
                   r'^```(?P<lang>\S*)\n(?P<text>.*?)^```$', re.M | re.S)


class Mismatch(Exception):
    """The tutorial does not show what is there."""


def chunks(text):
    """The parts of a block between its `...` lines."""
    return [c for c in re.split(r'^\s*\.\.\.\s*$', text, flags=re.M) if c.strip()]


def check_order(parts, text, what):
    """Check that `text` has all `parts`, in this order."""
    pos = 0
    for part in parts:
        found = text.find(part, pos)
        if found < 0:
            raise Mismatch('not in {}:\n{}\n--- which is:\n{}'.format(what, part, text))
        pos = found + len(part)


def check_output(block, output):
    lines = '\n'.join(line.rstrip() for line in output.splitlines()) + '\n'
    parts = chunks(block)
    check_order(parts, lines, 'the output')
    # Without `...` at an end, nothing may be left out there.
    if not block.lstrip().startswith('...') and not lines.startswith(parts[0]):
        raise Mismatch('the output starts with more than the tutorial shows:\n' + lines)
    if not block.rstrip().endswith('...') and not lines.endswith(parts[-1]):
        raise Mismatch('the output ends with more than the tutorial shows:\n' + lines)


def normalize(code, comments=True):
    """Code without line breaks and indentation and, with `comments`, without the comments of
    SystemVerilog and Lean."""
    if comments:
        code = re.sub(r'/-.*?-/', ' ', code, flags=re.S)
        code = re.sub(r'(//|--).*', ' ', code)
    return ' '.join(code.split())


def check_excerpt(block, path):
    comments = path.suffix != '.sh'
    check_order([normalize(c, comments) for c in chunks(block)],
                normalize(path.read_text(), comments), str(path))


def patch(block, path):
    lines = block.splitlines()
    old = ''.join(line[1:] + '\n' for line in lines if line[:1] != '+')
    new = ''.join(line[1:] + '\n' for line in lines if line[:1] != '-')
    text = path.read_text()
    if text.count(old) != 1:
        raise Mismatch('{} does not have once:\n{}'.format(path, old))
    path.write_text(text.replace(old, new))


class Shell:
    """Runs the `sh` blocks. Like the reader's shell, it stays in the directory they change to."""

    def __init__(self):
        self.cwd = ROOT
        self.output = None

    def run(self, commands, fails):
        with tempfile.NamedTemporaryFile('r') as cwd:
            # -e: every command but the last must succeed, also in a block that fails.
            script = 'trap \'pwd > "{}"\' EXIT\n{}'.format(cwd.name, commands)
            done = subprocess.run(['bash', '-e', '-c', script], cwd=str(self.cwd), text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.cwd = Path(cwd.read().strip())
        self.output = done.stdout
        if (done.returncode != 0) != fails:
            raise Mismatch('exit code {}, with the output:\n{}'.format(
                done.returncode, done.stdout))


def follow(shell, block):
    """Do what the tutorial says in one block, and return what that was."""
    mark, path, lang, text = block.group('mark', 'path', 'lang', 'text')
    if mark == 'skip':
        return 'skip'
    if mark in ('file', 'patch', 'excerpt') and path:
        file = shell.cwd / path
        if mark == 'file':
            file.write_text(text)
        elif mark == 'patch':
            patch(text, file)
        else:
            check_excerpt(text, file)
        return '{} {}'.format(mark, path)
    if lang == 'sh' and mark in (None, 'fails'):
        shell.run(text, fails=mark == 'fails')
        return 'run {}'.format(text.splitlines()[0])
    if not lang and mark is None:
        if shell.output is None:
            raise Mismatch('an output without a command before it')
        check_output(text, shell.output)
        return 'output'
    raise Mismatch('the runner does not know what to do with this block')


def main():
    if BUILDDIR.exists():
        sys.exit('{} exists, but the tutorial starts without it, and with the original files of '
                 'the example.'.format(BUILDDIR))
    tutorial = TUTORIAL.read_text()
    blocks = list(BLOCK.finditer(tutorial))
    # A block that BLOCK does not match, e.g. an indented one, would go unchecked.
    if 2 * len(blocks) != len(re.findall(r'^\s*```', tutorial, re.M)):
        sys.exit('{}: not every line with ``` belongs to a block that the runner can read'.format(
            TUTORIAL.relative_to(ROOT)))
    shell = Shell()
    for block in blocks:
        line = 1 + tutorial.count('\n', 0, block.start('lang'))
        where = '{}:{}'.format(TUTORIAL.relative_to(ROOT), line)
        try:
            print('{}: {}'.format(where, follow(shell, block)), flush=True)
        except (Mismatch, OSError) as e:
            sys.exit('{}: {}'.format(where, e))
    print('The tutorial works.')


if __name__ == '__main__':
    main()
