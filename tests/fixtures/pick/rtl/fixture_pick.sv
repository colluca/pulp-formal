// Copyright 2026 ETH Zurich and University of Bologna.
// Licensed under the Apache License, Version 2.0, see LICENSE for details.
// SPDX-License-Identifier: Apache-2.0

// Picks the bit `sel_i` of `d_i`. A select past the end of `d_i` is outside the domain of its
// spec.
module fixture_pick #(
  parameter int unsigned Width = 3
) (
  input  logic [Width-1:0] d_i,
  input  logic [1:0]       sel_i,
  output logic             z_o
);

  assign z_o = d_i[sel_i];

endmodule
