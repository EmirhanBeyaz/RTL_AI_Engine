module datapath_top #(parameter int WIDTH = 8) (
  input logic [WIDTH-1:0] a, b,
  output logic [WIDTH*datapath_pkg::LANE_COUNT-1:0] y
);
  import datapath_pkg::*;
  for (genvar lane = 0; lane < LANE_COUNT; lane++) begin : lanes
    mix_stage #(.WIDTH(WIDTH)) u_stage (
      .a(a), .b(b >> lane), .y(y[lane*WIDTH +: WIDTH])
    );
  end
endmodule
