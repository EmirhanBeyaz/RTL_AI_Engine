// Deliberately invalid verification control: scan cannot independently enable.
// Derived from the local generic model; Copyright 2017 ETH Zurich and
// University of Bologna, Solderpad Hardware License 0.51.
// See third_party/cv32e40p/LICENSE. Not an ASIC/FPGA cell implementation.
module cv32e40p_clock_gate (
    input logic clk_i, en_i, scan_cg_en_i,
    output logic clk_o
);
  logic enable_latched;
  always_latch begin
    if (!clk_i) enable_latched = en_i & scan_cg_en_i;
  end
  assign clk_o = clk_i & enable_latched;
endmodule
