// Deliberately wrong: inputs are selected in reverse order.
module mux2 #(parameter WIDTH = 4) (
    input logic [WIDTH-1:0] a, b,
    input logic sel,
    output logic [WIDTH-1:0] y
);
    assign y = sel ? a : b;
endmodule
