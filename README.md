# Dual Relay 230 VAC Driver (SKiDL)

Новий репозиторій: схема в **SKiDL**, плата в **KiCad 10 / pcbnew**.

## Задача

| Сторона | Роз’єм | Піни |
|---------|--------|------|
| **LV** | J1 screw 4× (Phoenix MKDS-1.5, 5.08 mm) | `GND`, `+5V`, `SIGN1`, `SIGN2` (STM32 GPIO) |
| **HV** | J2 screw 6× (Phoenix MKDS-3, 5.08 mm) | `COM1`, `NC1`, `NO1`, `COM2`, `NC2`, `NO2` |

Два канали: `SIGNn → 1 kΩ → PN2222A → котушка`, flyback `1N4007`.  
Реле: **Omron G2RL-1-E / G2RL-14-DC5** (16 A / 250 VAC Form C) — під ~3 kW @ 230 V ≈ **13 A**.

## Правила міді

| Нет | Ширина | Навіщо |
|-----|--------|--------|
| SIGN / BASE | 0.40 mm | GPIO |
| VCC / COIL / GND stubs | 1.0 mm | 5 V котушка |
| COM / NC / NO | **3.5 mm** | ~13 A (короткі прогони, 1 oz; для запасу краще 2 oz) |
| GND pour | F.Cu + B.Cu | суцільна заливка вільного місця |
| Clearance zone | 1.2 mm | LV/HV до залиття |

Плата **150×95 mm**, кути **R=3.5 mm**, **4× M3** на **GND**. DRC errors: **0**.

## Структура

```
circuit.py      # SKiDL схема + ERC + netlist
layout_pcb.py   # розміщення, розводка, pour, M3, rounded outline
build.py        # повний пайплайн + DRC
out/            # .net, .kicad_pcb, .kicad_pro, звіти
```

## Збірка

```powershell
cd d:\projects\nanit\pcb\relay-skidl
& "C:\Program Files\KiCad\10.0\bin\python.exe" build.py
```

Відкрити `out/relay_dual.kicad_pro` у KiCad.

## Примітки безпеки

- HV і LV розділені по лівій/правій половині плати (шов на шовкографії).
- 16 A реле на 13 A — робочий запас малий; для тривалого 3 kW краще 20–30 A реле / більша мідь / товстіший Cu.
- Монтаж і корпусування мають забезпечувати creepage/clearance для 230 VAC.
