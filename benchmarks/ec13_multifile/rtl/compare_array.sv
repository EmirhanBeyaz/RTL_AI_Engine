module compare_array #(
    parameter integer WIDTH = 8
) (
    input logic [WIDTH-1:0] data_i, rhs_i,
    input logic select_i,
    output logic [2*WIDTH-1:0] data_o,
    output logic [1:0] zero_o, negative_o
);
    for (genvar lane = 0; lane < 2; lane++) begin : lanes
        compare_lane #(.WIDTH(WIDTH), .FLIP(lane == 1)) u_lane (
            .data_i(data_i), .rhs_i(rhs_i >> lane), .select_i(select_i),
            .data_o(data_o[lane*WIDTH +: WIDTH]), .zero_o(zero_o[lane]),
            .negative_o(negative_o[lane])
        );
    end
endmodule
