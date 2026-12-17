"""Build SKiDL netlist → PCB → ERC/DRC reports."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
KICAD_BIN = Path(r"C:\Program Files\KiCad\10.0\bin")
PY = KICAD_BIN / "python.exe"
CLI = KICAD_BIN / "kicad-cli.exe"


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(c) for c in cmd))
    subprocess.check_call(cmd, cwd=str(ROOT))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    run([str(PY), str(ROOT / "circuit.py")])
    run([str(PY), str(ROOT / "layout_pcb.py")])

    pcb = OUT / "relay_dual.kicad_pcb"
    if CLI.exists() and pcb.exists():
        drc = OUT / "drc.rpt"
        run(
            [
                str(CLI),
                "pcb",
                "drc",
                "--output",
                str(drc),
                "--format",
                "report",
                "--severity-all",
                "--refill-zones",
                str(pcb),
            ]
        )
        print(drc.read_text(encoding="utf-8", errors="replace")[:4000])
    print("Build finished.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(e.returncode)
