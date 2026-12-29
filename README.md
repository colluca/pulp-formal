# pulp-formal

[![ci](https://github.com/colluca/pulp-formal/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/colluca/pulp-formal/actions/workflows/ci.yml)
[![docker](https://github.com/colluca/pulp-formal/actions/workflows/docker.yml/badge.svg?branch=main)](https://github.com/colluca/pulp-formal/actions/workflows/docker.yml)

pulp-formal is a formal verification tool for SystemVerilog IPs.
You describe what an IP should do in a spec, and which configurations to check in a scope file.
pulp-formal builds the harnesses that check the IP against its spec, and the spec itself, runs formal tools on them, and reports what has been proven.

## Getting started

Check out the [documentation](https://colluca.github.io/pulp-formal/). Within it you will find a [tutorial](https://colluca.github.io/pulp-formal/tutorial/) to get started using pulp-formal.

## Status

pulp-formal is under development: it has no releases yet, and anything may change.
What it supports depends on the [backend](https://colluca.github.io/pulp-formal/usage/#backends).

## License

pulp-formal is released under the [Apache License 2.0](https://github.com/colluca/pulp-formal/blob/main/LICENSE).
The IP in `tests/fixtures/cc_binary_to_gray` is from [common_cells](https://github.com/pulp-platform/common_cells), under the [Solderpad Hardware License 0.51](https://github.com/colluca/pulp-formal/blob/main/tests/fixtures/cc_binary_to_gray/LICENSE).
