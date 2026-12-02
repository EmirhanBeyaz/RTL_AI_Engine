// Reference: 4-bit combinational ALU, op 0 add, 1 sub, 2 AND, 3 OR,
// 4 XOR, 5 shift-left, 6 logical-right-shift, 7 zero. All arithmetic wraps to 4 bits.
module alu4(input logic [3:0] a, b, input logic [2:0] op,
            output logic [3:0] y);
  always_comb begin
    case (op)
      3'd0: y = a + b;
      3'd1: y = a - b;
      3'd2: y = a & b;
      3'd3: y = a | b;
      3'd4: y = a ^ b;
      3'd5: y = a << b[1:0];
      3'd6: y = a >> b[1:0];
      default: y = 4'b0000;
    endcase
  end
endmodule
