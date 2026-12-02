// Combinational reference. WIDTH is explicitly selected by the experiment.
module mux2 #(parameter WIDTH = 4) (
    input logic [WIDTH-1:0] a, b,
    input logic sel,
    output logic [WIDTH-1:0] y
);
    assign y = sel ? b : a;
endmodule
