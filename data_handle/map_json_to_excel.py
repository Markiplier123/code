import json, os
from typing import Any, List, Dict, Tuple
from openpyxl import load_workbook
from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.styles import Font

# Get the parent directory path
PARENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

INPUT_JSON = os.path.join(PARENT_DIR, "extracted_command_data.json")
TEMPLATE_XLSX_CANDIDATES = [
    os.path.join(PARENT_DIR, "SF_Template.xlsx"),
    os.path.join(PARENT_DIR, "SF_Template_ex.xlsx"),
]
OUTPUT_XLSX = os.path.join(PARENT_DIR, "SF_Mapped_Output.xlsx")
DATA_SHEET_NAME = "Data"
HEADER_ROW = 2
START_ROW = 5

# Green font for N/A text
NA_FONT = Font(color="00B050")


def _normalize_value(v: Any) -> Any:
    if v is None:
        return "N/A"
    if isinstance(v, float):
        try:
            if v != v:
                return "N/A"
        except Exception:
            pass
        return v
    if isinstance(v, (list, dict)):
        try:
            s = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
            return s if s.strip() else "N/A"
        except Exception:
            return "N/A"
    s = str(v)
    if s.strip() == "" or s.strip().lower() in {"n/a", "na", "null", "none"}:
        return "N/A"
    return v


def _load_template(path_candidates: List[str]) -> Tuple[Workbook, str]:
    last_err = None
    for p in path_candidates:
        if os.path.exists(p):
            try:
                wb = load_workbook(p)
                return wb, p
            except Exception as e:
                last_err = e
    raise FileNotFoundError(
        f"Could not open any template from candidates: {path_candidates}. Last error: {last_err!r}"
    )


def _get_headers(ws: Worksheet, header_row: int) -> List[Tuple[int, str]]:
    headers: List[Tuple[int, str]] = []
    max_col = ws.max_column
    for col in range(1, max_col + 1):
        val = ws.cell(row=header_row, column=col).value
        if val is None:
            continue
        key = str(val).strip()
        if key:
            headers.append((col, key))
    if not headers:
        raise ValueError(f"No headers found on row {header_row}.")
    return headers


def map_json_to_excel(
    json_path: str = INPUT_JSON,
    template_candidates: List[str] = TEMPLATE_XLSX_CANDIDATES,
    output_path: str = OUTPUT_XLSX,
    data_sheet: str = DATA_SHEET_NAME,
    header_row: int = HEADER_ROW,
    start_row: int = START_ROW,
) -> str:
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("JSON root must be a list of objects.")

    wb, tmpl_path = _load_template(template_candidates)

    if data_sheet not in wb.sheetnames:
        raise KeyError(f"Worksheet '{data_sheet}' not found in template '{tmpl_path}'.")
    ws: Worksheet = wb[data_sheet]

    headers = _get_headers(ws, header_row)
    header_to_col = {hdr: col for col, hdr in headers}

    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        target_row = start_row + idx
        for col, _hdr in headers:
            cell = ws.cell(row=target_row, column=col, value="N/A")
            # Apply green text color to N/A cells
            cell.font = NA_FONT
        for key, col in header_to_col.items():
            if key in item:
                value = _normalize_value(item.get(key))
                cell = ws.cell(row=target_row, column=col, value=value)
                # If the normalized value is still N/A, keep the green text color
                if value == "N/A":
                    cell.font = NA_FONT
                else:
                    # Use default font for non-N/A values
                    cell.font = Font()
            # Special logic: if the header is Message_Type, always fill "Command"
            elif key == "Message_Type":
                cell = ws.cell(row=target_row, column=col, value="Command")
                # Use default font since this is not N/A
                cell.font = Font()
            # Special logic: if the header is Note, leave it blank
            elif key == "Note":
                cell = ws.cell(row=target_row, column=col, value="")
                # Use default font for blank cells
                cell.font = Font()

    wb.save(output_path)
    return output_path


if __name__ == "__main__":
    print(map_json_to_excel())
