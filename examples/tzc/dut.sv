// Copyright 2026 ETH Zurich and University of Bologna.
// Licensed under the Apache License, Version 2.0, see LICENSE for details.
// SPDX-License-Identifier: Apache-2.0

module dut #(
  parameter int unsigned Width = 8,
  localparam int unsigned NumLevels = $clog2(Width)
) (
  input  logic [Width-1:0]     in_i,
  output logic [NumLevels-1:0] cnt_o,
  output logic                 empty_o
);

  localparam int unsigned NumLeaves = 2 ** NumLevels;

  logic [2*NumLeaves-2:0]                found;  // is there a one below the node?
  logic [2*NumLeaves-2:0][NumLevels-1:0] index;  // if so, where is the first?

  // The leaves are the last nodes, with one input bit each.
  for (genvar k = 0; k < NumLeaves; k++) begin : g_leaves
    if (k < Width) begin : g_input
      assign found[NumLeaves-1+k] = in_i[k];
    end
    assign index[NumLeaves-1+k] = NumLevels'(k);
  end

  // All other nodes choose between their children.
  for (genvar n = 0; n < NumLeaves - 1; n++) begin : g_nodes
    assign found[n] = found[2*n+1] | found[2*n+2];
    assign index[n] = found[2*n+1] ? index[2*n+1] : index[2*n+2];
  end

  assign cnt_o   = index[0];
  assign empty_o = !found[0];

endmodule
