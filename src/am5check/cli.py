# SPDX-License-Identifier: MIT
"""Command-line interface for am5check."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .validator import DEFAULT_DATA_DIR, audit_board, load_ecc_catalog, load_lane_matrix


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="am5check",
        description="Audit Socket AM5 ECC UDIMM compatibility and PCIe 5.0 x16 / M.2 lane sharing.",
    )
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--cpu", default=None, help="AM5 CPU query (e.g. 8700g, 'pro 8600g', 9800x3d, 9950x).")
    parser.add_argument("--board", default=None, help="AM5 motherboard query.")
    parser.add_argument("--m2-populated", type=int, default=1, help="Number of populated M.2 SSD slots (default: 1).")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 2 if ECC is not_documented or primary GPU slot bifurcates to x8.",
    )
    parser.add_argument("--list-cpus", action="store_true", help="List supported CPUs in the ECC registry.")
    parser.add_argument("--list-boards", action="store_true", help="List boards in both bundled datasets.")
    parser.add_argument("--matrix", action="store_true", help="Print the 18-board PCIe/M.2 lane-sharing summary.")
    return parser


def _print_human(result: dict) -> None:
    if result["ecc"]:
        e = result["ecc"]
        print(f"ECC Audit: {e['board_name']} + {e['cpu_name']}")
        print(f"  decision            : {e['decision']} ({e['decision_title']})")
        print(f"  cpu_vendor_ecc      : {e['cpu_vendor_ecc_field']}")
        print(f"  board_cpu_support   : {e['board_cpu_support']}")
        print(f"  ecc_udimm_validation: {e['ecc_udimm_validation']}")
        print(f"  validation_bios     : {e['validation_bios'] or 'not_listed'}")
        print(f"  qvl_status          : {e['qvl_status']}")
        print(f"  os_reporting_status : {e['os_reporting_status']}")
        print(f"  note                : {e['decision_note']}")
        for w in e["warnings"]:
            print(f"  warning             : {w}")
    if result["lanes"]:
        ln = result["lanes"]
        print(f"Lane Audit: {ln['board_name']} ({ln['chipset']} {ln['form_factor']}, {ln['m2_populated']}/{ln['m2_slots_total']} M.2 populated)")
        print(f"  gpu_lane_width      : {ln['gpu_lane_width']} (bifurcated={ln['gpu_bifurcated']})")
        print(f"  gpu_sharing_rule    : {ln['gpu_slot_sharing_rule']}")
        print(f"  cpu_gen5_m2         : {ln['cpu_gen5_m2']}")
        print(f"  usb4_rear_type_c    : {ln['usb4_rear_type_c']}")
        for imp in ln["impacts"]:
            print(f"  impact              : {imp}")
        for w in ln["warnings"]:
            print(f"  warning             : {w}")
    for note in result["notes"]:
        print(f"Note: {note}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    data_dir: Path = args.data_dir

    if args.list_cpus:
        catalog = load_ecc_catalog(data_dir)
        if args.json:
            print(json.dumps(catalog["cpus"], indent=2))
        else:
            for c in catalog["cpus"]:
                print(f"{c['id']:<26} {c['name']:<26} {c['ecc_controller_support']}")
        return 0

    if args.list_boards:
        catalog = load_ecc_catalog(data_dir)
        lanes = load_lane_matrix(data_dir)
        payload = {
            "ecc_boards": [b["name"] for b in catalog["boards"]],
            "lane_matrix_boards": [r["Model"] for r in lanes],
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print("ECC registry boards (23):")
            for name in payload["ecc_boards"]:
                print(f"  - {name}")
            print("PCIe/M.2 lane-matrix boards (18):")
            for name in payload["lane_matrix_boards"]:
                print(f"  - {name}")
        return 0

    if args.matrix:
        lanes = load_lane_matrix(data_dir)
        if args.json:
            print(json.dumps(lanes, indent=2))
        else:
            print(f"{'Model':<38} {'Chipset':<7} {'M.2':>3}  {'GPU Slot Sharing'}")
            print("-" * 86)
            for r in lanes:
                print(f"{r['Model']:<38} {r['Chipset']:<7} {r['M.2 Slots']:>3}  {r['GPU Slot Sharing']}")
        return 0

    if not args.board:
        parser.print_help(sys.stderr)
        return 2

    try:
        result = audit_board(
            args.board,
            cpu_query=args.cpu,
            m2_populated=args.m2_populated,
            data_dir=data_dir,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        _print_human(result)

    if args.strict:
        ecc_fail = bool(result["ecc"] and result["ecc"]["decision"] == "not_documented")
        lane_fail = bool(result["lanes"] and result["lanes"]["gpu_bifurcated"])
        if ecc_fail or lane_fail:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
