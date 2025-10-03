#!/usr/bin/env python3

# Simple test to see what's happening in logical definitions extraction
import sys
import os

sys.path.append(".")

from data_extractor import DataExtractor


def debug_extraction():
    extractor = DataExtractor(
        word_path=None,
        excel_path=r"D:\Test\Chrysler\code\example\23eti_UDS_HCP_PN-54-08-001.xlsx",
        ecu_filter="HCP",
        processed_txt_path=r"d:\Test\Chrysler\code\example\23eti_UDS_RU_HCP_Cabin_Overheat_Lock_Reset_processed.txt",
    )

    # Parse the processed file and Excel
    extractor.parse_processed_file(extractor.processed_txt_path)
    extractor.parse_excel()

    # Add a test conversion for debugging
    from data_extractor import Conversion

    test_conversion = Conversion(
        kind="identical",
        id_=999,
        name="Test Conversion",
        units="",
        encoding_type="Unsigned",
    )
    extractor.conversions[999] = test_conversion

    print(f"Logical ID table entries: {len(extractor.logical_id_table)}")
    for logical_id, data in extractor.logical_id_table.items():
        print(f"  {logical_id}: {data}")

    print(f"\nXMIT table entries: {len(extractor.word_xmit_table)}")
    for xmit, data in extractor.word_xmit_table.items():
        print(f"  {xmit}: {data}")

    print(f"\nConversions found: {len(extractor.conversions)}")

    print(f"\nExcel sheets: {list(extractor.excel_sheets.keys())}")

    # Test normalization
    print("\nTesting XMIT normalization:")
    for xmit in extractor.word_xmit_table.keys():
        norm = extractor.normalize_xmit(xmit)
        print(f"  {xmit} -> {norm}")

        if norm:
            sheet_name = extractor.get_sheet_for_service(norm["service"])
            print(f"    -> Sheet: {sheet_name}")

            if sheet_name:
                block = extractor.find_excel_block(sheet_name, norm["identifier"])
                print(f"    -> Block found: {block is not None}")
                if block:
                    print(f"       Rows in block: {len(block.get('rows', []))}")
                    # Show first few rows
                    for i, row in enumerate(block.get("rows", [])[:3]):
                        print(f"         Row {i}: {row}")

    # Try to extract logical definitions with debug
    print("\nAttempting to extract logical definitions...")
    try:
        extractor.extract_logical_definitions()
        print(f"Logical definitions extracted: {len(extractor.logical_defs)}")
        for i, log_def in enumerate(extractor.logical_defs):
            print(
                f"  {i}: {log_def.label} (byte {log_def.byte_index}, bit {log_def.bit_index})"
            )
    except Exception as e:
        print(f"Error during extraction: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    debug_extraction()
