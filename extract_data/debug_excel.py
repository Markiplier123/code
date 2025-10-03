#!/usr/bin/env python3

import openpyxl
import re


def check_excel_file():
    try:
        workbook = openpyxl.load_workbook(
            r"d:\Test\Chrysler\code\SF_Template.xlsx", read_only=True
        )
        print("Excel sheets found:")
        for sheet_name in workbook.sheetnames:
            print(f"  - {sheet_name}")

        # Check "22 Read Data by ID" sheet for B526
        if "22 Read Data by ID" in workbook.sheetnames:
            sheet = workbook["22 Read Data by ID"]
            print(f"\nChecking '22 Read Data by ID' sheet for B526...")

            found_b526 = False
            for row_num, row in enumerate(sheet.iter_rows(values_only=True), 1):
                if row and len(row) > 1:
                    row_str = str(row)
                    if "B526" in row_str.upper():
                        print(f"  Row {row_num}: {row}")
                        found_b526 = True

            if not found_b526:
                print("  No B526 found in '22 Read Data by ID' sheet")

        workbook.close()

    except Exception as e:
        print(f"Error reading Excel file: {e}")


def test_normalize_xmit():
    print("\nTesting XMIT normalization:")

    # Test the normalize function logic
    def normalize_xmit(xmit: str):
        x = xmit.upper()

        # DID Read $22
        m = re.match(r"^22([0-9A-F]{4})$", x)
        if m:
            did = m.group(1)
            return {
                "service": "22",
                "identifier_type": "DID",
                "identifier": f"${did}",
            }

        # RoutineControl $31SF RID (handle both 2 and 4 digit RIDs)
        m = re.match(r"^31([0-9A-F]{2})([0-9A-F]{2,4})$", x)
        if m:
            subfunction = m.group(1)
            rid = m.group(2)
            return {
                "service": "31",
                "subfunction": subfunction,
                "identifier_type": "RID",
                "identifier": f"${rid}",
            }

        return None

    test_xmits = ["22B526", "31011303", "31031303"]
    for xmit in test_xmits:
        norm = normalize_xmit(xmit)
        print(f"  {xmit} -> {norm}")


if __name__ == "__main__":
    check_excel_file()
    test_normalize_xmit()
