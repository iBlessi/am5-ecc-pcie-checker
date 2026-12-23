# am5-ecc-pcie-checker

**Interactive web checker:** [AM5 ECC & PCIe Lane-Sharing Compatibility Checker on TechFuelHQ](https://techfuelhq.com/tools/am5-ecc-compatibility-checker/) · [Open Hardware Datasets](https://techfuelhq.com/data/)

Dependency-free Python 3 CLI and manufacturer-sourced dataset auditing two common Socket AM5 build traps:

1. **ECC UDIMM compatibility (`138` board x CPU pairs, `159` SHA-256 vendor excerpts):** distinguishes desktop Raphael/Granite Ridge chips and `Ryzen PRO 8000` APUs from consumer monolithic APUs (`Ryzen 7 8700G` and non-PRO `Ryzen 5 8600G`), which ASUS's exact CPU-support rows mark `ECC DIMM support: No` despite generic platform notes.
2. **PCIe 5.0 x16 / M.2 lane-sharing bifurcation (`18` AM5 boards):** flags boards whose primary GPU slot drops from `x16` to `x8` when secondary CPU-wired M.2 slots are populated, along with USB4 lane splits, disabled secondary PCIe slots, and SATA port reductions.

## Provenance and licensing

- Source code (`src/`, `tests/`): **MIT License** (`LICENSE`)
- Bundled datasets (`data/`): **Creative Commons Attribution 4.0 International (`CC BY 4.0`)** (`DATA-LICENSE-CC-BY-4.0.txt`)
- Interactive checker: [techfuelhq.com/tools/am5-ecc-compatibility-checker/](https://techfuelhq.com/tools/am5-ecc-compatibility-checker/)
- Dataset portal: [techfuelhq.com/data/](https://techfuelhq.com/data/)
- Archival corpus DOI: [`10.5281/zenodo.25391953`](https://doi.org/10.5281/zenodo.25391953)

No affiliate links, ads, or retailer tracking tags exist in this repository.

## Requirements and installation

Python 3.11 or newer. Zero third-party runtime dependencies.

```bash
git clone https://github.com/iBlessi/am5-ecc-pcie-checker.git
cd am5-ecc-pcie-checker
python -m pip install --no-deps .
```

Or run directly from the checkout:

```bash
PYTHONPATH=src python -m am5check.cli --cpu 8700g --board x670e-pro
```

## ECC silicon split in bundled registry (`data/am5-ecc-compatibility.json`, verified `2026-12-15`)

| CPU | AMD spec field | 21 ASUS boards (exact CPU table) | ASRock Rack B650D4U | GIGABYTE MC13-LE0 |
| --- | --- | --- | --- | --- |
| Ryzen 9 9950X | `yes_requires_motherboard` | `documented_exact` (`yes`) | `incomplete_evidence` | `incomplete_evidence` |
| Ryzen 7 9800X3D | `yes_requires_motherboard` | `documented_exact` (`yes`) | `incomplete_evidence` | `incomplete_evidence` |
| Ryzen 9 7950X | `yes_requires_motherboard` | `documented_exact` (`yes`) | `incomplete_evidence` | `incomplete_evidence` |
| Ryzen 5 PRO 8600G | `yes_requires_platform` | `documented_exact` (`yes`) | `incomplete_evidence` | `not_documented` |
| Ryzen 7 8700G | `yes_requires_platform` | `not_documented` (`no`) | `incomplete_evidence` | `not_documented` |
| Ryzen 5 8600G | `not_published_by_cpu_vendor` | `not_documented` (`no`) | `incomplete_evidence` | `not_documented` |

## Usage examples

Combined ECC and lane-sharing audit on an overlapping board (`--strict` returns exit code `2` when ECC is `not_documented` or the primary GPU slot bifurcates to `x8`):

```text
$ am5check --cpu 8700g --board "crosshair x870e hero" --m2-populated 2 --strict
ECC Audit: ASUS ROG Crosshair X870E Hero + AMD Ryzen 7 8700G
  decision            : not_documented (ASUS marks ECC DIMM support No for this exact CPU)
  cpu_vendor_ecc      : yes_requires_platform
  board_cpu_support   : exact
  ecc_udimm_validation: no
  validation_bios     : all
  qvl_status          : exact_module_not_verified
  os_reporting_status : not_established
  ...
Lane Audit: ASUS ROG Crosshair X870E Hero (X870E ATX, 2/5 M.2 populated)
  gpu_lane_width      : x8 (bifurcated=True)
  gpu_sharing_rule    : Splits to x8 if M.2_2/3 Used
  cpu_gen5_m2         : 3x Gen5 + 2x Gen4
  usb4_rear_type_c    : Dual 40Gbps USB4 + SlimSAS
  impact              : Primary PCIe 5.0 GPU slot splits from x16 to x8 when CPU-shared secondary M.2 slot(s) are populated (Splits to x8 if M.2_2/3 Used).
```

Check a PRO APU on an ASUS X670E board:

```text
$ am5check --cpu "pro 8600g" --board x670e-pro
ECC Audit: ASUS PRIME X670E-PRO WIFI + AMD Ryzen 5 PRO 8600G
  decision            : documented_exact (Exact ECC UDIMM path documented)
  cpu_vendor_ecc      : yes_requires_platform
  board_cpu_support   : exact
  ecc_udimm_validation: yes
  validation_bios     : 1813
  qvl_status          : filter_available_exact_module_not_selected
  os_reporting_status : not_established
```

Other flags:

```bash
am5check --list-cpus
am5check --list-boards
am5check --matrix
am5check --cpu 9950x --board b650d4u --json
am5check --board "mag x870e tomahawk" --m2-populated 2 --json
```

## Dataset coverage and limitations

- The two bundled datasets partially overlap: **3 boards** appear in both (`ASUS ROG Crosshair X870E Hero`, `ASUS TUF Gaming B850-PLUS WIFI`, and `ASUS PRIME X870-P WIFI`). For boards covered by only one file, `am5check` evaluates that dataset and prints an explicit note for the missing coverage rather than extrapolating.
- Consumer MSI, GIGABYTE, and ASRock desktop boards are not yet included in `am5-ecc-compatibility.json`; do not extrapolate ASUS CPU-table rows to other vendors.
- The `Dec 15 US Direct Floor` column in `am5-9800x3d-motherboard-vrm-lane-matrix-2026.csv` is retained unmodified for dataset parity as a point-in-time (`2026-12-15`) historical reference snapshot with no retailer links.
- DDR5 on-die ECC is internal to DRAM dies and is **not** side-band ECC UDIMM support.
- Corrected-error reporting in Linux or Windows is not established by this catalog and should be verified directly on deployed hardware (for example via `edac-util` or `dmesg` / `dmidecode`).
- AM5 uses DDR5 exclusively; DDR4 ECC platforms are outside scope.

## Testing

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```
