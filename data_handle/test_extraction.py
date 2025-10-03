#!/usr/bin/env python3
"""
Test script to verify the updated extract_command_data.py implementation
against prompt requirements.
"""

import json
from extract_command_data import (
    extract_command_data,
    to_title_case,
    derive_positive_response,
    classify_read_item,
    scan_flow_for_variable_usage,
)


def test_title_case_conversion():
    """Test camelCase to Title Case conversion."""
    assert to_title_case("engineCoolantTemperature") == "Engine Coolant Temperature"
    assert to_title_case("numberOfKeysInsideCabin") == "Number Of Keys Inside Cabin"
    assert to_title_case("simpleTest") == "Simple Test"
    assert to_title_case("ABC") == "A B C"
    print("✓ Title case conversion tests passed")


def test_response_derivation():
    """Test positive response derivation."""
    assert (
        derive_positive_response("03 22 10 03 00 00 00 00") == "03 62 10 03 00 00 00 00"
    )
    assert (
        derive_positive_response("05 2F 50 09 03 FF 00 00") == "05 6F 50 09 03 FF 00 00"
    )
    assert (
        derive_positive_response("02 31 01 00 00 00 00 00") == "02 71 01 00 00 00 00 00"
    )
    assert derive_positive_response("invalid") is None
    assert derive_positive_response("") is None
    print("✓ Response derivation tests passed")


def test_extraction_with_sample_data():
    """Test extraction with a minimal sample."""
    sample_data = {
        "flow": [
            {
                "action": "read",
                "full_command_can": {
                    "name": "test_read_command",
                    "frame_bytes": "03 22 10 03 00 00 00 00",
                },
                "items": [{"name": "221003_3_1_0_testParameter"}],
            },
            {
                "action": "write",
                "full_command_can": {
                    "name": "test_write_command",
                    "frame_bytes": "05 2F 50 09 03 FF 00 00",
                },
                "xmit": "2F500903",
                "value_to_write_variable": "some_value",
            },
        ],
        "commands": {
            "logical_definitions": [
                {
                    "xmit": "221003",
                    "byte_index": 3,
                    "size_bytes": 1,
                    "bit_index": 0,
                    "size_bits": 0,
                    "data_type": "uint8",
                    "conversion": {
                        "kind": "linear",
                        "scaled_min": -40.0,
                        "scaled_max": 215.0,
                        "units": "°C",
                        "factor_m": 1.0,
                        "offset_b": -40.0,
                    },
                }
            ],
            "xmit_definitions": [
                {
                    "xmit": "2F500903",
                    "byte_index": 4,
                    "size_bytes": 1,
                    "bit_index": 0,
                    "size_bits": 0,
                    "data_type": "uint8",
                    "value_to_write_variable": "learn_command",
                    "conversion": {"units": None},
                }
            ],
        },
    }

    results = extract_command_data(sample_data)

    # Verify we got expected number of results
    assert len(results) == 3, f"Expected 3 results, got {len(results)}"

    # Check read_response
    read_response = next((r for r in results if r["Label"] == "read_response"), None)
    assert read_response is not None
    assert read_response["Message_Name"] == "test_read_command"
    assert read_response["Action"] == "read"
    assert read_response["Res_Min"] == "N/A"
    assert read_response["Res_Max"] == "N/A"
    assert read_response["Res_a(Dec)"] == 1
    assert read_response["Res_b(Dec)"] == 0

    # Check read_live_data
    read_live_data = next((r for r in results if r["Label"] == "read_live_data"), None)
    assert read_live_data is not None
    assert read_live_data["Item_Name(LiveData)"] == "Test Parameter"
    assert read_live_data["Res_Byte_Size"] == 1
    assert read_live_data["Res_Endian"] == "High_Low"  # size_bits = 0
    assert read_live_data["Res_Formula_ID"] == "FormulaID_0001"  # linear conversion
    assert read_live_data["Res_a(Dec)"] == 1.0
    assert read_live_data["Res_b(Dec)"] == -40.0
    assert read_live_data["Res_Min"] == -40.0
    assert read_live_data["Res_Max"] == 215.0

    # Check write_add
    write_add = next((r for r in results if r["Label"] == "write_add"), None)
    assert write_add is not None
    assert write_add["Message_Name"] == "test_write_command"
    assert write_add["Action"] == "write"
    assert write_add["Req_Formula_ID"] == "FormulaID_0007"
    assert write_add["Req_Formula"] == "f(x)= a*x(HEX)+b"
    assert write_add["Req_a(Dec)"] == 1
    assert write_add["Req_b(Dec)"] == 0
    assert write_add["Res_Min"] is None  # Should be null for write actions
    assert write_add["Req_Sign"] is None  # Always null for write actions
    assert write_add["Req_Float_Point"] is None
    assert write_add["Req_Endian"] is None

    print("✓ Extraction logic tests passed")


def test_read_classification():
    """Test the new READ command classification system."""

    # Test flow data with different usage patterns
    flow_livedata = [
        {
            "action": "livedata",
            "content": "Current temperature: " + chr(36) + "engineTemp",
        }
    ]

    flow_compare = [
        {"action": "branch", "condition": "if " + chr(36) + "engineTemp > 80"}
    ]

    flow_hybrid = [
        {
            "action": "livedata",
            "content": "Current temperature: " + chr(36) + "engineTemp",
        },
        {"action": "branch", "condition": "if " + chr(36) + "engineTemp > 80"},
    ]

    flow_message = [
        {"action": "display", "content": "Status: " + chr(36) + "strEngineTemp"}
    ]

    # Test DEC type classifications
    conversion_linear = {"kind": "linear", "factor_m": 1, "offset_b": 0}

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_linear, flow_livedata
    )
    assert result == "read_DEC_livedata", f"Expected read_DEC_livedata, got {result}"

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_linear, flow_compare
    )
    assert result == "read_DEC_compare", f"Expected read_DEC_compare, got {result}"

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_linear, flow_hybrid
    )
    assert result == "read_DEC_hybrid", f"Expected read_DEC_hybrid, got {result}"

    # Test NON_DEC type classifications
    conversion_table = {"kind": "table"}

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_table, flow_livedata
    )
    assert (
        result == "read_NON_DEC_livedata"
    ), f"Expected read_NON_DEC_livedata, got {result}"

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_table, flow_compare
    )
    assert (
        result == "read_NON_DEC_compare"
    ), f"Expected read_NON_DEC_compare, got {result}"

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_table, flow_message
    )
    assert (
        result == "read_NON_DEC_message"
    ), f"Expected read_NON_DEC_message, got {result}"

    result = classify_read_item(
        "test_item", chr(36) + "engineTemp", conversion_table, flow_hybrid
    )
    assert (
        result == "read_NON_DEC_default"
    ), f"Expected read_NON_DEC_default, got {result}"

    print("✓ READ classification tests passed")


def main():
    """Run all tests."""
    print("Running tests for updated extract_command_data.py...")

    try:
        test_title_case_conversion()
        test_response_derivation()
        test_read_classification()
        test_extraction_with_sample_data()
        print(
            "\n🎉 All tests passed! The updated code correctly implements the prompt requirements."
        )

    except AssertionError as e:
        print(f"\n❌ Test failed: {e}")
        return False
    except Exception as e:
        print(f"\n💥 Unexpected error: {e}")
        return False

    return True


if __name__ == "__main__":
    main()
