// Copyright 2026 ETH Zurich and University of Bologna.
// Licensed under the Apache License, Version 2.0, see LICENSE for details.
// SPDX-License-Identifier: Apache-2.0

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
