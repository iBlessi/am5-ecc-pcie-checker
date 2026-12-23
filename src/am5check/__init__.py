# SPDX-License-Identifier: MIT
"""Socket AM5 ECC UDIMM compatibility and PCIe/M.2 lane-sharing validator."""

from .validator import (
    DEFAULT_DATA_DIR,
    audit_board,
    check_ecc,
    check_lanes,
    load_ecc_catalog,
    load_lane_matrix,
)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "DEFAULT_DATA_DIR",
    "load_ecc_catalog",
    "load_lane_matrix",
    "check_ecc",
    "check_lanes",
    "audit_board",
]
