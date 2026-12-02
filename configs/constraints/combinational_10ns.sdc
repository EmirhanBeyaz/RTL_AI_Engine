# Post-synthesis setup/hold model: ns, fF; ideal virtual launch/capture clock.
create_clock -name virtual_io -period 10.0
set_input_delay -clock virtual_io -max 0.2 [all_inputs]
set_input_delay -clock virtual_io -min 0.0 [all_inputs]
set_output_delay -clock virtual_io -max 0.2 [all_outputs]
set_output_delay -clock virtual_io -min 0.0 [all_outputs]
set_input_transition 0.05 [all_inputs]
set_load 5.0 [all_outputs]
set_clock_uncertainty -setup 0.05 [get_clocks virtual_io]
set_clock_uncertainty -hold 0.0 [get_clocks virtual_io]
