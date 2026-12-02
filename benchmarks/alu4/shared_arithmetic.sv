// Candidate: share an arithmetic datapath between addition/subtraction.
// Not assumed to reduce synthesis area before measurement.
module alu4(input logic [3:0] a, b, input logic [2:0] op,
            output logic [3:0] y);
  logic subtract;
  logic [3:0] b_eff;
  logic [3:0] arith;
  assign subtract = (op == 3'd1);
  assign b_eff = b ^ {4{subtract}};
  assign arith = a + b_eff + {3'b000, subtract};
  always_comb begin
    case (op)
      3'd0, 3'd1: y = arith;
      3'd2: y = a & b;
      3'd3: y = a | b;
      3'd4: y = a ^ b;
      3'd5: y = a << b[1:0];
      3'd6: y = a >> b[1:0];
      default: y = 4'b0000;
    endcase
  end
endmodule
