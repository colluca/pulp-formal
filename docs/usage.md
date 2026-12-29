# Usage

## Installation

Install pulp-formal from [PyPI](https://pypi.org/project/pulp-formal/):

```sh
pip install pulp-formal
```

To work on pulp-formal itself, install it from its repository with [uv](https://docs.astral.sh/uv/), which uses the dependencies locked in [`uv.lock`](../uv.lock):

```sh
uv sync --extra test   # in the root of the repository, creates .venv
source .venv/bin/activate
```

## Backends

pulp-formal verifies IPs using third-party formal verification tools, or **backends**.
Each backend requires its own tools to be installed:

| Backend | Required tools |
|---|---|
| `yosys` | [Yosys](https://github.com/YosysHQ/yosys) with the [yosys-slang](https://github.com/povik/yosys-slang) plugin, and [SymbiYosys](https://github.com/YosysHQ/sby) |
| `jasper` | Cadence Jasper, and Yosys with the yosys-slang plugin, to read the design |
| `svlean` | [SVLean](https://github.com/colluca/svlean) (`pip install svlean`), with its Lean package built once (`cd "$(svlean lean-path)" && lake build`), and Lake from [elan](https://github.com/leanprover/elan) |

Only the `jasper` backend supports [sequential](scopes.md) IPs.

We provide a Docker image, which has pulp-formal with the `yosys` and `svlean` backends:

```sh
docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD:/work" ghcr.io/colluca/pulp-formal
```

The command opens a shell in the current directory, mounted at `/work`.

To build the image yourself, from the [`Dockerfile`](../Dockerfile), run `docker build -t pulp-formal .` at the root of the repository.

## Usage

### `prove`

```sh
pulp-formal prove <dut> --scope <scope.yaml> --flist <file list> [--spec <module>]
            [--backend yosys|jasper|svlean] [--builddir build] [--jobs N]
pulp-formal prove --manifest <manifest.yaml> --flist <file list>
            [--backend yosys|jasper|svlean] [--builddir build] [--jobs N]
```

Options:

- `<dut>`: the DUT module, which also names the build directory.
- `--scope`: the [scope](scopes.md) of the IP.
- `--flist`: a slang command file that lists the sources of both the DUT and the spec, such as <code><a href="https://github.com/pulp-platform/bender">bender</a> script flist-plus</code> writes.
  Relative paths in it are relative to the file list.
- `--spec`: the spec module, by default `<dut>_spec`.
- `--backend`: the [backend](#backends), `yosys`, `jasper` or `svlean`, by default the `PULP_FORMAL_BACKEND` environment variable, or `yosys`.
- `--yosys`, `--sby`, `--jasper`, `--svlean`, `--lake`: the commands of the respective tools, by default the `YOSYS`, `SBY`, `JASPER`, `SVLEAN` and `LAKE` environment variables.

`prove` writes `<builddir>/<dut>/report.json`, and fails unless every obligation is proven (see [Obligations and report](obligations.md#report)).
It skips the IPs that the chosen backend does not support.

Running `prove` with `--manifest <manifest.yaml>`, in place of `<dut>`, `--scope` and `--spec`, verifies every IP that the manifest lists, in its order:

```yaml
ips:
  - dut: cc_lzc               # as <dut>
    scope: cc_lzc/scope.yaml  # as --scope, relative to the manifest
    spec: cc_lzc_spec         # optional, as --spec
```

#### Single-phase and two-phase backends

With the `yosys` and `jasper` backends pulp-formal operates in a **single phase**: the solver finds the proofs itself, so a single command (`prove`) builds the harnesses and proves every obligation through the backend's solver.

The `svlean` backend does not itself generate any proofs, so pulp-formal operates in **two phases** (`prepare` and `prove`):

1. `pulp-formal prepare` builds the harnesses and translates them into Lean propositions, with a scaffold of the theorems to prove.
2. A person, or an agent, writes proofs for the generated theorems.
3. `pulp-formal prove` checks the proofs against the generated propositions.

### `status`

```sh
pulp-formal status --manifest <manifest.yaml> --flist <file list> [--builddir build] [--plot <file>]
```

`status` summarizes the results of earlier `prove` runs, from the reports in `<builddir>`.
It prints a table with one row per IP in the file list, including those not covered by the manifest.

`--plot <file>` also plots several summary statistics.
