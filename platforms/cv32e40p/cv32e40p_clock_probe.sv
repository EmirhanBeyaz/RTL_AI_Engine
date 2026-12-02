// Characterization probe, not the complete CV32E40P core.
module cv32e40p_clock_probe #(parameter COREV_CLUSTER=0)(
  input logic clk_ungated_i, rst_n, scan_cg_en_i, fetch_enable_i,
  input logic if_busy_i, ctrl_busy_i, lsu_busy_i, apu_busy_i,
  input logic pulp_clock_en_i, p_elw_start_i, p_elw_finish_i,
  input logic debug_p_elw_no_sleep_i, wake_from_sleep_i,
  input logic [7:0] probe_data_i,
  output logic clk_gated_o, core_sleep_o, fetch_enable_o,
  output logic [7:0] probe_q_o,
  output wire probe_busy_o
);
  cv32e40p_sleep_unit #(.COREV_CLUSTER(COREV_CLUSTER)) sleep_i(
    .clk_ungated_i(clk_ungated_i), .rst_n(rst_n), .scan_cg_en_i(scan_cg_en_i),
    .fetch_enable_i(fetch_enable_i), .if_busy_i(if_busy_i), .ctrl_busy_i(ctrl_busy_i),
    .lsu_busy_i(lsu_busy_i), .apu_busy_i(apu_busy_i), .pulp_clock_en_i(pulp_clock_en_i),
    .p_elw_start_i(p_elw_start_i), .p_elw_finish_i(p_elw_finish_i),
    .debug_p_elw_no_sleep_i(debug_p_elw_no_sleep_i), .wake_from_sleep_i(wake_from_sleep_i),
    .clk_gated_o(clk_gated_o), .core_sleep_o(core_sleep_o), .fetch_enable_o(fetch_enable_o)
  );
  // Passive observation: an extra assertion, never an assumed state equality.
  assign probe_busy_o = sleep_i.core_busy_q;
  always_ff @(posedge clk_gated_o or negedge rst_n)
    if (!rst_n) probe_q_o<=8'b0; else probe_q_o<=probe_data_i;
endmodule
