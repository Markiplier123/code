#!/usr/bin/env python3
"""
Test script to demonstrate the refactoring functionality of merge.py

This script shows how the refactoring feature works:
1. Splits single variables storing multiple bytes into numbered variables
2. Simplifies substring conditions to direct variable comparisons
"""

import json
from pathlib import Path

# Create a minimal test flow JSON
test_flow = {
    "metadata": {
        "main_title": "Test Refactor",
        "source_doc": "test.docx"
    },
    "flow": [
        {
            "id": "1",
            "title": "Read Cabin Heater Status",
            "action": "read",
            "ecu": "HCP",
            "store_as": "CabinHeaterStatus, noResp, negRespCode, negResp",
            "xmit": "22B526",
            "byte": None,
            "bit": None,
            "full_command_can": {
                "name": "22B526_readCabinHeaterStatus",
                "tx_id": "0x7E0",
                "rx_id": "0x7E8"
            },
            "items": [
                {
                    "name": "22B526_cabinHeaterStatus",
                    "byte": 3,
                    "bit": 0,
                    "store_as": "CabinHeaterStatus"
                },
                {
                    "name": "22B526_heaterStatus",
                    "byte": 4,
                    "bit": 0,
                    "store_as": "CabinHeaterStatus"
                },
                {
                    "name": "22B526_statusBits",
                    "byte": 5,
                    "bit": 0,
                    "store_as": "CabinHeaterStatus"
                }
            ]
        },
        {
            "id": "2",
            "title": "Check Permanent Lock",
            "action": "branch",
            "condition": "$CabinHeaterStatus.substring(8,10) == '03'",
            "if_true_goto": "3",
            "if_false_goto": "4"
        },
        {
            "id": "3",
            "title": "Heater Locked",
            "action": "display",
            "message": "Cabin Heater is permanently locked",
            "wait_for_user": True
        },
        {
            "id": "4",
            "title": "Continue",
            "action": "display",
            "message": "Continuing with reset",
            "wait_for_user": True
        }
    ],
    "variables": [
        {"name_var": "CabinHeaterStatus", "type": "String"},
        {"name_var": "noResp", "type": "Boolean"},
        {"name_var": "negRespCode", "type": "String"},
        {"name_var": "negResp", "type": "Boolean"}
    ],
    "Javascript": []
}

# Create test commands JSON
test_commands = {
    "logical_definitions": [
        {
            "ecu": "HCP",
            "xmit": "22B526",
            "label": "Number of Resets",
            "byte_index": 3,
            "bit_index": 0,
            "size_bytes": 1,
            "size_bits": 0
        },
        {
            "ecu": "HCP",
            "xmit": "22B526",
            "label": "Heater Status",
            "byte_index": 4,
            "bit_index": 0,
            "size_bytes": 1,
            "size_bits": 0
        },
        {
            "ecu": "HCP",
            "xmit": "22B526",
            "label": "Status Bits",
            "byte_index": 5,
            "bit_index": 0,
            "size_bytes": 0,
            "size_bits": 8
        }
    ],
    "xmit_definitions": []
}

# Save test files
test_dir = Path("d:/Test/Chrysler/code/test_data")
test_dir.mkdir(exist_ok=True)

flow_path = test_dir / "test_flow.json"
commands_path = test_dir / "test_commands.json"

flow_path.write_text(json.dumps(test_flow, indent=2))
commands_path.write_text(json.dumps(test_commands, indent=2))

print("Test files created:")
print(f"  Flow: {flow_path}")
print(f"  Commands: {commands_path}")
print("\nBefore refactoring:")
print(f"  store_as: {test_flow['flow'][0]['store_as']}")
print(f"  condition: {test_flow['flow'][1]['condition']}")

print("\n" + "="*70)
print("Now run these commands to see the difference:")
print("="*70)
print("\n1. WITHOUT refactoring:")
print(f"   python merge\\merge.py --flow {flow_path} --commands {commands_path} --out test_data\\output_normal.json")
print("\n2. WITH refactoring:")
print(f"   python merge\\merge.py --flow {flow_path} --commands {commands_path} --out test_data\\output_refactored.json --refactor")
print("\n3. Compare the outputs:")
print(f"   code -d test_data\\output_normal.json test_data\\output_refactored.json")
print("\nExpected changes with --refactor:")
print("  ✓ store_as splits: 'CabinHeaterStatus' -> 'CabinHeaterStatus1,CabinHeaterStatus2,CabinHeaterStatus3'")
print("  ✓ Condition simplifies: '$CabinHeaterStatus.substring(8,10) == '03'' -> '$CabinHeaterStatus2 == '03''")
print("  ✓ Each item gets its own store_as variable")
