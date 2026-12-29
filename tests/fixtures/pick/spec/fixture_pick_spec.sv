// Copyright 2026 ETH Zurich and University of Bologna.
// Licensed under the Apache License, Version 2.0, see LICENSE for details.
// SPDX-License-Identifier: Apache-2.0

// Predicate spec of the fixture_pick test fixture, with an input domain.
module fixture_pick_spec #(
  parameter int unsigned Width = 3
) (
  input  logic [Width-1:0] d_i,
  input  logic [1:0]       sel_i,
  input  logic             z_o
);

  always_comb begin
    // The domain: the select is within `d_i`.
    legal_sel: assume (sel_i < Width);
    picked: assert (z_o == d_i[sel_i]);
  end

endmodule
