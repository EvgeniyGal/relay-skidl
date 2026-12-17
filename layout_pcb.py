"""
PCB layout for dual G2RL-1-E relay driver (pcbnew / KiCad 10).

- LV left / HV right separation
- HV contact traces 4.0 mm (~13 A @ 1 oz external)
- Full GND copper pour F+B
- 4× M3 mounting holes on GND
- Rounded board outline (polygonal arcs)
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

KICAD = Path(r"C:\Program Files\KiCad\10.0")
sys.path.insert(0, str(KICAD / "lib" / "python3" / "dist-packages"))

import pcbnew  # noqa: E402

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
PCB_PATH = OUT / "relay_dual.kicad_pcb"
PRO_PATH = OUT / "relay_dual.kicad_pro"
FP_DIR = KICAD / "share" / "kicad" / "footprints"

W, H = 150.0, 95.0
CORNER_R = 3.5
M3_INSET = 8.0

W_SIG = 0.40
W_PWR = 0.80
W_HV = 3.50  # ~13 A with 1 oz + short runs; keep lane spacing ≥ 6 mm
CLR_ZONE = 1.20
EDGE_CLR = 0.50


def from_mm(mm: float) -> int:
    return int(pcbnew.FromMM(mm))


def ensure_net(board, name: str):
    nets = board.GetNetInfo()
    n = nets.GetNetItem(name)
    if n is not None:
        return n
    n = pcbnew.NETINFO_ITEM(board, name)
    board.Add(n)
    return n


def load_fp(lib: str, name: str):
    path = str(FP_DIR / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise RuntimeError(f"Footprint not found: {lib}:{name}")
    return fp


def place_fp(board, lib, name, ref, x, y, rot_deg=0):
    fp = load_fp(lib, name)
    fp.SetReference(ref)
    fp.SetPosition(pcbnew.VECTOR2I(from_mm(x), from_mm(y)))
    fp.SetOrientation(pcbnew.EDA_ANGLE(rot_deg, pcbnew.DEGREES_T))
    board.Add(fp)
    return fp


# The G2RL-1-E footprint asks for Relay_SPDT_Omron_G2RL-1-E.step, which KiCad
# does not ship. Relay_DPDT_Omron_G2RL.step is the same housing and the same
# 8-hole grid, drawn with its long axis along X. KiCad's positive Z rotation
# of a 3D model is clockwise in footprint coordinates, so -90° plus a 7.5 mm
# X offset puts each pin on a hole.
RELAY_MODEL = "${KICAD10_3DMODEL_DIR}/Relay_THT.3dshapes/Relay_DPDT_Omron_G2RL.step"


def assign_relay_model(fp):
    models = fp.Models()
    if len(models) == 0:
        fp.Add3DModel(pcbnew.FP_3DMODEL())
        models = fp.Models()
    model = models[0]
    model.m_Filename = RELAY_MODEL
    model.m_Offset.x = 7.5
    model.m_Offset.y = 0.0
    model.m_Offset.z = 0.0
    model.m_Rotation.x = 0.0
    model.m_Rotation.y = 0.0
    model.m_Rotation.z = -90.0
    model.m_Scale.x = 1.0
    model.m_Scale.y = 1.0
    model.m_Scale.z = 1.0
    model.m_Show = True


def pads_of(fp, number: str):
    return [p for p in fp.Pads() if p.GetNumber() == str(number)]


def pad_xy(fp, number: str, prefer: str = "center"):
    pads = pads_of(fp, number)
    if not pads:
        raise KeyError(f"{fp.GetReference()} has no pad '{number}'")
    if prefer == "max_x":
        p = max(pads, key=lambda p: p.GetPosition().x)
    elif prefer == "min_x":
        p = min(pads, key=lambda p: p.GetPosition().x)
    else:
        cx, cy = fp.GetPosition().x, fp.GetPosition().y
        p = min(
            pads,
            key=lambda p: (p.GetPosition().x - cx) ** 2 + (p.GetPosition().y - cy) ** 2,
        )
    return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)


def all_pad_xy(fp, number: str):
    return [
        (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
        for p in pads_of(fp, number)
    ]


def set_pad_net(fp, number: str, net):
    for p in pads_of(fp, number):
        p.SetNet(net)


def add_track(board, x1, y1, x2, y2, width_mm, layer, netcode):
    if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
        return None
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pcbnew.VECTOR2I(from_mm(x1), from_mm(y1)))
    t.SetEnd(pcbnew.VECTOR2I(from_mm(x2), from_mm(y2)))
    t.SetWidth(from_mm(width_mm))
    t.SetLayer(layer)
    t.SetNetCode(netcode)
    board.Add(t)
    return t


def route(board, pts, width_mm, layer, netcode):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        add_track(board, x1, y1, x2, y2, width_mm, layer, netcode)


def add_via(board, x, y, netcode, drill=0.35, diameter=0.7):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(from_mm(x), from_mm(y)))
    v.SetDrill(from_mm(drill))
    v.SetWidth(from_mm(diameter))
    v.SetNetCode(netcode)
    board.Add(v)
    return v


def add_segment(board, x1, y1, x2, y2, layer, width=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pcbnew.VECTOR2I(from_mm(x1), from_mm(y1)))
    s.SetEnd(pcbnew.VECTOR2I(from_mm(x2), from_mm(y2)))
    s.SetLayer(layer)
    s.SetWidth(from_mm(width))
    board.Add(s)


def add_rounded_outline(board, w, h, r, steps=12):
    """Closed Edge.Cuts outline with polygonal rounded corners."""
    L = pcbnew.Edge_Cuts

    def corner(cx, cy, a0_deg, a1_deg):
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0_deg + (a1_deg - a0_deg) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return pts

    poly = []
    poly += corner(r, r, 180, 270)          # BL
    poly += corner(w - r, r, -90, 0)[1:]    # BR
    poly += corner(w - r, h - r, 0, 90)[1:]  # TR
    poly += corner(r, h - r, 90, 180)[1:]   # TL

    # Drop near-duplicates that create null segments
    cleaned = [poly[0]]
    for p in poly[1:]:
        if math.hypot(p[0] - cleaned[-1][0], p[1] - cleaned[-1][1]) > 1e-4:
            cleaned.append(p)
    if math.hypot(cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]) < 1e-4:
        cleaned.pop()

    for (x1, y1), (x2, y2) in zip(cleaned, cleaned[1:] + cleaned[:1]):
        add_segment(board, x1, y1, x2, y2, L)


def add_copper_zone(board, net, layer, outline, clearance_mm):
    zone = pcbnew.ZONE(board)
    zone.SetNet(net)
    zone.SetLayer(layer)
    zone.SetLocalClearance(from_mm(clearance_mm))
    zone.SetMinThickness(from_mm(0.25))
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    zone.SetThermalReliefGap(from_mm(0.35))
    zone.SetThermalReliefSpokeWidth(from_mm(0.5))
    zone.SetIsFilled(True)
    chain = pcbnew.SHAPE_LINE_CHAIN()
    for x, y in outline:
        chain.Append(from_mm(x), from_mm(y))
    chain.SetClosed(True)
    zone.AddPolygon(chain)
    board.Add(zone)
    return zone


def stitch_pads(board, fp, pad_num, netname, nets, width, layer):
    pts = all_pad_xy(fp, pad_num)
    nc = nets[netname].GetNetCode()
    for i in range(len(pts) - 1):
        route(board, [pts[i], pts[i + 1]], width, layer, nc)


def add_silk_text(board, text, x, y, size=1.2):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pcbnew.VECTOR2I(from_mm(x), from_mm(y)))
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(from_mm(size), from_mm(size)))
    t.SetTextThickness(from_mm(0.15))
    board.Add(t)


def build_pcb():
    OUT.mkdir(parents=True, exist_ok=True)
    board = pcbnew.CreateEmptyBoard()
    board.SetFileName(str(PCB_PATH))
    add_rounded_outline(board, W, H, CORNER_R)

    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = from_mm(0.25)
    ds.m_MinClearance = from_mm(0.25)
    ds.m_CopperEdgeClearance = from_mm(EDGE_CLR)
    ds.m_HoleToHoleMin = from_mm(0.25)

    names = [
        "GND", "VCC", "SIGN1", "SIGN2", "BASE1", "BASE2", "COIL1", "COIL2",
        "COM1", "NC1", "NO1", "COM2", "NC2", "NO2",
    ]
    nets = {n: ensure_net(board, n) for n in names}
    F, B = pcbnew.F_Cu, pcbnew.B_Cu

    # ---- Placement ----
    j1 = place_fp(
        board, "TerminalBlock_Phoenix",
        "TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal",
        "J1", 12.0, 47.0, 0,
    )
    r1 = place_fp(board, "Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal", "R1", 34.0, 22.0, 0)
    r2 = place_fp(board, "Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal", "R2", 34.0, 72.0, 0)
    q1 = place_fp(board, "Package_TO_SOT_THT", "TO-92", "Q1", 48.0, 22.0, 0)
    q2 = place_fp(board, "Package_TO_SOT_THT", "TO-92", "Q2", 48.0, 72.0, 0)
    d1 = place_fp(board, "Diode_THT", "D_DO-41_SOD81_P10.16mm_Horizontal", "D1", 58.0, 14.0, 0)
    d2 = place_fp(board, "Diode_THT", "D_DO-41_SOD81_P10.16mm_Horizontal", "D2", 58.0, 80.0, 0)

    k1 = place_fp(board, "Relay_THT", "Relay_SPDT_Omron_G2RL-1-E", "K1", 74.0, 30.0, 90)
    k2 = place_fp(board, "Relay_THT", "Relay_SPDT_Omron_G2RL-1-E", "K2", 74.0, 65.0, 90)
    assign_relay_model(k1)
    assign_relay_model(k2)

    j2 = place_fp(
        board, "TerminalBlock_Phoenix",
        "TerminalBlock_Phoenix_MKDS-3-6-5.08_1x06_P5.08mm_Horizontal",
        "J2", 118.0, 47.5, 0,
    )

    # Keep bottom-right hole left of HV fan-in (away from J2 / back lanes)
    mhs = []
    for i, (x, y) in enumerate(
        [
            (M3_INSET, M3_INSET),
            (W - M3_INSET, M3_INSET),
            (M3_INSET, H - M3_INSET),
            (70.0, H - M3_INSET),
        ],
        1,
    ):
        mh = place_fp(board, "MountingHole", "MountingHole_3.2mm_M3_Pad", f"H{i}", x, y, 0)
        mhs.append(mh)

    for fp, val in [
        (j1, "GND/+5V/S1/S2"), (j2, "COM/NC/NO x2"),
        (r1, "1k"), (r2, "1k"), (q1, "PN2222A"), (q2, "PN2222A"),
        (d1, "1N4007"), (d2, "1N4007"), (k1, "G2RL-14-DC5"), (k2, "G2RL-14-DC5"),
    ]:
        fp.SetValue(val)

    mapping = [
        (j1, {"1": "GND", "2": "VCC", "3": "SIGN1", "4": "SIGN2"}),
        (r1, {"1": "SIGN1", "2": "BASE1"}),
        (q1, {"1": "GND", "2": "BASE1", "3": "COIL1"}),
        (d1, {"1": "VCC", "2": "COIL1"}),
        (k1, {"A1": "VCC", "A2": "COIL1", "11": "COM1", "12": "NC1", "14": "NO1"}),
        (r2, {"1": "SIGN2", "2": "BASE2"}),
        (q2, {"1": "GND", "2": "BASE2", "3": "COIL2"}),
        (d2, {"1": "VCC", "2": "COIL2"}),
        (k2, {"A1": "VCC", "A2": "COIL2", "11": "COM2", "12": "NC2", "14": "NO2"}),
        (j2, {"1": "COM1", "2": "NC1", "3": "NO1", "4": "COM2", "5": "NC2", "6": "NO2"}),
    ]
    for fp, pads in mapping:
        for pn, nn in pads.items():
            set_pad_net(fp, pn, nets[nn])
    for mh in mhs:
        for p in mh.Pads():
            p.SetNet(nets["GND"])

    def P(fp, n, prefer="center"):
        return pad_xy(fp, n, prefer=prefer)

    for fp in (j1, r1, q1, d1, k1, j2, r2, q2, d2, k2):
        nums = sorted({p.GetNumber() for p in fp.Pads()})
        print(fp.GetReference(), {n: all_pad_xy(fp, n) for n in nums})

    # ---- LV signals (separate X corridors) ----
    route(
        board,
        [P(j1, "3"), (24.0, P(j1, "3")[1]), (24.0, P(r1, "1")[1]), P(r1, "1")],
        W_SIG, F, nets["SIGN1"].GetNetCode(),
    )
    route(
        board,
        [P(r1, "2"), (43.0, P(r1, "2")[1]), (43.0, P(q1, "2")[1]), P(q1, "2")],
        W_SIG, F, nets["BASE1"].GetNetCode(),
    )
    route(
        board,
        [P(j1, "4"), (30.0, P(j1, "4")[1]), (30.0, P(r2, "1")[1]), P(r2, "1")],
        W_SIG, F, nets["SIGN2"].GetNetCode(),
    )
    route(
        board,
        [P(r2, "2"), (43.0, P(r2, "2")[1]), (43.0, P(q2, "2")[1]), P(q2, "2")],
        W_SIG, F, nets["BASE2"].GetNetCode(),
    )

    # GND → pour (stubs south of emitters, clear of base)
    for q in (q1, q2):
        e = P(q, "1")
        stub = (e[0], e[1] + 4.0)
        route(board, [e, stub], 0.5, F, nets["GND"].GetNetCode())
        add_via(board, stub[0], stub[1], nets["GND"].GetNetCode())
    g = P(j1, "1")
    route(board, [g, (g[0], g[1] + 4.0)], 0.5, F, nets["GND"].GetNetCode())
    add_via(board, g[0], g[1] + 4.0, nets["GND"].GetNetCode())

    # VCC spine
    vcc = nets["VCC"].GetNetCode()
    route(board, [P(j1, "2"), (P(j1, "2")[0], 6.0), (56.0, 6.0)], W_PWR, F, vcc)
    add_via(board, 56.0, 6.0, vcc)
    route(board, [(56.0, 6.0), (56.0, P(d1, "1")[1]), P(d1, "1")], W_PWR, F, vcc)
    # Cathode → A1 on bottom layer (avoids COIL on A2 row)
    add_via(board, P(d1, "1")[0] + 2.0, P(d1, "1")[1], vcc)
    route(board, [P(d1, "1"), (P(d1, "1")[0] + 2.0, P(d1, "1")[1])], W_PWR, F, vcc)
    route(
        board,
        [(P(d1, "1")[0] + 2.0, P(d1, "1")[1]), (P(k1, "A1")[0], P(k1, "A1")[1])],
        W_PWR, B, vcc,
    )
    add_via(board, P(k1, "A1")[0], P(k1, "A1")[1], vcc)
    route(board, [(56.0, 6.0), (56.0, 89.0)], W_PWR, B, vcc)
    add_via(board, 56.0, 89.0, vcc)
    route(board, [(56.0, 89.0), (56.0, P(d2, "1")[1]), P(d2, "1")], W_PWR, F, vcc)
    add_via(board, P(d2, "1")[0] + 2.0, P(d2, "1")[1], vcc)
    route(board, [P(d2, "1"), (P(d2, "1")[0] + 2.0, P(d2, "1")[1])], W_PWR, F, vcc)
    route(
        board,
        [(P(d2, "1")[0] + 2.0, P(d2, "1")[1]), (P(k2, "A1")[0], P(k2, "A1")[1])],
        W_PWR, B, vcc,
    )
    add_via(board, P(k2, "A1")[0], P(k2, "A1")[1], vcc)

    # Coil: never run along the diode body (avoids cathode short)
    for q, d, k, netn in ((q1, d1, k1, "COIL1"), (q2, d2, k2, "COIL2")):
        nc = nets[netn].GetNetCode()
        c, a, a2 = P(q, "3"), P(d, "2"), P(k, "A2")
        route(board, [c, (52.0, c[1]), (52.0, a2[1]), a2], W_PWR, F, nc)
        route(board, [a, (a[0], a2[1]), a2], W_PWR, F, nc)

    def pad_toward_y(fp, number, y_target):
        pads = pads_of(fp, number)
        p = min(pads, key=lambda p: abs(pcbnew.ToMM(p.GetPosition().y) - y_target))
        return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)

    def route_hv(k, j_pin, k_pad, netname, clear_y, use_back=False):
        """Horizontal on one layer, vertical drop on the other — avoids L-crossings."""
        stitch_pads(board, k, k_pad, netname, nets, W_HV, F)
        stitch_pads(board, j2, j_pin, netname, nets, W_HV, F)
        a = pad_toward_y(k, k_pad, clear_y)
        b = pad_xy(j2, j_pin)
        nc = nets[netname].GetNetCode()
        if use_back:
            # Via at pad → B to (pin_x, clear_y) → via → F drop onto J2 pin
            add_via(board, a[0], a[1], nc, drill=0.6, diameter=1.3)
            route(board, [a, (a[0], clear_y), (b[0], clear_y)], W_HV, B, nc)
            add_via(board, b[0], clear_y, nc, drill=0.6, diameter=1.3)
            route(board, [(b[0], clear_y), b], W_HV, F, nc)
        else:
            route(board, [a, (a[0], clear_y), (b[0], clear_y), b], W_HV, F, nc)

    route_hv(k1, "1", "11", "COM1", clear_y=38.0)
    route_hv(k1, "2", "12", "NC1", clear_y=7.0, use_back=True)
    route_hv(k1, "3", "14", "NO1", clear_y=13.0, use_back=True)
    # COM2 corridor between J2 row and K2 contacts (below NO2/NC2 up-lanes)
    route_hv(k2, "4", "11", "COM2", clear_y=52.0, use_back=True)
    route_hv(k2, "5", "12", "NC2", clear_y=90.0, use_back=True)
    route_hv(k2, "6", "14", "NO2", clear_y=84.0, use_back=True)

    add_segment(board, 66.0, 12.0, 66.0, 83.0, pcbnew.F_SilkS, 0.2)
    add_silk_text(board, "LV 5V / GPIO", 18.0, 10.0, 1.5)
    add_silk_text(board, "HV 230VAC ~13A", 90.0, 10.0, 1.5)
    add_silk_text(board, "RELAY DUAL SKIDL", 18.0, 55.0, 1.2)

    margin = 1.0
    outline = [
        (margin, margin),
        (W - margin, margin),
        (W - margin, H - margin),
        (margin, H - margin),
    ]
    add_copper_zone(board, nets["GND"], B, outline, clearance_mm=CLR_ZONE)
    add_copper_zone(board, nets["GND"], F, outline, clearance_mm=CLR_ZONE)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    pcbnew.SaveBoard(str(PCB_PATH), board)
    print(f"Wrote PCB: {PCB_PATH} ({W:.0f}x{H:.0f} mm, R={CORNER_R} mm)")


def write_project():
    tpl = KICAD / "share" / "kicad" / "template" / "kicad.kicad_pro"
    PRO_PATH.write_text(tpl.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Wrote project: {PRO_PATH}")


def main():
    build_pcb()
    write_project()


if __name__ == "__main__":
    main()
