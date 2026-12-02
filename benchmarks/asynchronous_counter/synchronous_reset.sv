// Negative timing control: reset misses changes between clock edges.
module enabled_counter #(parameter WIDTH = 4) (
    input logic clk_i,
    input logic rst_ni,
    input logic enable_i,
    output logic [WIDTH-1:0] count_o
);
  always_ff @(posedge clk_i) begin
    if (!rst_ni) count_o <= '0;
    else if (enable_i) count_o <= count_o + WIDTH'(1);
  end
endmodule
