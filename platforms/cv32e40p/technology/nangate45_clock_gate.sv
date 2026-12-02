// Technology adapter. Cell semantics are supplied by the pinned Liberty table.
module cv32e40p_clock_gate(input logic clk_i, en_i, scan_cg_en_i, output logic clk_o);
  CLKGATETST_X1 icg(.CK(clk_i), .E(en_i), .SE(scan_cg_en_i), .GCK(clk_o));
endmodule
