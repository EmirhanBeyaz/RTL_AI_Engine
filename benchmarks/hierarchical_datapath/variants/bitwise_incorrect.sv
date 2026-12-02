`include "datapath_options.svh"
module bitwise_unit #(parameter int WIDTH = 8) (
  input logic [WIDTH-1:0] a, b,
  output logic [WIDTH-1:0] y
);
  // Deliberately wrong: OR replaces XOR.
  assign y = `ENABLE_XOR ? (a | b) : a;
endmodule
