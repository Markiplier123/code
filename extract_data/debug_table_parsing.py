import openpyxl
import re


def parse_size(size_str: str):
    """Parse size string like '1 [0]' -> {'bytes': 1, 'bits': 0}"""
    if not size_str:
        return {"bytes": 0, "bits": 0}

    match = re.match(r"(\d+)\s*\[(\d+)\]", str(size_str))
    if match:
        return {"bytes": int(match.group(1)), "bits": int(match.group(2))}

    try:
        return {"bytes": int(size_str), "bits": 0}
    except (ValueError, TypeError):
        return {"bytes": 0, "bits": 0}


wb = openpyxl.load_workbook(r"..\example\19eti_KWP_PCM-24-06-019.xlsx", data_only=True)
table_sheet = wb["Table Conversions"]

print("=== DEBUG: Parsing Table Conversions ===")
current_id = None
table_entries = []
target_id = 10270

for row_idx, row in enumerate(table_sheet.iter_rows(min_row=5), start=5):
    cells = [cell.value for cell in row]

    if cells[0] is not None:  # New conversion definition
        if current_id == target_id:
            print(f"  Finished parsing ID {current_id}, entries: {table_entries}")

        if current_id is not None and current_id != target_id:
            pass  # Skip storing non-target conversions

        try:
            id_val = cells[0]
            current_id = int(float(id_val)) if id_val else None
            if current_id == target_id:
                print(f"Row {row_idx}: Found target ID {current_id}")
                print(f"  cells: {cells[:8]}")
        except (ValueError, TypeError):
            current_id = None
            continue

        if current_id == target_id:
            current_name = cells[1] if cells[1] else ""
            size_str = cells[2] if cells[2] else ""
            size = parse_size(size_str) if size_str else {"bytes": 0, "bits": None}
            current_mask = cells[4] if len(cells) > 4 else ""
            current_min = cells[5] if len(cells) > 5 else ""
            current_max = cells[6] if len(cells) > 6 else ""
            table_entries = []
            print(f"  Name: {current_name}")
            print(f"  Size: {size_str} -> {size}")
            print(f"  Mask: {current_mask}, Min: {current_min}, Max: {current_max}")

    elif (
        current_id == target_id and len(cells) > 3 and cells[3]
    ):  # Table entry for our target
        print(f"Row {row_idx}: Table entry for ID {current_id}")
        print(f"  cells: {cells[:8]}")

        raw = None
        text = cells[3]

        # Try to find raw value in different columns
        # Check if cells[2] contains a hex-like value (for encoding names)
        if cells[2] and str(cells[2]).strip():
            raw_candidate = str(cells[2]).strip()
            print(f"    Checking cells[2]: {raw_candidate}")
            # If it looks like a hex value or number, use it
            if (
                raw_candidate.startswith("$")
                or raw_candidate.isdigit()
                or raw_candidate.lower()
                in ["false", "true", "default", "programming", "extended"]
            ):
                raw = raw_candidate
                print(f"    Using cells[2] as raw: {raw}")

        # If no raw value found yet, try other columns
        if raw is None:
            print(f"    No raw from cells[2], checking columns 5 and 6")
            # Check columns 5 (Min) and 6 (Max) for potential raw values
            for col_idx in [5, 6]:
                if (
                    len(cells) > col_idx
                    and cells[col_idx]
                    and str(cells[col_idx]).strip()
                ):
                    candidate = str(cells[col_idx]).strip()
                    print(f"    Checking cells[{col_idx}]: {candidate}")
                    if candidate.startswith("$") or candidate.isdigit():
                        raw = candidate
                        print(f"    Using cells[{col_idx}] as raw: {raw}")
                        break

        entry = {"raw": raw, "text": text}
        table_entries.append(entry)
        print(f"    Added entry: {entry}")

    elif current_id == target_id and cells[0] is not None:
        # Next conversion started, we're done with our target
        print(f"Final entries for ID {target_id}: {table_entries}")
        break

if current_id == target_id:
    print(f"Final entries for ID {target_id}: {table_entries}")
