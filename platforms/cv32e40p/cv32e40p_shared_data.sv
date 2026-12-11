/* One outstanding data access. Alternate priority after each accepted request.
 * Slave grants may stall. Responses must arrive after the grant cycle.
 * Slave and masters share reset; no pre-reset transaction may return afterwards.
 */
module cv32e40p_shared_data (
    input  logic clk_i, rst_ni,
    input  logic [1:0] req_i, we_i,
    input  logic [1:0][3:0] be_i,
    input  logic [1:0][31:0] addr_i, wdata_i,
    output logic [1:0] gnt_o, rvalid_o,
    output logic [1:0][31:0] rdata_o,
    output logic req_o, we_o,
    output logic [3:0] be_o,
    output logic [31:0] addr_o, wdata_o,
    input  logic gnt_i, rvalid_i,
    input  logic [31:0] rdata_i
);
    logic pending, owner, priority_q, stalled, stalled_owner, select_core;
    assign select_core = stalled ? stalled_owner : (req_i[1] && (!req_i[0] || priority_q));
    assign req_o = rst_ni && !pending && req_i[select_core];
    assign we_o = we_i[select_core];
    assign be_o = be_i[select_core];
    assign addr_o = addr_i[select_core];
    assign wdata_o = wdata_i[select_core];
    assign gnt_o = (req_o && gnt_i) ? (select_core ? 2'b10 : 2'b01) : 2'b00;
    assign rvalid_o = (rst_ni && pending && rvalid_i) ? (owner ? 2'b10 : 2'b01) : 2'b00;
    assign rdata_o[0] = rvalid_o[0] ? rdata_i : '0;
    assign rdata_o[1] = rvalid_o[1] ? rdata_i : '0;

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            pending <= 1'b0;
            owner <= 1'b0;
            priority_q <= 1'b0;
            stalled <= 1'b0;
            stalled_owner <= 1'b0;
        end else if (pending) begin
            if (rvalid_i)
                pending <= 1'b0;
        end else if (req_o) begin
            if (gnt_i) begin
                pending <= 1'b1;
                owner <= select_core;
                priority_q <= !select_core;
                stalled <= 1'b0;
            end else begin
                stalled <= 1'b1;
                stalled_owner <= select_core;
            end
        end
    end
endmodule
