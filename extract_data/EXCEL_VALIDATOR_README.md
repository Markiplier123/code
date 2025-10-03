# Excel Validator

A diagnostic tool to check if Excel files are readable and suitable for data extraction.

## Purpose

This module validates Excel files before attempting data extraction. It checks:
- File existence and size
- Workbook readability
- Worksheet availability
- Sheet contents and structure
- Identifies corruption or formatting issues

## Usage

### Command Line

```bash
# Basic usage
python excel_validator.py "path/to/file.xlsx"

# Example
python excel_validator.py "D:\Test\Chrysler\Actuator Calib\19eti_UDS_HVAC_PN-42-01-006.xlsx"
```

### As a Python Module

```python
from excel_validator import ExcelValidator, validate_excel_file

# Method 1: Quick validation
results = validate_excel_file("path/to/file.xlsx")
print(f"Valid: {results['is_valid']}")
print(f"Sheets: {results['sheet_names']}")

# Method 2: Full control
validator = ExcelValidator("path/to/file.xlsx")
results = validator.validate()

if validator.is_valid():
    print(f"Found {len(validator.get_sheet_names())} sheets")
    for sheet in validator.get_sheet_names():
        print(f"  - {sheet}")
else:
    print("Errors:")
    for error in validator.get_errors():
        print(f"  - {error}")
```

## Output

The validator provides detailed information:

### Valid Excel File
```
============================================================
EXCEL FILE VALIDATION
============================================================
File: D:\Test\file.xlsx

✓ File exists
✓ File size: 741,433 bytes (724.06 KB)
✓ Workbook loaded successfully
✓ Found 13 worksheet(s)
  - Visible: 13
  - Hidden: 0

------------------------------------------------------------
WORKSHEET DETAILS
------------------------------------------------------------

Sheet: 'Read Write Data'
  Dimensions: 11943 rows × 8 columns
  ✓ Contains data
  Sample (first 3 rows, first 5 columns):
    Row 1: ...
    Row 2: ...

============================================================
VALIDATION SUMMARY
============================================================
✓ Excel file is VALID and readable
```

### Invalid/Corrupted Excel File
```
============================================================
EXCEL FILE VALIDATION
============================================================
File: D:\Test\corrupted.xlsx

✓ File exists
✓ File size: 110,747 bytes (108.15 KB)
✓ Workbook loaded successfully
  ⚠ 23 warnings during load
✗ No worksheets found
  This file appears to be corrupted or empty

============================================================
VALIDATION SUMMARY
============================================================
✗ Excel file is INVALID or unreadable

Problems found:
  • No worksheets found in workbook

⚠ CRITICAL: No worksheets found!
  This will cause data extraction to fail.
  The file may be:
    - Corrupted
    - Saved in an incompatible format
    - Empty or improperly created
```

## Return Values

The `validate()` method returns a dictionary:

```python
{
    "file_exists": True/False,
    "file_readable": True/False,
    "file_size": 110747,  # bytes
    "has_worksheets": True/False,
    "worksheet_count": 13,
    "sheet_names": ["Sheet1", "Sheet2", ...],
    "hidden_sheets": [{"name": "Hidden1", "state": "hidden"}],
    "sheet_details": [
        {
            "name": "Sheet1",
            "max_row": 100,
            "max_col": 10,
            "has_data": True,
            "sample_data": [["A1", "B1", ...], ...]
        }
    ],
    "errors": ["Error message 1", ...],
    "warnings": ["Warning message 1", ...],
    "is_valid": True/False
}
```

## Integration with data_extractor.py

You can add validation to your extraction workflow:

```python
from excel_validator import ExcelValidator

# Before extraction
validator = ExcelValidator(excel_path)
results = validator.validate()

if not results["is_valid"]:
    print("ERROR: Excel file is invalid!")
    for error in results["errors"]:
        print(f"  - {error}")
    sys.exit(1)

# Proceed with extraction
extractor = DataExtractor(word_path, excel_path, ecu)
# ...
```

## Exit Codes

When run from command line:
- `0`: File is valid
- `1`: File is invalid or has errors

## Common Issues

### No Worksheets Found
**Cause:** File is corrupted, empty, or in incompatible format
**Solution:** Re-export the file from Excel or use a different source file

### File Contains Invalid Specification
**Cause:** Workbook metadata is malformed (non-critical warning)
**Solution:** Usually safe to ignore; file may still be usable

### Defined Names Cannot Be Located
**Cause:** Named ranges reference deleted sheets
**Solution:** Usually safe to ignore; doesn't affect data extraction

## Requirements

- Python 3.x
- openpyxl

Install dependencies:
```bash
pip install openpyxl
```
