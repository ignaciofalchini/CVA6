read_xdc /home/nachofalchi/Documents/ChatGPT/Tesis/Automatizacion-FPU-100MHz/campana_caches_100MHz_20261113/source/.automation_external/synth_100mhz.xdc
set clk [get_clocks -quiet clk_pl_0]
if {[llength $clk] != 1 || abs([get_property PERIOD $clk] - 10.0) > 0.00001} { error {Reloj de sintesis incorrecto} }
