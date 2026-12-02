module mix_stage #(parameter int WIDTH = 8) (
  input logic [WIDTH-1:0] a, b,
  output logic [WIDTH-1:0] y
);
  bitwise_unit #(.WIDTH(WIDTH)) u_bitwise (.a(a), .b(b), .y(y));
endmodule
