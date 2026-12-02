// Equivalent bit-mask form; no synthesis improvement is assumed.
module mux2 #(parameter WIDTH = 4) (
    input logic [WIDTH-1:0] a, b,
    input logic sel,
    output logic [WIDTH-1:0] y
);
    assign y = (a & {WIDTH{~sel}}) | (b & {WIDTH{sel}});
endmodule
