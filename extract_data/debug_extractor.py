#!/usr/bin/env python3
"""
Debug version of data_extractor.py to diagnose missing logical definitions
"""
import re
from data_extractor import DataExtractor


class DebugDataExtractor(DataExtractor):
    def parse_logical_from_txt(self, text):
        """Parse logical definitions from processed text with debug output"""
        print("\n=== DEBUG: Parsing logical definitions from text ===")
        lines = text.split("\n")
        count = 0
        for line in lines:
            # Skip header line and empty lines
            if not line.strip() or (
                "ECU" in line and "Logical" in line and "XMIT" in line
            ):
                continue

            # Look for lines that contain pipe-separated data with ECU info
            if "|" in line and self.ecu_filter in line:
                print(f"Processing line: {line}")
                cells = [c.strip() for c in re.split(r"\s*\|\s*", line) if c.strip()]
                if len(cells) >= 6:
                    try:
                        ecu = cells[0]
                        logical_id = cells[1]
                        xmit = cells[2]
                        rx_tx = cells[3]
                        byte = int(cells[4])
                        bit = int(cells[5])

                        print(
                            f"  Parsed: ECU={ecu}, LogicalID={logical_id}, XMIT={xmit}, RX_TX={rx_tx}, Byte={byte}, Bit={bit}"
                        )

                        self.word_logical_table.setdefault(xmit, []).append(
                            {
                                "ecu": ecu,
                                "logical_id": logical_id,
                                "rx_tx": rx_tx,
                                "byte_index": byte,
                                "bit_index": bit,
                            }
                        )

                        # Also store by logical_id for easier lookup
                        self.logical_id_table[logical_id] = {
                            "ecu": ecu,
                            "xmit": xmit,
                            "rx_tx": rx_tx,
                            "byte_index": byte,
                            "bit_index": bit,
                        }
                        count += 1
                    except (ValueError, IndexError) as e:
                        print(f"  ERROR parsing line: {e}")
                        continue

        print(f"Total logical definitions parsed: {count}")
        print(f"Logical ID table contents: {list(self.logical_id_table.keys())}")
        print(f"Word logical table keys: {list(self.word_logical_table.keys())}")

    def extract_logical_definitions(self):
        """Extract logical definitions with debug output"""
        print(f"\n=== DEBUG: Extracting logical definitions ===")
        print(f"Processing {len(self.logical_id_table)} logical IDs")

        for logical_id, logical_data in self.logical_id_table.items():
            print(f"\nProcessing logical_id: {logical_id}")
            print(f"  Data: {logical_data}")

            if logical_data["rx_tx"] != "RX":
                print(f"  SKIPPED: Not RX (rx_tx={logical_data['rx_tx']})")
                continue  # Only process reads

            # Step 1: Get the XMIT for this logical ID
            xmit = logical_data["xmit"]
            print(f"  XMIT: {xmit}")

            # Step 2: Parse the XMIT to get service and identifier
            norm = self.normalize_xmit(xmit)
            if not norm:
                print(f"  SKIPPED: Could not normalize XMIT {xmit}")
                continue
            print(f"  Normalized: {norm}")

            # Step 3: Find the Excel sheet for this service
            sheet_name = self.get_sheet_for_service(norm["service"])
            if not sheet_name:
                print(f"  SKIPPED: No sheet found for service {norm['service']}")
                continue
            print(f"  Sheet: {sheet_name}")

            # Traditional approach: use byte/bit positions from logical_id_table
            target_byte = logical_data["byte_index"]
            target_bit = logical_data["bit_index"]
            print(f"  Target byte/bit: {target_byte}/{target_bit}")

            if target_byte is None or target_bit is None:
                print(f"  SKIPPED: Missing byte/bit info")
                continue

            # Find the identifier block in Excel
            block = self.find_excel_block(sheet_name, norm["identifier"])
            if not block:
                print(
                    f"  SKIPPED: No Excel block found for identifier {norm['identifier']} in sheet {sheet_name}"
                )
                continue
            print(f"  Found block with {len(block['rows'])} rows")

            # Find the specific Excel row that matches our byte/bit position
            matching_row = None
            for excel_row in block["rows"]:
                byte_bit = excel_row["byte_bit"]
                match = re.match(r"(\d+)\s*\[(\d+)\]", str(byte_bit))
                if match:
                    excel_byte = int(match.group(1))
                    excel_bit = int(match.group(2))
                else:
                    try:
                        excel_byte = int(str(byte_bit))
                        excel_bit = 0
                    except (ValueError, TypeError):
                        continue

                print(
                    f"    Checking row: byte_bit={byte_bit} -> excel_byte={excel_byte}, excel_bit={excel_bit}"
                )
                if excel_byte == target_byte and excel_bit == target_bit:
                    if excel_row["conv_id"] is not None:  # Must have a conversion
                        matching_row = excel_row
                        print(f"    MATCHED: {excel_row}")
                        break  # Take the first matching row
                    else:
                        print(f"    NO CONVERSION ID for matching row")

            if not matching_row:
                print(f"  SKIPPED: No matching row found")
                continue

            # Step 5: Create the logical definition
            conv_id = matching_row["conv_id"]
            conversion = self.conversions.get(conv_id)
            if not conversion:
                print(f"  SKIPPED: No conversion found for conv_id {conv_id}")
                continue
            print(f"  Found conversion: {conversion.name}")

            size = self.parse_size(matching_row["size_str"])

            # Prefer Excel column conv_type over heuristic inference
            excel_dtype = (matching_row.get("conv_type") or "").strip()
            if excel_dtype:
                data_type = excel_dtype
            else:
                data_type = self.infer_data_type(conversion.kind, conversion)

            print(f"  SUCCESS: Creating logical definition for {logical_id}")
            print(f"    Label: {matching_row['label']}")
            print(f"    Conversion: {conversion.name}")
            print(f"    Data type: {data_type}")
            print(f"    Size: {size}")

            # Don't actually create the objects, just show the debug info
            continue


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Debug data extractor")
    parser.add_argument("--processed", required=True, help="Processed text file")
    parser.add_argument("--excel", required=True, help="Excel file")
    parser.add_argument("--ecu", default="PCM", help="ECU filter")

    args = parser.parse_args()

    extractor = DebugDataExtractor(None, args.excel, args.ecu, args.processed)
    extractor.parse_processed_file(args.processed)
    extractor.parse_excel()
    extractor.extract_logical_definitions()
