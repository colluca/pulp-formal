# Tests

```sh
make pulp_formal_test [BACKEND=jasper|svlean]   # installs pulp-formal first
pytest [--backend jasper|svlean]                # or, in an environment with pulp-formal
```

Tests of one backend are marked `yosys_only`, `jasper_only` or `svlean_only`, and are skipped with the others.
Most fixture IPs have no Lean proofs, so with `--backend svlean` the tests on them are skipped.
The Lean tests run on `cc_binary_to_gray`.
They need Lake, and [SVLean](usage.md#backends) with its Lean package built: it must be on the path, or given to `make` as `SVLEAN=<svlean>/.venv/bin/svlean`.

CI runs the tests with the `yosys` and `svlean` backends, and checks that the commands in the [tutorial](tutorial.md) work as shown.
It does not run those with `jasper`, which needs a license.

The tests use their own fixture IPs, in [`tests/fixtures/`](../tests/fixtures).
They check that the runner proves correct designs, and rejects:

- faulty designs;
- faulty or incomplete specs;
- predicate specs that allow several outputs or none for some input in their domain;
- undefined or empty domains, and domains on outputs;
- unsupported properties;
- undeclared outputs, and malformed care masks;
- faults in unmasked bits, and masks that hide outputs or are not determined;
- state in a combinational IP;
- for sequential IPs, faults that need the reset rule or unbounded proofs to be caught.
