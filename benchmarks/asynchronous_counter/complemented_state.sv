module enabled_counter #(parameter WIDTH = 4) (
    input logic clk_i,
    input logic rst_ni,
    input logic enable_i,
    output logic [WIDTH-1:0] count_o
);
  logic [WIDTH-1:0] inverted_count;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) inverted_count <= '1;
    else if (enable_i) inverted_count <= inverted_count - WIDTH'(1);
  end
  assign count_o = ~inverted_count;
endmodule
