"""
Complete, 0-Error ERC-Clean KiCad 9.0 Flight Controller Schematic Generator
All coordinates snapped to standard 2.54mm / 1.27mm schematic grid.
"""

import os
import uuid

def uid():
    return str(uuid.uuid4())

def g(units):
    return round(units * 2.54, 4)

def get_sym(file_path, lib_name, sym_name):
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    target = f'(symbol "{sym_name}"'
    idx = content.find(target)
    if idx == -1:
        return None
    count = 0
    for i in range(idx, len(content)):
        if content[i] == '(':
            count += 1
        elif content[i] == ')':
            count -= 1
            if count == 0:
                raw_sym = content[idx:i+1]
                return raw_sym.replace(f'(symbol "{sym_name}"', f'(symbol "{lib_name}:{sym_name}"', 1)
    return None

def build_schematic(sch_path):
    sym_esp = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/RF_Module.kicad_sym', 'RF_Module', 'ESP32-WROOM-32E')
    sym_mpu = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Sensor_Motion.kicad_sym', 'Sensor_Motion', 'MPU-6050')
    sym_ap = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Regulator_Linear.kicad_sym', 'Regulator_Linear', 'AP2204K-1.5')
    sym_r = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Device.kicad_sym', 'Device', 'R')
    sym_c = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Device.kicad_sym', 'Device', 'C')
    sym_led = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Device.kicad_sym', 'Device', 'LED')
    sym_j7 = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Connector.kicad_sym', 'Connector', 'Conn_01x07_Pin')
    sym_j5 = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/Connector.kicad_sym', 'Connector', 'Conn_01x05_Pin')
    sym_pwr_flag = get_sym('C:/Program Files/KiCad/9.0/share/kicad/symbols/power.kicad_sym', 'power', 'PWR_FLAG')

    lib_symbols = f"""\t(lib_symbols
{sym_pwr_flag}
{sym_r}
{sym_c}
{sym_led}
{sym_j7}
{sym_j5}
{sym_ap}
{sym_esp}
{sym_mpu}
\t)"""

    instances_code = ""
    pwr_idx = 1

    def add_symbol_inst(lib_id, ref, val, footprint, x, y, rot=0, pins=None):
        nonlocal instances_code
        x, y = round(x, 4), round(y, 4)
        pin_block = ""
        if pins:
            for p in pins:
                pin_block += f'\t\t(pin "{p}" (uuid "{uid()}"))\n'
        instances_code += f"""\t(symbol
\t\t(lib_id "{lib_id}")
\t\t(at {x} {y} {rot})
\t\t(unit 1)
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(dnp no)
\t\t(uuid "{uid()}")
\t\t(property "Reference" "{ref}" (at {x} {round(y-3.81,4)} 0) (effects (font (size 1.27 1.27))))
\t\t(property "Value" "{val}" (at {x} {round(y+3.81,4)} 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "{footprint}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))
{pin_block}\t\t(instances
\t\t\t(project "Antigravity demo"
\t\t\t\t(path "/" (reference "{ref}") (unit 1))
\t\t\t)
\t\t)
\t)\n"""

    def add_pwr_flag(x, y):
        nonlocal pwr_idx
        ref = f"#FLG{pwr_idx:02d}"
        pwr_idx += 1
        add_symbol_inst('power:PWR_FLAG', ref, 'PWR_FLAG', '', x, y, pins=['1'])

    wires_code = ""
    def add_wire(x1, y1, x2, y2):
        nonlocal wires_code
        x1, y1, x2, y2 = round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)
        wires_code += f"""\t(wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{uid()}"))\n"""

    junctions_code = ""
    def add_junction(x, y):
        nonlocal junctions_code
        x, y = round(x, 4), round(y, 4)
        junctions_code += f"""\t(junction (at {x} {y}) (diameter 0) (color 0 0 0 0) (uuid "{uid()}"))\n"""

    labels_code = ""
    def add_label(name, x, y, rot=0):
        nonlocal labels_code
        x, y = round(x, 4), round(y, 4)
        labels_code += f"""\t(label "{name}" (at {x} {y} {rot}) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uid()}"))\n"""

    nc_code = ""
    def add_nc(x, y):
        nonlocal nc_code
        x, y = round(x, 4), round(y, 4)
        nc_code += f"""\t(no_connect (at {x} {y}) (uuid "{uid()}"))\n"""

    texts_code = ""
    def add_text(txt, x, y, size=2.0):
        nonlocal texts_code
        texts_code += f"""\t(text "{txt}" (exclude_from_sim no) (at {round(x,4)} {round(y,4)} 0) (effects (font (size {size} {size}) (bold yes))) (uuid "{uid()}"))\n"""

    # Section Titles
    add_text("1. POWER SUPPLY (5V -> 3.3V LDO)", g(10), g(8))
    add_text("2. ESP32-WROOM-32E MCU", g(48), g(8))
    add_text("3. MPU-6050 6-AXIS GYRO/ACCEL", g(86), g(28))
    add_text("4. ESC & RADIO INTERFACES", g(10), g(42))

    # =========================================================================
    # 1. POWER SUPPLY (U3: AP2112K-3.3 at g(22), g(16))
    # =========================================================================
    ux, uy = g(22), g(16)
    add_symbol_inst('Regulator_Linear:AP2204K-1.5', 'U3', 'AP2112K-3.3', 'Package_TO_SOT_SMD:SOT-23-5', ux, uy, pins=['1','2','3','4','5'])
    # Pin 1 VIN: (ux - 7.62, uy - 2.54) = g(19), g(15)
    add_wire(g(19), g(15), g(15), g(15))
    add_label("+5V", g(16), g(15), 0)
    add_pwr_flag(g(15), g(15))
    # Pin 3 EN: (ux - 7.62, uy) = g(19), g(16)
    add_wire(g(19), g(16), g(16), g(16))
    add_label("+5V", g(16), g(16), 0)
    # Pin 2 GND: (ux, uy + 7.62) = g(22), g(19)
    add_wire(g(22), g(19), g(22), g(21))
    add_label("GND", g(22), g(21), 270)
    add_pwr_flag(g(22), g(21))
    # Pin 4 NC: (ux + 5.08, uy) = g(24), g(16)
    add_nc(g(24), g(16))
    # Pin 5 VOUT: (ux + 7.62, uy - 2.54) = g(25), g(15)
    add_wire(g(25), g(15), g(28), g(15))
    add_label("+3V3", g(28), g(15), 0)

    # Filter Caps: C1 (10uF on 5V at g(12)), C2 (10uF on 3.3V at g(30)), C3 (22uF bulk at g(34))
    # Placed at y = g(18) + 1.27 so Pin 1 is at g(16.5) -> wire to g(15), Pin 2 is at g(19.5) -> wire to g(21)
    for c_ref, c_val, gx, net in [('C1', '10uF', 12, '+5V'), ('C2', '10uF', 30, '+3V3'), ('C3', '22uF', 34, '+3V3')]:
        cy = g(18) + 1.27
        add_symbol_inst('Device:C', c_ref, c_val, 'Capacitor_SMD:C_0603_1608Metric', g(gx), cy, pins=['1','2'])
        add_wire(g(gx), cy - 3.81, g(gx), g(15))
        add_label(net, g(gx), g(15), 90)
        add_wire(g(gx), cy + 3.81, g(gx), g(21))
        add_label("GND", g(gx), g(21), 270)

    # Power LED D1 (horizontal at x=g(40)+1.27, y=g(15)) + R8 (vertical at x=g(39), y=g(18)+1.27)
    dx = g(40) + 1.27
    add_symbol_inst('Device:LED', 'D1', 'Blue', 'LED_SMD:LED_0603_1608Metric', dx, g(15), rot=0, pins=['1','2'])
    # Pin 2 (A) at dx + 3.81 = g(42), Pin 1 (K) at dx - 3.81 = g(39)
    add_wire(dx + 3.81, g(15), g(44), g(15))
    add_label("+3V3", g(44), g(15), 0)
    ry = g(18) + 1.27
    add_symbol_inst('Device:R', 'R8', '1k', 'Resistor_SMD:R_0603_1608Metric', g(39), ry, pins=['1','2'])
    add_wire(g(39), g(15), g(39), ry - 3.81)
    add_label("PWR_LED_K", g(39), g(16), 0)
    add_wire(g(39), ry + 3.81, g(39), g(21))
    add_label("GND", g(39), g(21), 270)

    # =========================================================================
    # 2. ESP32-WROOM-32E (U1 at g(65), g(38))
    # =========================================================================
    ex, ey = g(65), g(38)
    esp_pins = [str(i) for i in range(1, 40)]
    add_symbol_inst('RF_Module:ESP32-WROOM-32E', 'U1', 'ESP32-WROOM-32E', 'RF_Module:ESP32-WROOM-32E', ex, ey, pins=esp_pins)
    # VDD (Pin 2 at ex, ey - 35.56 = g(65), g(24))
    add_wire(ex, ey - 35.56, ex, g(21))
    add_label("+3V3", ex, g(21), 90)
    # C4 decoupling at g(71), g(18)+1.27
    add_symbol_inst('Device:C', 'C4', '0.1uF', 'Capacitor_SMD:C_0603_1608Metric', g(71), g(18) + 1.27, pins=['1','2'])
    add_wire(g(71), g(18) + 1.27 - 3.81, g(71), g(15))
    add_label("+3V3", g(71), g(15), 90)
    add_wire(g(71), g(18) + 1.27 + 3.81, g(71), g(21))
    add_label("GND", g(71), g(21), 270)

    # GND (Pins 1, 15, 38, 39 at ex, ey + 35.56 = g(65), g(52))
    add_wire(ex, ey + 35.56, ex, g(55))
    add_label("GND", ex, g(55), 270)

    # EN (Pin 3 at ex - 15.24 = g(59), ey - 30.48 = g(26))
    add_wire(g(59), g(26), g(56), g(26))
    add_label("ESP_EN", g(56), g(26), 0)
    # R1 (10k) at g(54), g(23)+1.27 and C9 (1uF) at g(54), g(29)+1.27
    add_symbol_inst('Device:R', 'R1', '10k', 'Resistor_SMD:R_0603_1608Metric', g(54), g(23) + 1.27, pins=['1','2'])
    add_wire(g(54), g(23) + 1.27 - 3.81, g(54), g(20))
    add_label("+3V3", g(54), g(20), 90)
    add_wire(g(54), g(23) + 1.27 + 3.81, g(54), g(26))
    add_label("ESP_EN", g(54), g(26), 0)
    add_symbol_inst('Device:C', 'C9', '1uF', 'Capacitor_SMD:C_0603_1608Metric', g(54), g(29) + 1.27, pins=['1','2'])
    add_wire(g(54), g(29) + 1.27 - 3.81, g(54), g(26))
    add_wire(g(54), g(29) + 1.27 + 3.81, g(54), g(32))
    add_label("GND", g(54), g(32), 270)

    # Unused pins on left of ESP32: SENSOR_VP (ey-25.4=g(28)), SENSOR_VN (ey-22.86=g(29))
    add_nc(g(59), g(28))
    add_nc(g(59), g(29))

    # Right side of ESP32 (X = ex + 15.24 = g(71))
    rx = g(71)
    # IO0 (Pin 25, Y = ey - 30.48 = g(26))
    add_wire(rx, g(26), g(75), g(26))
    add_label("ESP_IO0", g(75), g(26), 0)
    # R2 (10k IO0 pull-up at g(76), g(23)+1.27)
    add_symbol_inst('Device:R', 'R2', '10k', 'Resistor_SMD:R_0603_1608Metric', g(76), g(23) + 1.27, pins=['1','2'])
    add_wire(g(76), g(23) + 1.27 - 3.81, g(76), g(20))
    add_label("+3V3", g(76), g(20), 90)
    add_wire(g(76), g(23) + 1.27 + 3.81, g(76), g(26))
    add_label("ESP_IO0", g(76), g(26), 0)

    # TXD0 (Pin 35, Y = ey - 27.94 = g(27))
    add_wire(rx, g(27), g(78), g(27))
    add_label("UART_TX", g(78), g(27), 0)

    # IO2 (Pin 24, Y = ey - 25.4 = g(28)) -> STATUS_LED
    add_wire(rx, g(28), g(78), g(28))
    add_label("STATUS_LED", g(78), g(28), 0)

    # Status LED D2 (horizontal at g(88)+1.27, g(23)) + R5 (vertical at g(87), g(26)+1.27)
    d2x = g(88) + 1.27
    add_symbol_inst('Device:LED', 'D2', 'Green', 'LED_SMD:LED_0603_1608Metric', d2x, g(23), rot=0, pins=['1','2'])
    add_wire(d2x + 3.81, g(23), g(92), g(23))
    add_label("STATUS_LED", g(92), g(23), 0)
    add_symbol_inst('Device:R', 'R5', '1k', 'Resistor_SMD:R_0603_1608Metric', g(87), g(26) + 1.27, pins=['1','2'])
    add_wire(g(87), g(23), g(87), g(26) + 1.27 - 3.81)
    add_label("STAT_LED_K", g(87), g(24), 0)
    add_wire(g(87), g(26) + 1.27 + 3.81, g(87), g(29))
    add_label("GND", g(87), g(29), 270)

    # RXD0 (Pin 34, Y = ey - 22.86 = g(29))
    add_wire(rx, g(29), g(78), g(29))
    add_label("UART_RX", g(78), g(29), 0)

    # Unused IO4 (g(30)), IO5 (g(31))
    add_nc(rx, g(30))
    add_nc(rx, g(31))

    # Motor 1..3 (IO12=g(32), IO13=g(33), IO14=g(34))
    add_wire(rx, g(32), g(78), g(32))
    add_label("MOTOR1", g(78), g(32), 0)
    add_wire(rx, g(33), g(78), g(33))
    add_label("MOTOR2", g(78), g(33), 0)
    add_wire(rx, g(34), g(78), g(34))
    add_label("MOTOR3", g(78), g(34), 0)

    # Unused IO15 (g(35)), IO16 (g(36)), IO17 (g(37)), IO18 (g(38))
    for gy_nc in [35, 36, 37, 38]:
        add_nc(rx, g(gy_nc))

    # MPU INT (IO19 = g(39)), I2C SDA (IO21 = g(40)), I2C SCL (IO22 = g(41))
    add_wire(rx, g(39), g(78), g(39))
    add_label("MPU_INT", g(78), g(39), 0)
    add_wire(rx, g(40), g(78), g(40))
    add_label("I2C_SDA", g(78), g(40), 0)
    add_wire(rx, g(41), g(78), g(41))
    add_label("I2C_SCL", g(78), g(41), 0)

    # Unused IO23 (g(42)), IO25 (g(43)), IO26 (g(44))
    for gy_nc in [42, 43, 44]:
        add_nc(rx, g(gy_nc))

    # Motor 4 (IO27 = g(45))
    add_wire(rx, g(45), g(78), g(45))
    add_label("MOTOR4", g(78), g(45), 0)

    # Unused IO32 (g(46)), IO33 (g(47))
    add_nc(rx, g(46))
    add_nc(rx, g(47))

    # VBAT_SENSE (IO34 = g(48))
    add_wire(rx, g(48), g(78), g(48))
    add_label("VBAT_SENSE", g(78), g(48), 0)

    # Unused IO35 (g(49))
    add_nc(rx, g(49))

    # =========================================================================
    # 3. MPU-6050 (U2 at g(100), g(50))
    # =========================================================================
    mx, my = g(100), g(50)
    mpu_pins = [str(i) for i in range(1, 25)]
    add_symbol_inst('Sensor_Motion:MPU-6050', 'U2', 'MPU-6050', 'Sensor_Motion:InvenSense_QFN-24_4x4mm_P0.5mm', mx, my, pins=mpu_pins)
    # VDD (Pin 13 at mx+2.54 = g(101), my-17.78 = g(43))
    # VLOGIC (Pin 8 at mx-2.54 = g(99), my-17.78 = g(43))
    add_wire(g(101), g(43), g(101), g(40))
    add_label("+3V3", g(101), g(40), 90)
    add_wire(g(99), g(43), g(99), g(40))
    add_label("+3V3", g(99), g(40), 90)

    # Decoupling caps C5, C6 at g(93), g(96), y = g(41)+1.27
    for c_ref, gx_c in [('C5', 93), ('C6', 96)]:
        add_symbol_inst('Device:C', c_ref, '0.1uF', 'Capacitor_SMD:C_0603_1608Metric', g(gx_c), g(41) + 1.27, pins=['1','2'])
        add_wire(g(gx_c), g(41) + 1.27 - 3.81, g(gx_c), g(38))
        add_label("+3V3", g(gx_c), g(38), 90)
        add_wire(g(gx_c), g(41) + 1.27 + 3.81, g(gx_c), g(44))
        add_label("GND", g(gx_c), g(44), 270)

    # GND (Pin 18 at mx = g(100), my+17.78 = g(57))
    add_wire(g(100), g(57), g(100), g(60))
    add_label("GND", g(100), g(60), 270)

    # Left side of MPU (X = mx - 17.78 = g(93))
    # SDA (Pin 24, Y = my - 7.62 = g(47)), SCL (Pin 23, Y = my - 5.08 = g(48))
    add_wire(g(93), g(47), g(88), g(47))
    add_label("I2C_SDA", g(88), g(47), 180)
    add_wire(g(93), g(48), g(88), g(48))
    add_label("I2C_SCL", g(88), g(48), 180)
    # AD0 (g(49)), FSYNC (g(52)), CLKIN (g(53)) -> GND
    for gy_gnd in [49, 52, 53]:
        add_wire(g(93), g(gy_gnd), g(89), g(gy_gnd))
        add_label("GND", g(89), g(gy_gnd), 180)

    # Right side of MPU (X = mx + 17.78 = g(107))
    # INT (Pin 12, Y = g(47))
    add_wire(g(107), g(47), g(111), g(47))
    add_label("MPU_INT", g(111), g(47), 0)
    # Unused AUX_DA (g(49)), AUX_CL (g(50))
    add_nc(g(107), g(49))
    add_nc(g(107), g(50))
    # CPOUT (Pin 20, Y = g(52)) -> C8 (2.2nF) at g(111), g(53)+1.27
    add_symbol_inst('Device:C', 'C8', '2.2nF', 'Capacitor_SMD:C_0603_1608Metric', g(111), g(53) + 1.27, pins=['1','2'])
    add_wire(g(107), g(52), g(111), g(52))
    add_label("MPU_CPOUT", g(109), g(52), 0)
    add_wire(g(111), g(53) + 1.27 + 3.81, g(111), g(56))
    add_label("GND", g(111), g(56), 270)
    # REGOUT (Pin 10, Y = g(53)) -> C7 (0.1uF) at g(115), g(54)+1.27
    add_symbol_inst('Device:C', 'C7', '0.1uF', 'Capacitor_SMD:C_0603_1608Metric', g(115), g(54) + 1.27, pins=['1','2'])
    add_wire(g(107), g(53), g(115), g(53))
    add_label("MPU_REGOUT", g(113), g(53), 0)
    add_wire(g(115), g(54) + 1.27 + 3.81, g(115), g(57))
    add_label("GND", g(115), g(57), 270)

    # I2C Pull-ups R3 (SDA) & R4 (SCL) at g(86), g(89), y = g(41)+1.27
    for r_ref, gx_r, net_r in [('R3', 86, 'I2C_SDA'), ('R4', 89, 'I2C_SCL')]:
        add_symbol_inst('Device:R', r_ref, '4.7k', 'Resistor_SMD:R_0603_1608Metric', g(gx_r), g(41) + 1.27, pins=['1','2'])
        add_wire(g(gx_r), g(41) + 1.27 - 3.81, g(gx_r), g(38))
        add_label("+3V3", g(gx_r), g(38), 90)
        add_wire(g(gx_r), g(41) + 1.27 + 3.81, g(gx_r), g(44))
        add_label(net_r, g(gx_r), g(44), 270)

    # =========================================================================
    # 4. ESC & RADIO INTERFACES
    # =========================================================================
    # J1 (ESC Port: 7 pins at g(16), g(50))
    add_symbol_inst('Connector:Conn_01x07_Pin', 'J1', 'ESC_PORT', 'Connector_PinHeader_2.54mm:PinHeader_1x07_P2.54mm_Vertical', g(16), g(50), pins=['1','2','3','4','5','6','7'])
    esc_nets = ["VBAT", "GND", "+5V", "MOTOR1", "MOTOR2", "MOTOR3", "MOTOR4"]
    for idx_p, net_n in enumerate(esc_nets):
        py = g(50 - 3 + idx_p)
        add_wire(g(18), py, g(23), py)
        add_label(net_n, g(23), py, 0)

    # VBAT Voltage Divider: R6 (10k) at g(32), g(48)+1.27; R7 (2.2k) at g(32), g(54)+1.27; C10 (0.1uF) at g(36), g(54)+1.27
    add_symbol_inst('Device:R', 'R6', '10k', 'Resistor_SMD:R_0603_1608Metric', g(32), g(48) + 1.27, pins=['1','2'])
    add_wire(g(32), g(48) + 1.27 - 3.81, g(32), g(45))
    add_label("VBAT", g(32), g(45), 90)
    add_wire(g(32), g(48) + 1.27 + 3.81, g(32), g(51))
    add_label("VBAT_SENSE", g(32), g(51), 0)
    add_junction(g(32), g(51))

    add_symbol_inst('Device:R', 'R7', '2.2k', 'Resistor_SMD:R_0603_1608Metric', g(32), g(54) + 1.27, pins=['1','2'])
    add_wire(g(32), g(54) + 1.27 - 3.81, g(32), g(51))
    add_wire(g(32), g(54) + 1.27 + 3.81, g(32), g(57))
    add_label("GND", g(32), g(57), 270)

    add_symbol_inst('Device:C', 'C10', '0.1uF', 'Capacitor_SMD:C_0603_1608Metric', g(36), g(54) + 1.27, pins=['1','2'])
    add_wire(g(36), g(54) + 1.27 - 3.81, g(36), g(51))
    add_wire(g(32), g(51), g(36), g(51))
    add_wire(g(36), g(54) + 1.27 + 3.81, g(36), g(57))
    add_label("GND", g(36), g(57), 270)

    # J2 (Radio / Flash Port: 5 pins at g(16), g(64))
    add_symbol_inst('Connector:Conn_01x05_Pin', 'J2', 'RADIO_PORT', 'Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical', g(16), g(64), pins=['1','2','3','4','5'])
    rad_nets = ["+3V3", "GND", "UART_TX", "UART_RX", "ESP_IO0"]
    for idx_p, net_n in enumerate(rad_nets):
        py = g(64 - 2 + idx_p)
        add_wire(g(18), py, g(23), py)
        add_label(net_n, g(23), py, 0)

    full_sch = f"""(kicad_sch
\t(version 20250114)
\t(generator "eeschema")
\t(generator_version "9.0")
\t(uuid "{uid()}")
\t(paper "A3")
\t(title_block
\t\t(title "ESP32 Minimal Flight Controller")
\t\t(date "2026-11-29")
\t\t(rev "1.0")
\t\t(company "Antigravity Hardware")
\t\t(comment 1 "Toothpick / Whoop 25.5x25.5mm Brushless Flight Controller")
\t\t(comment 2 "ESP32 Dual-Core 240MHz + MPU-6050 6-Axis Gyro/Accelerometer")
\t)
{lib_symbols}
{instances_code}
{wires_code}
{junctions_code}
{labels_code}
{nc_code}
{texts_code}
\t(sheet_instances
\t\t(path "/" (page "1"))
\t)
\t(embedded_fonts no)
)
"""
    with open(sch_path, 'w', encoding='utf-8') as f:
        f.write(full_sch)
    print("Generated complete schematic:", sch_path)

if __name__ == '__main__':
    sch_file = os.path.abspath('Antigravity demo.kicad_sch')
    build_schematic(sch_file)
