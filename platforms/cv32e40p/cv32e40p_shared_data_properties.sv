module arbiter_properties (
    input logic clk_i, rst_ni,
    input logic [1:0] req, we,
    input logic [1:0][3:0] be,
    input logic [1:0][31:0] addr, wdata,
    input logic grant, response,
    input logic [31:0] slave_rdata
);
    logic [1:0] gnt, valid;
    logic [1:0][31:0] data;
    logic request, write;
    logic [3:0] mask;
    logic [31:0] address, payload;
    cv32e40p_shared_data dut (
        .clk_i(clk_i), .rst_ni(rst_ni),
        .req_i(req), .we_i(we), .be_i(be), .addr_i(addr), .wdata_i(wdata),
        .gnt_o(gnt), .rvalid_o(valid), .rdata_o(data),
        .req_o(request), .we_o(write), .be_o(mask), .addr_o(address), .wdata_o(payload),
        .gnt_i(grant), .rvalid_i(response), .rdata_i(slave_rdata)
    );

    logic sampled, pending, accepted_core, preferred_core, selected_stalled, held_core;
    initial sampled = 0;
    always @(posedge clk_i) begin
        sampled <= 1;
        if (!sampled)
            assume (!rst_ni);
        if (!rst_ni) begin
            pending <= 0;
            accepted_core <= 0;
            preferred_core <= 0;
            selected_stalled <= 0;
            held_core <= 0;
            assert (!request && !gnt && !valid);
        end else if (sampled) begin
            assume (!response || pending);
            assert (dut.pending == pending);
            assert (dut.owner == accepted_core);
            assert (dut.priority_q == preferred_core);
            assert (dut.stalled == selected_stalled);
            if (selected_stalled) begin
                assert (dut.stalled_owner == held_core);
                assert (!pending && req[held_core]);
            end
            for (int i = 0; i < 2; i++) begin
                if ($past(rst_ni && req[i] && !gnt[i]))
                    assume (req[i] && {we[i],be[i],addr[i],wdata[i]} ==
                            $past({we[i],be[i],addr[i],wdata[i]}));
            end
            assert (gnt != 2'b11 && valid != 2'b11);
            assert (request == (!pending && |req));
            assert ((|gnt) == (request && grant));
            assert ((|valid) == (pending && response));
            if (request) begin
                if (selected_stalled) begin
                    assert ({write,mask,address,payload} == {we[held_core],be[held_core],addr[held_core],wdata[held_core]});
                    if (grant)
                        assert (gnt[held_core]);
                end else if (&req) begin
                    assert ({write,mask,address,payload} ==
                            {we[preferred_core],be[preferred_core],addr[preferred_core],wdata[preferred_core]});
                    if (grant)
                        assert (gnt[preferred_core]);
                end else begin
                    assert ({write,mask,address,payload} == (req[1] ? {we[1],be[1],addr[1],wdata[1]} :
                                                                    {we[0],be[0],addr[0],wdata[0]}));
                    if (grant)
                        assert (gnt == req);
                end
                if (!grant && !selected_stalled) begin
                    selected_stalled <= 1;
                    held_core <= (&req) ? preferred_core : req[1];
                end
            end
            if (|gnt) begin
                pending <= 1;
                accepted_core <= gnt[1];
                preferred_core <= gnt[0];
                selected_stalled <= 0;
            end
            if (response) begin
                assert (valid[accepted_core] && data[accepted_core] == slave_rdata);
                assert (data[!accepted_core] == 0);
                pending <= 0;
            end
            cover (&req && gnt[0]);
            cover (&req && gnt[1]);
            cover (response && valid[0]);
            cover (response && valid[1]);
            cover (selected_stalled && request && grant);
        end
    end
endmodule
