/-
Copyright 2026 ETH Zurich and University of Bologna.
Licensed under the Apache License, Version 2.0, see LICENSE for details.
SPDX-License-Identifier: Apache-2.0
-/
import Lean

/-!
Checks which theorems of the module `Proofs` prove their propositions, for `proof_admission.py`.

    lean --run Audit.lean <theorem> <proposition> [<theorem> <proposition> ...]

It prints one line of JSON for each theorem: the axioms that it depends on, or the reason why it
does not prove the proposition.

The proof module is loaded as data, not imported by this file. So nothing that it defines, such as
a macro or a command, can change what is checked here.
-/

open Lean

/-- The axioms that the constant `name` depends on. This goes through the definitions and proofs
themselves, as the axioms that Lean stores with a module are only what the module claims. -/
def axiomsOf (env : Environment) (name : Name) : Except String (Array Name) := do
  let mut axioms := #[]
  let mut seen : NameSet := {}
  let mut todo := #[name]
  while !todo.isEmpty do
    let c := todo.back!
    todo := todo.pop
    if seen.contains c then continue
    seen := seen.insert c
    let some info := env.find? c | throw s!"unknown constant {c}"
    if info matches .axiomInfo _ then axioms := axioms.push c
    todo := todo ++ info.getUsedConstantsAsSet.toArray
  return axioms.qsort Name.lt

/-- The axioms of the theorem `thm`, if it proves the proposition `prop`. -/
def audit (env : Environment) (thm prop : Name) : Except String (Array Name) := do
  let some info := env.find? thm | throw s!"no theorem {thm}"
  let .thmInfo t := info | throw s!"{thm} is not a theorem"
  match Kernel.isDefEq env {} t.type (.const prop []) with
  | .ok true => axiomsOf env thm
  | _ => throw s!"type mismatch: {thm} does not prove {prop}"

def main (args : List String) : IO Unit := do
  initSearchPath (← findSysroot)
  let env ← importModules #[{module := `Propositions}, {module := `Proofs}] {}
  let rec go : List String → IO Unit
    | thm :: prop :: rest => do
      let result := match audit env thm.toName prop.toName with
        | .ok axioms => ("axioms", toJson (axioms.map toString))
        | .error e => ("error", toJson e)
      IO.println (Json.mkObj [("theorem", toJson thm), result]).compress
      go rest
    | _ => pure ()
  go args
