# Tutorial

In this tutorial we verify a small IP with pulp-formal, from its RTL to a proof that covers every parameter value.

The tutorial is divided into two parts:

- In [Part 1](#part-1-symbiyosys) we verify the IP with SymbiYosys, for a list of parameter values.
- In [Part 2](#part-2-sv2lean) we verify it with sv2lean, for every parameter value at once.

## Setup

Everything runs in pulp-formal's [Docker image](usage.md#backends).
Clone pulp-formal, build the image, and open a shell in it:

<!-- skip -->
```sh
git clone https://github.com/colluca/pulp-formal.git
cd pulp-formal
docker build -t pulp-formal .
docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD:/work" pulp-formal
```

The base image is large, so the first build takes a while.

The container mounts the repository under `/work`, so you can edit files on your machine, with your own editor.
In the shell of the container, go to the directory of our example:

```sh
cd examples/tzc
```

All of the following commands have to be run in this directory, and all the files we mention can be found therein.

## The IP

Our IP is a trailing-zero counter (`tzc`).
It counts the zeros below the lowest one of its input, which is also the position of that one.
For example, with a `Width` of 8:

| `in_i` | `cnt_o` | `empty_o` |
|---|---|---|
| `00101000` | 3 | 0 |
| `00000001` | 0 | 0 |
| `00000000` | any | 1 |

If the input has no one, `empty_o` is set, and `cnt_o` has no meaning.

Take a look at its implementation in `dut.sv`.
Going through the bits one by one would give a long combinational path.
Instead, we build a binary tree with a leaf for each input bit.
Each node says whether there is a one among the leaves below it (`found`), and where the first one is (`index`).
It takes both from its children: the index is that of the lower child if that has found a one, and that of the upper child otherwise.

![The tree of tzc for a Width of 8 and the input 00101000. The ones are at positions 3 and 5. The index 3 goes from its leaf up to the root, as each node on the way takes it from the first of its children that has found a one.](assets/tzc-tree.svg)

The nodes are numbered from the root, so the children of node `n` are the nodes `2n+1` and `2n+2`.

## The spec

To verify the IP, we need a trusted [specification](specs.md): a proof can only show that the RTL does what the spec says.
Compare the implementation in `dut.sv`, with the following specification, implemented as an [executable model](specs.md#executable-model):

<!-- excerpt: spec.sv -->
```systemverilog
// spec.sv

module spec #(
  parameter int unsigned Width = 8,
  localparam int unsigned NumLevels = $clog2(Width)
) (
  input  logic [Width-1:0]     in_i,
  output logic [NumLevels-1:0] cnt_o,
  output logic [NumLevels-1:0] cnt_o_care,
  output logic                 empty_o
);

  initial begin
    legal_width: assume (Width >= 2 && Width <= 2 ** 30);
  end

  always_comb begin
    cnt_o   = '0;
    empty_o = 1'b1;
    for (int unsigned i = 0; i < Width; i++) begin
      if (empty_o && in_i[i]) begin
        cnt_o   = NumLevels'(i);
        empty_o = 1'b0;
      end
    end
  end

  // If there is no one, cnt_o can have any value.
  assign cnt_o_care = {NumLevels{!empty_o}};

endmodule
```

The specification computes the outputs in the most obvious way, going through the bits one by one.
This would make a slow circuit, but it is easy to review, and that is what matters for a spec.

It has one more port than the RTL, `cnt_o_care`, a [care mask](specs.md#completeness-and-care-masks) saying which bits of `cnt_o` matter and when.
As mentioned, when the input vector is all zeros (empty) the RTL may return any count.

The `legal_width` assumption specifies which parameter values are legal.
For simplicity, we restrict `Width` to lie between 2 and 2<sup>30</sup>.

## Part 1: SymbiYosys

The `yosys` [backend](usage.md#backends) uses [SymbiYosys](https://github.com/YosysHQ/sby).

### The first proof

SymbiYosys can only work on an elaborated design, with a value for every parameter.
The [scope](scopes.md) lists the values to prove.
Ours, `scope.yaml`, starts with a few common widths:

<!-- excerpt: scope.yaml -->
```yaml
parameters:
  Width: [2, 4, 8]
```

Run pulp-formal with it, and with `sources.f`, which lists the files of the RTL and of the spec:

```sh
pulp-formal prove dut --spec spec --scope scope.yaml --flist sources.f
```

The output of the command shows that pulp-formal proved 18 obligations.
For each width, 6 obligations are proven, as listed in [obligations](obligations.md).

For each obligation which requires a proof, pulp-formal generates a [harness](obligations.md#harnesses), in the `harnesses` folder within the output directory `build/dut/`.
As an example, have a look at the `conformance` harness in `build/dut/harnesses/conformance`.
It consists of two files.

The first, `top.sv`, is the top module of the proof.
It feeds the same input to the RTL and to the spec, and asserts that their outputs are equal:

<!-- excerpt: build/dut/harnesses/conformance/top.sv -->
```systemverilog
dut #(.Width(Width)) i_dut (.in_i(in_i), .cnt_o(dut_cnt_o), .empty_o(dut_empty_o));
spec #(.Width(Width)) i_spec (.in_i(in_i), .cnt_o(spec_cnt_o), .empty_o(spec_empty_o), .cnt_o_care(spec_cnt_o_care));
always_comb pf_equal_cnt_o: assert ((dut_cnt_o & spec_cnt_o_care) == (spec_cnt_o & spec_cnt_o_care));
always_comb pf_equal_empty_o: assert (dut_empty_o == spec_empty_o);
```

The care mask sets the bits of `cnt_o` that do not matter to 0 on both sides, so they are always equal.

The second, `roles.json`, is the role table.
It specifies how to treat the assertions and assumptions within the RTL and the spec:

<!-- excerpt: build/dut/harnesses/conformance/roles.json -->
```json
[
  {
    "action": "remove",
    "flavor": "assert",
    "instance": "i_dut"
  },
  {
    "action": "remove",
    "flavor": "assume",
    "instance": "i_dut"
  }
]
```

All assumptions and assertions in the RTL are removed, as specified in the [obligations](obligations.md#conformance) page.

This file is only for reference: each backend applies the roles in its own way.
The [Yosys backend](api/yosys_backend.md) applies them in a script it generates for SymbiYosys.
For the conformance proof of the 4-bit `tzc` this script can be found at `build/dut/Width-4/conformance/script.sby` and the following lines apply the transformations defined in the role table:

<!-- excerpt: build/dut/Width-4/conformance/script.sby -->
```
chformal -assert -remove *$pf_conformance.i_dut *$pf_conformance.i_dut.* %u
chformal -assume -remove *$pf_conformance.i_dut *$pf_conformance.i_dut.* %u
```

pulp-formal launches SymbiYosys with the command logged in `command.sh`, in the same directory:

<!-- excerpt: build/dut/Width-4/conformance/command.sh -->
```sh
sby -f script.sby -d sby
```

You can run this file from its directory to reproduce a single proof.

### More widths

All obligations are proven, but only for the three widths that we listed.
Let's prove all widths up to 8.
Change `scope.yaml` to:

<!-- file: scope.yaml -->
```yaml
parameters:
  Width: {range: [2, 8]}
```

and run the same command again:

<!-- fails -->
```sh
pulp-formal prove dut --spec spec --scope scope.yaml --flist sources.f
```

```
dut: PARTIALLY_VERIFIED
  obligations:   4 FAILED, 38 PROVEN
  spec: spec (executable)
  configurations proven: 3 of 7 declared
  parameters: Width 2..8
  blocker: 4 obligations not proven: {'FAILED': 4}
  FAILED Width=3:conformance: counterexample found (failed: pf_equal_empty_o)
  FAILED Width=5:conformance: counterexample found (failed: pf_equal_empty_o)
  FAILED Width=6:conformance: counterexample found (failed: pf_equal_empty_o)
  FAILED Width=7:conformance: counterexample found (failed: pf_equal_empty_o)
  report: /work/examples/tzc/build/dut/report.json
```

This tells us the `pf_equal_empty_o` assertion in the conformance harness failed.
Our IP has a bug: `empty_o` is wrong for every width that is not a power of two.

### The counterexample

For each failed assertion, SymbiYosys writes an input that violates it, as a testbench (`trace_tb.v`) and as a waveform (`trace.vcd`).

`grep` the harness input in the testbench:
```sh
grep "PI_in_i =" build/dut/Width-5/conformance/sby/engine_0/trace_tb.v
```

and you'll find that, for a `Width` of 5, the offending input is:
```
    PI_in_i = 5'b00000;
```

There is no 1 in the input, but the RTL finds one.
With `Width=5` the tree still has 8 leaves, but we only have 5 input bits: nothing drives `found` for the last three leaves.
In the proof, an undriven signal can have any value, so also 1.
If `Width` is a power of two, every leaf has an input bit, which is why our first proof did not see the bug.

Add the missing branch to `dut.sv`:

<!-- patch: dut.sv -->
```diff
     if (k < Width) begin : g_input
       assign found[NumLeaves-1+k] = in_i[k];
+    end else begin : g_unused
+      assign found[NumLeaves-1+k] = 1'b0;
     end
```

and prove it again:

```sh
pulp-formal prove dut --spec spec --scope scope.yaml --flist sources.f
```

```
dut: VERIFIED_FOR_DECLARED_CONFIGURATIONS
  obligations:   42 PROVEN
  spec: spec (executable)
  configurations proven: 7 of 7 declared
  parameters: Width 2..8
  report: /work/examples/tzc/build/dut/report.json
```

Now all widths up to 8 are proven.
But what about 9, or 65?
We can never be certain that the IP is fully verified unless we sweep all possible configurations.
An engineer would not argue this way.
They would look at the tree and reason that it is right for *any* width.
In Part 2 we formalize this reasoning and verify the IP for arbitrary parameter values in one shot.

## Part 2: sv2lean

[Lean](https://lean-lang.org) is a popular programming language for stating theorems and verifying proofs.
[sv2lean](https://github.com/colluca/sv2lean/blob/main/docs/index.md) translates SystemVerilog to Lean **before elaboration**, so the parameters remain symbolic.
It does not come with a solver for automatically generating proofs: which is left to an engineer or to AI.

The `sv2lean` backend therefore works [in two phases](usage.md#single-phase-and-two-phase-backends): `prepare` generates the statements to prove, and `prove` checks their proofs.

### The statements

```sh
pulp-formal prepare dut --spec spec --scope scope.yaml --flist sources.f
```

`prepare` generates the same harnesses as in Part 1, and then invokes sv2lean to translate them to Lean, together with their submodules.
The proof-related outputs are now in `build/dut/free`: a single run covers all parameter values, which are left free, so the directory is called `free`, instead of e.g. `Width-4`.
As in Part 1, the command is logged in `command.sh`:

<!-- excerpt: build/dut/free/command.sh -->
```sh
sv2lean translate --flist sources.f
  ...
  --objectives objectives.json --out sv2lean
```

This `sources.f` is also generated by pulp-formal, and it includes our own `sources.f`, plus the top module of every generated harness:

<!-- excerpt: build/dut/free/sources.f -->
```
-F ../../../sources.f
...
../harnesses/spec.domain_determinism/top.sv
../harnesses/spec.determinism/top.sv
../harnesses/spec.domain/top.sv
../harnesses/conformance/top.sv
```

`objectives.json` lists the harnesses, with the roles from `roles.json`, so that sv2lean knows which assumptions and assertions to use in each statement.

sv2lean generates a Lean file per RTL module, in `build/dut/free/sv2lean/Gen/`.
If you take a look at `dut.lean`, for example, you will see that `Width` remains symbolic, and can have any 32-bit value:

<!-- excerpt: build/dut/free/sv2lean/Gen/dut.lean -->
```lean
structure Params where
  Width : BitVec 32
```

The module itself is a function, `run`, from the parameters and the inputs to the outputs.
You can recognize the RTL in it, e.g. the assignment of `found[n]`:

<!-- excerpt: build/dut/free/sv2lean/Gen/dut.lean -->
```lean
let found_5 := Op.bitWrite true s_2 n
  (Op.or (Op.bitRead true found_1 (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 1)))
    (Op.bitRead true found_1 (Op.add (Op.mul (Op.const 32 2) n) (Op.const 32 2))))
```

The documentation of sv2lean explains how the [translation](https://github.com/colluca/sv2lean/blob/main/docs/translation.md) works.

Each harness becomes a statement to prove.
For `conformance`, this can be found in `pf_conformance.lean`:

<!-- excerpt: build/dut/free/sv2lean/Gen/pf_conformance.lean -->
```lean
def prove_objective : Prop :=
  ∀ p : Params,
    prop.i_spec.legal_width p = 1#1 →
    wf p ∧
    ∀ (i : Inputs p) (c : Choices p),
      (prop.pf_equal_cnt_o p i c = 1#1) ∧
      (prop.pf_equal_empty_o p i c = 1#1)
```

It reads: for all parameters `p` that satisfy the assumption `legal_width` of the spec, and for all inputs `i`, both assertions of the harness hold.
The first `∀` is what we could not have in Part 1.

The sv2lean documentation explains the other two elements of the statement, the [choices](https://github.com/colluca/sv2lean/blob/main/docs/translation.md#procedural-code-and-choices) `c` and the [well-formedness](https://github.com/colluca/sv2lean/blob/main/docs/translation.md#well-formedness) condition `wf p`.

Finally, `prepare` generates a scaffold for the proofs, `build/dut/free/Proofs.scaffold.lean`.
It has a theorem for each statement, with `sorry`, Lean's placeholder for a missing proof, where the proof should go:

<!-- excerpt: build/dut/free/Proofs.scaffold.lean -->
```lean
theorem conformance : Propositions.conformance := by
  sorry
```

You could have an AI agent generate the proofs from this scaffold.

### The idea of the proof

For this tutorial we already have a proof, in [`lean_proofs/Proofs.lean`](../examples/tzc/lean_proofs/Proofs.lean).
Let's open it and see how it works.

First, we define what it means to find the first 1 in a bit vector `t`, from a `lo` bit up to, but not including, a `hi` bit.
`f` states whether a 1 was found between `lo` and `hi` and `x` says at which position.
They are all inputs to the following function, which checks whether `f` and `x` are correct, by definition.

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
def First (t : Nat → Bool) (lo hi : Nat) (f : Bool) (x : Nat) : Prop :=
  if f then lo ≤ x ∧ x < hi ∧ t x = true ∧ ∀ j, lo ≤ j → j < x → t j = false
  else ∀ j, lo ≤ j → j < hi → t j = false
```

If `f` is set, there must be a 1 in position `x`, and all bits from `lo` up to it must be 0.
Otherwise all bits from `lo` up to `hi` must be 0, and `x` can be anything, as in the spec.

The heart of the proof is what a node does with its two children:

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
theorem First.merge {t : Nat → Bool} {lo mid hi : Nat} {f' f'' : Bool} {x' x'' : Nat}
    (lower : First t lo mid f' x') (upper : First t mid hi f'' x'')
    (h1 : lo ≤ mid) (h2 : mid ≤ hi) :
    First t lo hi (f' || f'') (if f' then x' else x'') := by
  grind [First]
```

A theorem first lists its inputs, which can have any value, and its hypotheses.
Its claim follows after the colon.
Here, the inputs are in curly braces, which means that Lean infers them, in this case from the hypotheses.
The hypotheses are that `f'` and `x'` give the first one of a block of bits (`lo` to `mid`), and `f''` and `x''` that of the next block (`mid` to `hi`).
The claim is that `f' || f''` and `if f' then x' else x''` respectively give the `f` bit and `x` position of both blocks combined (`lo` to `hi`).
These two expressions have the same form as the assignments each node makes in the RTL, in the `g_nodes` loop of [`dut.sv`](../examples/tzc/dut.sv):

<!-- excerpt: dut.sv -->
```systemverilog
assign found[n] = found[2*n+1] | found[2*n+2];
assign index[n] = found[2*n+1] ? index[2*n+1] : index[2*n+2];
```

`f'` and `x'` correspond to the `found` and `index` of the first child, and `f''` and `x''` to those of the second.

What follows `by` is the proof.
`grind` is one of Lean's tactics, i.e., programs that search for a proof.
Given the definition of `First`, it goes through all the cases by itself.

What we have to prove next is that the tree does this at every node: if both children correctly report the first 1 of their own block, the parent node correctly reports the first 1 of the two blocks combined.
Going up from the leaves, it follows that the root correctly reports the first 1 of all leaves.

To enumerate the nodes of the tree, we use their indexes, as assigned in the figure of the [tree](#the-ip).
`node l k` is the number of the `k`-th node of level `l`, where level 0 is the root and `k` counts from 0:

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
def node (l k : Nat) : Nat := 2 ^ l - 1 + k
```

Now we can state the theorem about the whole tree:

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
theorem tree {t : Nat → Bool} {found : Nat → Bool} {index : Nat → Nat} {L : Nat}
    (leaf_found : ∀ k, k < 2 ^ L → found (node L k) = t k)
    (leaf_index : ∀ k, k < 2 ^ L → index (node L k) = k)
    (node_found : ∀ n, n < 2 ^ L - 1 → found n = (found (2 * n + 1) || found (2 * n + 2)))
    (node_index : ∀ n, n < 2 ^ L - 1 →
      index n = if found (2 * n + 1) then index (2 * n + 1) else index (2 * n + 2)) :
    First t 0 (2 ^ L) (found 0) (index 0) := by
```

The theorem is about a tree with `L` levels, which has `2 ^ L` leaves and `2 ^ L - 1` other nodes.
The leaves are the nodes of level `L`, so leaf `k` is `node L k`, and `t k` is its input bit.

`found` and `index` are functions that calculate `f` and `x`, as defined above, for each node.
That is, `found n` states whether there is a one among the leaves below node `n`, and `index n` at which position the first one is.

The hypotheses state how the functions calculate their results:

- `leaf_found`: a leaf finds a one if its input bit is 1.
- `leaf_index`: the index of leaf `k` is its own position, `k`, in the vector `t`.
- `node_found`: any other node `n` finds a 1 if one of its children, `2 * n + 1` and `2 * n + 2`, finds one.
- `node_index`: its index is that of the lower child if that has found a 1, and that of the upper child otherwise.

For now, we take these for granted, and later show that they hold for the RTL.

The claim is about the root, node 0.
It says that `found 0` tells whether there is a one among all leaves, from 0 up to `2 ^ L`, and if so, `index 0` is the position of the first.
These are the two values that the IP outputs: `cnt_o` is the index of the root, and `empty_o` is the inverse of `found 0`.

We do not go through its proof here.
It is by induction, from the leaves up to the root, and uses `First.merge` at every node to combine the results of its two children.

### From the idea to the generated programs

Nothing so far mentions SystemVerilog: `tree` is about any `found` and `index` that satisfy its four hypotheses.
The rest of the file, more than 400 lines, shows that this is what the generated programs compute.
We only look at its main steps.

**The RTL is such a tree.**
`foundDrive_eq` shows that the drivers of the `found` signal in the RTL calculate what `tree` asks of the `found` function, in the hypotheses `leaf_found` and `node_found`.
`indexDrive_eq` does the same for `index`:

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
theorem foundDrive_eq (a : BitVec (W_in_i p)) (x : BitVec (W_found p)) (m : Nat)
    (hm : m < W_found p) :
    (foundDrive p a x).getLsbD m =
      if m < 2 ^ L - 1 then x.getLsbD (2 * m + 1) || x.getLsbD (2 * m + 2)
      else a.getLsbD (m - (2 ^ L - 1)) := by
```

The left side of the equation is the bit that the RTL drives on `found` for node `m`, given the input `a` and the bits `x` of `found`, from which it reads those of the children.
The right side is what the hypotheses of `tree` ask for: the OR of the two children if the node has any (`node_found`), and the input bit if it is a leaf (`leaf_found`).

With these equations, `rtl_correct` applies `tree` to the outputs of `run`, proving that the module computes the right `f` (the inverse of `empty_o`) and `x` (`cnt_o`) for the whole input:

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
theorem rtl_correct (a : BitVec (W_in_i p)) (c : Choices p) :
    First a.getLsbD 0 (2 ^ L) (!(run p ⟨a⟩ c).out.empty_o.getLsbD 0)
      (run p ⟨a⟩ c).out.cnt_o.toNat := by
```

**The spec finds the first one, too.**
`spec_correct` makes the same claim about the spec.
It is another induction, on the iterations of the loop: after `i` of them, the spec has the first 1 of the first `i` bits.
The next bit is a block of its own, so it uses `First.merge` again.

**So they are equal.**
If two pairs of `f` and `x` satisfy `First` for the same block of bits, then their `f` are equal, and so are their `x` if there is a 1:

<!-- excerpt: lean_proofs/Proofs.lean -->
```lean
theorem First.unique {t : Nat → Bool} {lo hi : Nat} {f f' : Bool} {x x' : Nat}
    (h : First t lo hi f x) (h' : First t lo hi f' x') : f = f' ∧ (f = true → x = x') := by
  grind [First]
```

The theorem `conformance` concludes from this that `empty_o` of the RTL and of the spec are the same, and so is `cnt_o` if there is a one.
If there is none, the care mask makes the assertion on `cnt_o` true.

### Checking the proof

```sh
pulp-formal prove dut --spec spec --backend sv2lean --scope scope.yaml --flist sources.f
```

The output of the command shows that the claim is now `VERIFIED`, without a list of configurations.
It holds for **all** parameter values that the spec declares legal, i.e., for every width from 2 to 2<sup>30</sup>.

Would it also have caught the bug from Part 1?
Let's remove the fix from `dut.sv`:

<!-- patch: dut.sv -->
```diff
     if (k < Width) begin : g_input
       assign found[NumLeaves-1+k] = in_i[k];
-    end else begin : g_unused
-      assign found[NumLeaves-1+k] = 1'b0;
     end
```

and check the same proof again:

<!-- fails -->
```sh
pulp-formal prove dut --spec spec --backend sv2lean --scope scope.yaml --flist sources.f
```

The proof does not compile anymore: the IP cannot be verified.
Unlike SymbiYosys, Lean does not give us a counterexample: the errors only say where the proof breaks, though we could ask an AI to generate a counterexample, as we did for the proof.

### Conclusion

However complex the proof may be, we do not have to review it or blindly trust it, it is verified by the Lean kernel.
What we have to review or trust are:

- the spec,
- the harnesses generated by pulp-formal,
- the sv2lean translation,
- and the Lean kernel.

The tools are the same for every IP, so the effort of reviewing and testing them is shared.
Only the spec has to be reviewed or trusted for a new IP.
