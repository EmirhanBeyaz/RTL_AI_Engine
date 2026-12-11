module compare_lane #(
    parameter integer WIDTH = 8,
    parameter bit FLIP = 0
) (
    input logic signed [WIDTH-1:0] data_i,
    input logic [WIDTH-1:0] rhs_i,
    input logic select_i,
    output logic [WIDTH-1:0] data_o,
    output logic zero_o,
    output logic negative_o
);
    `include "compare_mode.svh"
    assign zero_o = (data_i == ZERO);
    assign negative_o = (data_i < ZERO);
    `ifdef ENABLE_EC13_MUX
        logic effective_select;
        logic [WIDTH-1:0] unsigned_data;
        assign effective_select = select_i ^ FLIP;
        assign unsigned_data = data_i;
        assign data_o = effective_select ? unsigned_data : rhs_i;
    `else
        assign data_o = data_i;
    `endif
endmodule
