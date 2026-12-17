"""
Dual-channel 230 VAC relay driver — SKiDL circuit (source of truth).

LV (J1 screw 4-pin): GND, +5V, SIGN1, SIGN2  (STM32 GPIO level)
HV (J2 screw 6-pin): COM1, NC1, NO1, COM2, NC2, NO2

Per channel: SIGNn → 1k → PN2222A base; emitter→GND; collector→coil A2;
coil A1→+5V; 1N4007 flyback (K→+5V, A→coil). Relays: Omron G2RL-1-E (16 A / 250 VAC).

Power target: ~3 kW @ 230 V ≈ 13 A → 16 A class contacts + thick HV copper.
"""

from __future__ import annotations

import os
from pathlib import Path

# Must be set before importing skidl so library search works.
KICAD = Path(r"C:\Program Files\KiCad\10.0")
os.environ["KICAD10_SYMBOL_DIR"] = str(KICAD / "share" / "kicad" / "symbols")
os.environ["KICAD_SYMBOL_DIR"] = os.environ["KICAD10_SYMBOL_DIR"]

from skidl import (  # noqa: E402
    ERC,
    KICAD10,
    Net,
    Part,
    generate_netlist,
    generate_schematic,
    generate_xml,
    lib_search_paths,
)
from skidl.pin import pin_drives  # noqa: E402

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
FP = {
    "J1": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal",
    "J2": "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-6-5.08_1x06_P5.08mm_Horizontal",
    "R": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    "Q": "Package_TO_SOT_THT:TO-92",
    "D": "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal",
    "K": "Relay_THT:Relay_SPDT_Omron_G2RL-1-E",
}


def build_circuit():
    lib_search_paths[KICAD10].append(str(KICAD / "share" / "kicad" / "symbols"))

    gnd = Net("GND")
    vcc = Net("VCC")  # +5 V
    sign1, sign2 = Net("SIGN1"), Net("SIGN2")
    base1, base2 = Net("BASE1"), Net("BASE2")
    coil1, coil2 = Net("COIL1"), Net("COIL2")
    com1, nc1, no1 = Net("COM1"), Net("NC1"), Net("NO1")
    com2, nc2, no2 = Net("COM2"), Net("NC2"), Net("NO2")

    gnd.drive = pin_drives.POWER
    vcc.drive = pin_drives.POWER

    # ---- LV screw terminal: 1=GND, 2=+5V, 3=SIGN1, 4=SIGN2 ----
    j1 = Part(
        "Connector",
        "Screw_Terminal_01x04",
        footprint=FP["J1"],
        ref="J1",
        value="LV_CTRL",
    )
    gnd += j1[1]
    vcc += j1[2]
    sign1 += j1[3]
    sign2 += j1[4]

    # ---- HV screw terminal: COM/NC/NO × 2 ----
    j2 = Part(
        "Connector",
        "Screw_Terminal_01x06",
        footprint=FP["J2"],
        ref="J2",
        value="HV_230VAC",
    )
    com1 += j2[1]
    nc1 += j2[2]
    no1 += j2[3]
    com2 += j2[4]
    nc2 += j2[5]
    no2 += j2[6]

    def channel(
        n: int,
        sign: Net,
        base: Net,
        coil: Net,
        com: Net,
        nc: Net,
        no: Net,
        gnd_net: Net,
        vcc_net: Net,
    ):
        r = Part("Device", "R", footprint=FP["R"], ref=f"R{n}", value="1k")
        q = Part(
            "Transistor_BJT",
            "PN2222A",
            footprint=FP["Q"],
            ref=f"Q{n}",
            value="PN2222A",
        )
        # Device:D pin1=K (cathode), pin2=A (anode)
        d = Part("Device", "D", footprint=FP["D"], ref=f"D{n}", value="1N4007")
        k = Part(
            "Relay",
            "G2RL-1-E",
            footprint=FP["K"],
            ref=f"K{n}",
            value="G2RL-14-DC5",
        )

        # SIG → R → base
        sign += r[1]
        base += r[2], q["B"]
        # NPN low-side switch
        gnd_net += q["E"]
        coil += q["C"], d[2], k["A2"]  # anode + coil-
        vcc_net += d[1], k["A1"]  # cathode + coil+
        # Contacts (EN50005): 11=COM, 12=NC, 14=NO
        com += k["11"]
        nc += k["12"]
        no += k["14"]

    channel(1, sign1, base1, coil1, com1, nc1, no1, gnd, vcc)
    channel(2, sign2, base2, coil2, com2, nc2, no2, gnd, vcc)

    # Schematic-only. KiCad treats GND/VCC symbols as power inputs, so each
    # rail needs one power-output flag or ERC reports the rail as undriven.
    for ref, net in (("PF1", gnd), ("PF2", vcc)):
        flag = Part("power", "PWR_FLAG", ref=ref, footprint=":")
        net += flag[1]

    return {
        "nets": {
            "GND": gnd,
            "VCC": vcc,
            "SIGN1": sign1,
            "SIGN2": sign2,
            "BASE1": base1,
            "BASE2": base2,
            "COIL1": coil1,
            "COIL2": coil2,
            "COM1": com1,
            "NC1": nc1,
            "NO1": no1,
            "COM2": com2,
            "NC2": nc2,
            "NO2": no2,
        }
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    build_circuit()
    print("Running ERC…")
    ERC()
    net_path = OUT / "relay_dual.net"
    xml_path = OUT / "relay_dual.xml"
    generate_netlist(file_=str(net_path), tool=KICAD10)
    generate_xml(file_=str(xml_path))
    print(f"Netlist: {net_path}")
    print(f"XML:     {xml_path}")
    print("Generating schematic…")
    generate_schematic(
        filepath=str(OUT),
        top_name="relay_dual",
        title="Dual Relay 230 VAC Driver",
        tool=KICAD10,
        seed=1,
        tries=8,
        flatness=1,
    )
    print(f"Schematic: {OUT / 'relay_dual.kicad_sch'}")


if __name__ == "__main__":
    main()
