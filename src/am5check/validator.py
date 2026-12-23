# SPDX-License-Identifier: MIT
"""Core validation logic for Socket AM5 ECC UDIMM and PCIe/M.2 lane-sharing checks."""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any


def _resolve_default_data_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parents[2] / "data",
        Path(sys.prefix) / "share" / "am5check" / "data",
        Path.cwd() / "data",
    ]
    for cand in candidates:
        if (cand / "am5-ecc-compatibility.json").exists():
            return cand
    return candidates[0]


DEFAULT_DATA_DIR = _resolve_default_data_dir()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _tokenize(text: str) -> list[str]:
    return [tok for tok in re.split(r"[^a-z0-9]+", text.lower()) if tok]


def load_ecc_catalog(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Any]:
    path = data_dir / "am5-ecc-compatibility.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_lane_matrix(data_dir: Path = DEFAULT_DATA_DIR) -> list[dict[str, str]]:
    path = data_dir / "am5-9800x3d-motherboard-vrm-lane-matrix-2026.csv"
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _resolve_entity(
    query: str,
    items: list[dict[str, Any]],
    *,
    id_key: str | None,
    name_key: str,
    label: str,
) -> dict[str, Any]:
    q_norm = _norm(query)
    if not q_norm:
        raise ValueError(f"Empty {label} query.")

    # 1. Exact ID or normalized name match
    for item in items:
        if id_key and _norm(str(item[id_key])) == q_norm:
            return item
        if _norm(str(item[name_key])) == q_norm:
            return item

    # 2. Exact suffix / substring check distinguishing non-PRO vs PRO CPUs carefully
    q_tokens = _tokenize(query)
    wants_pro = "pro" in q_tokens

    token_matches = []
    for item in items:
        hay_tokens = set(_tokenize(str(item[name_key])))
        if id_key:
            hay_tokens |= set(_tokenize(str(item[id_key])))
        if all(tok in hay_tokens for tok in q_tokens):
            item_is_pro = "pro" in hay_tokens
            if label == "CPU" and not wants_pro and item_is_pro:
                continue
            token_matches.append(item)

    if len(token_matches) == 1:
        return token_matches[0]
    if len(token_matches) > 1:
        names = ", ".join(str(m[name_key]) for m in token_matches[:6])
        raise ValueError(f"Ambiguous {label} query '{query}'. Matches: {names}")

    # 3. Normalized substring fallback (still protecting PRO vs non-PRO CPU queries)
    sub_matches = []
    for item in items:
        name_norm = _norm(str(item[name_key]))
        id_norm = _norm(str(item[id_key])) if id_key else ""
        if q_norm in name_norm or (id_norm and q_norm in id_norm):
            if label == "CPU" and not wants_pro and "pro" in _tokenize(str(item[name_key])):
                continue
            sub_matches.append(item)

    if len(sub_matches) == 1:
        return sub_matches[0]
    if len(sub_matches) > 1:
        names = ", ".join(str(m[name_key]) for m in sub_matches[:6])
        raise ValueError(f"Ambiguous {label} query '{query}'. Matches: {names}")

    available = ", ".join(str(i[name_key]) for i in items[:8])
    raise ValueError(f"No {label} matching '{query}'. Examples: {available}")


def _resolve_optional_entity(
    query: str,
    items: list[dict[str, Any]],
    *,
    id_key: str | None,
    name_key: str,
    label: str,
) -> tuple[dict[str, Any] | None, str | None]:
    try:
        return _resolve_entity(query, items, id_key=id_key, name_key=name_key, label=label), None
    except ValueError as exc:
        return None, str(exc)


def check_ecc(
    cpu_query: str,
    board_query: str,
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Evaluate documented ECC UDIMM support for an exact AM5 board and CPU pair."""
    catalog = load_ecc_catalog(data_dir)
    sources_by_id = {s["id"]: s for s in catalog["sources"]}
    cpu = _resolve_entity(cpu_query, catalog["cpus"], id_key="id", name_key="name", label="CPU")
    board = _resolve_entity(board_query, catalog["boards"], id_key="id", name_key="name", label="ECC board")

    record = next((r for r in board["cpu_records"] if r["cpu_id"] == cpu["id"]), None)
    if record is None:
        raise ValueError(f"No compatibility record for {board['name']} + {cpu['name']}.")

    all_source_ids = list(dict.fromkeys(cpu.get("source_ids", []) + board.get("source_ids", []) + record.get("source_ids", [])))
    source_urls = [sources_by_id[sid]["url"] for sid in all_source_ids if sid in sources_by_id]

    warnings: list[str] = [
        "DDR5 on-die ECC corrects errors inside each DRAM die only; it does not provide side-band ECC UDIMM error reporting.",
        "Operating-system corrected-error reporting is not established by this catalog and must be verified on the deployed build.",
    ]
    if cpu["id"] in ("amd-ryzen-7-8700g", "amd-ryzen-5-8600g") and record["ecc_udimm_validation"] == "no":
        warnings.append(
            "Consumer monolithic APU trap: board vendor exact CPU table marks ECC DIMM support 'No' for this non-PRO Ryzen 8000G SKU, overriding generic CPU-family notes."
        )
    if record.get("validation_bios"):
        vb = str(record["validation_bios"])
        if vb.lower() == "all":
            warnings.append(
                "Vendor 'Validated since BIOS' field reads 'all'; verify current firmware release notes before deploying."
            )
        else:
            warnings.append(
                f"BIOS {vb} is the vendor 'Validated since BIOS' entry, not a claim that it is the latest firmware."
            )
    if board.get("qvl_status") != "verified_exact_module":
        warnings.append("Exact ECC UDIMM module part number QVL confirmation is still required before purchase.")

    return {
        "cpu_id": cpu["id"],
        "cpu_name": cpu["name"],
        "cpu_series": cpu["series"],
        "cpu_vendor_ecc_field": cpu["ecc_controller_support"],
        "board_id": board["id"],
        "board_name": board["name"],
        "board_revision": board["revision"],
        "board_memory_support": board["memory_support"],
        "board_cpu_support": record["board_cpu_support"],
        "ecc_udimm_validation": record["ecc_udimm_validation"],
        "validation_bios": record.get("validation_bios"),
        "decision": record["decision"],
        "decision_title": record["decision_title"],
        "decision_note": record["decision_note"],
        "qvl_status": board["qvl_status"],
        "os_reporting_status": board["os_reporting_status"],
        "next_check": record.get("next_check", ""),
        "warnings": warnings,
        "source_ids": all_source_ids,
        "source_urls": source_urls,
        "verified_at": catalog["verified_at"],
    }


def _evaluate_lane_row(row: dict[str, str], m2_populated: int) -> dict[str, Any]:
    if m2_populated < 0:
        raise ValueError("m2_populated must be >= 0.")

    model = row["Model"]
    total_m2 = int(row["M.2 Slots"])
    gpu_sharing = row["GPU Slot Sharing"]
    footnote = row["Lane-Sharing & Build Footnote"]
    fn_low = footnote.lower()

    gpu_lane_width = "x16"
    gpu_bifurcated = False
    impacts: list[str] = []
    warnings: list[str] = []

    if m2_populated > total_m2:
        warnings.append(
            f"Requested {m2_populated} M.2 drives, exceeding the board's {total_m2} physical M.2 slots."
        )

    if "splits to x8" in gpu_sharing.lower():
        if m2_populated >= 2:
            gpu_lane_width = "x8"
            gpu_bifurcated = True
            impacts.append(
                f"Primary PCIe 5.0 GPU slot splits from x16 to x8 when CPU-shared secondary M.2 slot(s) are populated ({gpu_sharing})."
            )
        else:
            impacts.append(
                f"Primary GPU slot remains x16 with <=1 M.2 drive; populating a 2nd/3rd CPU-wired M.2 slot drops it to x8 ({gpu_sharing})."
            )
    else:
        impacts.append("Primary PCIe x16 GPU slot stays unshared.")

    if "usb4 controller shares lanes with m.2_2" in fn_low and m2_populated >= 2:
        impacts.append("USB4 controller shares lanes with M.2_2 (x2/x2 split when both are active).")
    if "pci_e3 chipset x4 slot shares bandwidth when 3rd m.2 is populated" in fn_low and m2_populated >= 3:
        impacts.append("Chipset PCI_E3 x4 slot shares bandwidth when the 3rd M.2 slot is populated.")
    if "pciex16(g4) disables when m.2_3 is populated" in fn_low and m2_populated >= 3:
        impacts.append("Secondary PCIEX16(G4) expansion slot disables when M.2_3 is populated.")
    if "lower pcie expansion slots share lanes with m.2_3/m.2_4" in fn_low and m2_populated >= 3:
        impacts.append("Lower PCIe expansion slots share lanes with M.2_3/M.2_4.")
    if "4th m.2 mounts on rear of board and sata ports drop to 2 total" in fn_low and m2_populated >= 4:
        impacts.append("4th M.2 mounts on the rear of the PCB and available SATA ports drop to 2 total.")

    return {
        "board_name": model,
        "brand": row["Brand"],
        "chipset": row["Chipset"],
        "form_factor": row["Form Factor"],
        "m2_slots_total": total_m2,
        "m2_populated": m2_populated,
        "cpu_gen5_m2": row["CPU Gen5 M.2"],
        "gpu_slot_sharing_rule": gpu_sharing,
        "gpu_lane_width": gpu_lane_width,
        "gpu_bifurcated": gpu_bifurcated,
        "usb4_rear_type_c": row["USB4 / Rear Type-C"],
        "vrm_topology": row["VRM Tier & Topology"],
        "bios_flashback": row["BIOS FlashBack"],
        "footnote": footnote,
        "impacts": impacts,
        "warnings": warnings,
    }


def check_lanes(
    board_query: str,
    m2_populated: int = 1,
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Evaluate PCIe x16 and M.2 lane-sharing rules for a board in the AM5 VRM/lane matrix."""
    rows = load_lane_matrix(data_dir)
    row = _resolve_entity(board_query, rows, id_key=None, name_key="Model", label="lane-matrix board")
    return _evaluate_lane_row(row, m2_populated)


def audit_board(
    board_query: str,
    *,
    cpu_query: str | None = None,
    m2_populated: int = 1,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Run ECC check, lane-sharing check, or both across the two bundled datasets."""
    ecc_result: dict[str, Any] | None = None
    lane_result: dict[str, Any] | None = None
    notes: list[str] = []

    catalog = load_ecc_catalog(data_dir)
    lane_rows = load_lane_matrix(data_dir)

    ecc_board, ecc_err = _resolve_optional_entity(
        board_query, catalog["boards"], id_key="id", name_key="name", label="ECC board"
    )
    lane_board, lane_err = _resolve_optional_entity(
        board_query, lane_rows, id_key=None, name_key="Model", label="lane-matrix board"
    )

    if ecc_board is None and lane_board is None:
        raise ValueError(f"Board '{board_query}' not found in either dataset. ({ecc_err}; {lane_err})")

    if cpu_query:
        if ecc_board is not None:
            ecc_result = check_ecc(cpu_query, ecc_board["id"], data_dir=data_dir)
        else:
            notes.append(f"ECC registry does not cover '{lane_board['Model']}'; check vendor CPU QVL directly.")
    elif ecc_board is not None:
        notes.append("Pass --cpu <model> to evaluate an exact ECC UDIMM CPU pairing.")

    if lane_board is not None:
        lane_result = _evaluate_lane_row(lane_board, m2_populated)
    else:
        notes.append(
            f"PCIe/M.2 lane-sharing matrix does not cover '{ecc_board['name']}'; verify slot bifurcation in the board manual."
        )

    return {
        "query": {
            "board": board_query,
            "cpu": cpu_query,
            "m2_populated": m2_populated,
        },
        "ecc": ecc_result,
        "lanes": lane_result,
        "notes": notes,
    }
