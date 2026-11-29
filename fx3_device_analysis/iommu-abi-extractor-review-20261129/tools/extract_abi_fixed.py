#!/usr/bin/env python3
"""Corrected bounded replacement for the reviewed extract_abi.py.

The original extractor's core-DWARF pass is deliberately not repeated here.  This
entry point runs abi_review_audit.py, which implements the corrections reviewed in
REVIEW.md: order-independent BTF size/encoding parsing, layout-only duplicate
normalization, target_depth+1 member selection, size/enum/missing-aware summary,
real vendor-private peer comparison, and explicit split-BTF base provenance.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from abi_review_audit import main

if __name__ == "__main__":
    main()
