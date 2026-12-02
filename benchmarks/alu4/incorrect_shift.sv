// Deliberately incorrect: shift-left uses b[2:1] rather than b[1:0].
// It MUST NOT be accepted as an equivalent candidate.
module alu4(input logic [3:0] a, b, input logic [2:0] op,
            output logic [3:0] y);
  always_comb begin
    case (op)
      3'd0: y = a + b;
      3'd1: y = a - b;
      3'd2: y = a & b;
      3'd3: y = a | b;
      3'd4: y = a ^ b;
      3'd5: y = a << b[2:1]; // BUG
      3'd6: y = a >> b[1:0];
      default: y = 4'b0000;
    endcase
  end
endmodule
