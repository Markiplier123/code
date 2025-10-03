"""
Excel Validator Module
Checks if an Excel file is readable and provides diagnostic information
Uses xlwings as primary library with openpyxl as fallback
"""

import os
import sys
import warnings
from typing import Dict, List, Any, Optional

# Try to import xlwings first, fall back to openpyxl
try:
    import xlwings as xw

    XLWINGS_AVAILABLE = True
except ImportError:
    XLWINGS_AVAILABLE = False
    print("Warning: xlwings not available, falling back to openpyxl")

try:
    import openpyxl

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

if not XLWINGS_AVAILABLE and not OPENPYXL_AVAILABLE:
    raise ImportError(
        "Neither xlwings nor openpyxl is installed. Please install at least one: pip install xlwings openpyxl"
    )


class ExcelValidator:
    """Validates Excel files for data extraction"""

    def __init__(self, excel_path: str, prefer_xlwings: bool = True):
        self.excel_path = excel_path
        self.workbook = None
        self.prefer_xlwings = prefer_xlwings and XLWINGS_AVAILABLE
        self.library_used = None  # Will be set to 'xlwings' or 'openpyxl'
        self.validation_results = {
            "file_exists": False,
            "file_readable": False,
            "file_size": 0,
            "has_worksheets": False,
            "worksheet_count": 0,
            "sheet_names": [],
            "hidden_sheets": [],
            "sheet_details": [],
            "errors": [],
            "warnings": [],
            "is_valid": False,
            "library_used": None,
        }

    def validate(self) -> Dict[str, Any]:
        """
        Perform comprehensive validation of the Excel file
        Returns a dictionary with validation results
        """
        print(f"\n{'='*60}")
        print(f"EXCEL FILE VALIDATION")
        print(f"{'='*60}")
        print(f"File: {self.excel_path}\n")

        try:
            # Check 1: File exists
            self._check_file_exists()
            if not self.validation_results["file_exists"]:
                return self.validation_results

            # Check 2: File size
            self._check_file_size()

            # Check 3: Load workbook
            self._load_workbook()
            if not self.validation_results["file_readable"]:
                return self.validation_results

            # Check 4: Worksheets
            self._check_worksheets()

            # Check 5: Sheet details
            if self.validation_results["has_worksheets"]:
                self._analyze_sheets()

            # Determine overall validity
            self.validation_results["is_valid"] = (
                self.validation_results["file_exists"]
                and self.validation_results["file_readable"]
                and self.validation_results["has_worksheets"]
            )

            # Print summary
            self._print_summary()

            return self.validation_results

        finally:
            # Clean up xlwings resources
            if self.library_used == "xlwings" and self.workbook:
                try:
                    app = self.workbook.app
                    self.workbook.close()
                    app.quit()
                except:
                    pass

    def _check_file_exists(self):
        """Check if file exists"""
        if os.path.exists(self.excel_path):
            self.validation_results["file_exists"] = True
            print(f"✓ File exists")
        else:
            self.validation_results["file_exists"] = False
            self.validation_results["errors"].append("File does not exist")
            print(f"✗ File does not exist")

    def _check_file_size(self):
        """Check file size"""
        try:
            size = os.path.getsize(self.excel_path)
            self.validation_results["file_size"] = size
            size_kb = size / 1024
            print(f"✓ File size: {size:,} bytes ({size_kb:.2f} KB)")

            if size == 0:
                self.validation_results["errors"].append("File is empty (0 bytes)")
                print(f"  ⚠ Warning: File is empty")
        except Exception as e:
            self.validation_results["errors"].append(f"Cannot read file size: {e}")
            print(f"✗ Cannot read file size: {e}")

    def _load_workbook(self):
        """Try to load the workbook"""
        # Try xlwings first if available and preferred
        if self.prefer_xlwings and XLWINGS_AVAILABLE:
            try:
                with warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter("always")

                    # Use xlwings to open workbook (read-only, no visible Excel)
                    app = xw.App(visible=False, add_book=False)
                    try:
                        self.workbook = app.books.open(
                            self.excel_path, read_only=True, update_links=False
                        )
                        self.library_used = "xlwings"

                        # Collect warnings
                        for warning in w:
                            warning_msg = str(warning.message)
                            self.validation_results["warnings"].append(warning_msg)

                        self.validation_results["file_readable"] = True
                        self.validation_results["library_used"] = "xlwings"
                        print(f"✓ Workbook loaded successfully (using xlwings)")

                        if self.validation_results["warnings"]:
                            print(
                                f"  ⚠ {len(self.validation_results['warnings'])} warnings during load:"
                            )
                            for warn in self.validation_results["warnings"][:3]:
                                print(f"    - {warn[:100]}")
                            if len(self.validation_results["warnings"]) > 3:
                                print(
                                    f"    ... and {len(self.validation_results['warnings']) - 3} more"
                                )

                        return  # Success with xlwings

                    except Exception as e:
                        # Close app if it was opened
                        try:
                            app.quit()
                        except:
                            pass
                        raise e

            except Exception as e:
                print(f"  ⚠ xlwings failed: {e}")
                if OPENPYXL_AVAILABLE:
                    print(f"  → Trying openpyxl...")
                else:
                    self.validation_results["file_readable"] = False
                    self.validation_results["errors"].append(
                        f"Cannot load workbook with xlwings: {e}"
                    )
                    print(f"✗ Cannot load workbook: {e}")
                    return

        # Fall back to openpyxl
        if OPENPYXL_AVAILABLE:
            try:
                # Suppress openpyxl warnings during validation
                with warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter("always")

                    self.workbook = openpyxl.load_workbook(
                        self.excel_path,
                        read_only=False,
                        keep_vba=False,
                        data_only=False,
                    )
                    self.library_used = "openpyxl"

                    # Collect warnings
                    for warning in w:
                        warning_msg = str(warning.message)
                        self.validation_results["warnings"].append(warning_msg)

                self.validation_results["file_readable"] = True
                self.validation_results["library_used"] = "openpyxl"
                print(f"✓ Workbook loaded successfully (using openpyxl)")

                if self.validation_results["warnings"]:
                    print(
                        f"  ⚠ {len(self.validation_results['warnings'])} warnings during load:"
                    )
                    for warn in self.validation_results["warnings"][:3]:  # Show first 3
                        print(f"    - {warn[:100]}")
                    if len(self.validation_results["warnings"]) > 3:
                        print(
                            f"    ... and {len(self.validation_results['warnings']) - 3} more"
                        )

            except Exception as e:
                self.validation_results["file_readable"] = False
                self.validation_results["errors"].append(f"Cannot load workbook: {e}")
                print(f"✗ Cannot load workbook: {e}")
        else:
            self.validation_results["file_readable"] = False
            self.validation_results["errors"].append("No Excel library available")
            print(f"✗ No Excel library available")

    def _check_worksheets(self):
        """Check for worksheets"""
        if not self.workbook:
            return

        try:
            if self.library_used == "xlwings":
                # xlwings API
                sheet_names = [sheet.name for sheet in self.workbook.sheets]
                self.validation_results["sheet_names"] = sheet_names
                self.validation_results["worksheet_count"] = len(sheet_names)

                # xlwings doesn't easily expose hidden sheets, so we just count visible ones
                hidden_sheets = []
                all_sheets = sheet_names

            else:
                # openpyxl API
                sheet_names = self.workbook.sheetnames
                self.validation_results["sheet_names"] = sheet_names
                self.validation_results["worksheet_count"] = len(sheet_names)

                # Check all sheets (including hidden)
                all_sheets = []
                hidden_sheets = []

                for sheet in self.workbook._sheets:
                    all_sheets.append(sheet.title)
                    if sheet.sheet_state != "visible":
                        hidden_sheets.append(
                            {"name": sheet.title, "state": sheet.sheet_state}
                        )

            self.validation_results["hidden_sheets"] = hidden_sheets

            if len(all_sheets) > 0:
                self.validation_results["has_worksheets"] = True
                print(f"✓ Found {len(all_sheets)} worksheet(s)")
                print(f"  - Visible: {len(sheet_names)}")
                if hidden_sheets:
                    print(f"  - Hidden: {len(hidden_sheets)}")
            else:
                self.validation_results["has_worksheets"] = False
                self.validation_results["errors"].append(
                    "No worksheets found in workbook"
                )
                print(f"✗ No worksheets found")
                print(f"  This file appears to be corrupted or empty")

        except Exception as e:
            self.validation_results["errors"].append(f"Error checking worksheets: {e}")
            print(f"✗ Error checking worksheets: {e}")

    def _analyze_sheets(self):
        """Analyze each worksheet in detail"""
        print(f"\n{'-'*60}")
        print(f"WORKSHEET DETAILS")
        print(f"{'-'*60}")

        for sheet_name in self.validation_results["sheet_names"]:
            try:
                if self.library_used == "xlwings":
                    # xlwings API
                    ws = self.workbook.sheets[sheet_name]

                    # Get used range
                    used_range = ws.used_range
                    if used_range:
                        max_row = used_range.last_cell.row
                        max_col = used_range.last_cell.column
                    else:
                        max_row = 0
                        max_col = 0

                    # Get sample data
                    sample_data = []
                    if max_row > 0 and max_col > 0:
                        for row in range(1, min(4, max_row + 1)):  # First 3 rows
                            row_data = []
                            for col in range(1, min(6, max_col + 1)):  # First 5 columns
                                try:
                                    cell_value = ws.range((row, col)).value
                                    row_data.append(
                                        str(cell_value)[:20] if cell_value else ""
                                    )
                                except:
                                    row_data.append("")
                            sample_data.append(row_data)
                else:
                    # openpyxl API
                    ws = self.workbook[sheet_name]

                    # Get sheet dimensions
                    max_row = ws.max_row
                    max_col = ws.max_column

                    # Get sample data
                    sample_data = []
                    if max_row > 0 and max_col > 0:
                        for row in range(1, min(4, max_row + 1)):  # First 3 rows
                            row_data = []
                            for col in range(1, min(6, max_col + 1)):  # First 5 columns
                                cell_value = ws.cell(row, col).value
                                row_data.append(
                                    str(cell_value)[:20] if cell_value else ""
                                )
                            sample_data.append(row_data)

                sheet_info = {
                    "name": sheet_name,
                    "max_row": max_row,
                    "max_col": max_col,
                    "has_data": max_row > 0 and max_col > 0,
                    "sample_data": sample_data,
                }

                self.validation_results["sheet_details"].append(sheet_info)

                # Print sheet info
                print(f"\nSheet: '{sheet_name}'")
                print(f"  Dimensions: {max_row} rows × {max_col} columns")

                if sheet_info["has_data"]:
                    print(f"  ✓ Contains data")
                    print(f"  Sample (first 3 rows, first 5 columns):")
                    for i, row in enumerate(sample_data, 1):
                        row_str = " | ".join(f"{cell[:15]:15}" for cell in row[:5])
                        print(f"    Row {i}: {row_str}")
                else:
                    print(f"  ⚠ Empty sheet")

            except Exception as e:
                error_msg = f"Error analyzing sheet '{sheet_name}': {e}"
                self.validation_results["errors"].append(error_msg)
                print(f"  ✗ Error: {e}")

    def _print_summary(self):
        """Print validation summary"""
        print(f"\n{'='*60}")
        print(f"VALIDATION SUMMARY")
        print(f"{'='*60}")

        if self.validation_results["is_valid"]:
            print(f"✓ Excel file is VALID and readable")
            if self.library_used:
                print(f"  (Using: {self.library_used})")
            print(f"\nFile can be used for data extraction:")
            print(
                f"  - {self.validation_results['worksheet_count']} worksheet(s) available"
            )
            print(
                f"  - Sheet names: {', '.join(self.validation_results['sheet_names'])}"
            )
        else:
            print(f"✗ Excel file is INVALID or unreadable")
            if self.library_used:
                print(f"  (Attempted with: {self.library_used})")
            print(f"\nProblems found:")
            for error in self.validation_results["errors"]:
                print(f"  • {error}")

            if not self.validation_results["has_worksheets"]:
                print(f"\n⚠ CRITICAL: No worksheets found!")
                print(f"  This will cause data extraction to fail.")
                print(f"  The file may be:")
                print(f"    - Corrupted")
                print(f"    - Saved in an incompatible format")
                print(f"    - Empty or improperly created")

        if self.validation_results["warnings"]:
            print(f"\nWarnings ({len(self.validation_results['warnings'])}):")
            for warn in self.validation_results["warnings"][:5]:
                print(f"  ⚠ {warn[:100]}")
            if len(self.validation_results["warnings"]) > 5:
                print(f"  ... and {len(self.validation_results['warnings']) - 5} more")

        print(f"{'='*60}\n")

    def get_sheet_names(self) -> List[str]:
        """Get list of visible sheet names"""
        return self.validation_results["sheet_names"]

    def is_valid(self) -> bool:
        """Check if Excel file is valid for data extraction"""
        return self.validation_results["is_valid"]

    def get_errors(self) -> List[str]:
        """Get list of errors"""
        return self.validation_results["errors"]

    def get_warnings(self) -> List[str]:
        """Get list of warnings"""
        return self.validation_results["warnings"]


def validate_excel_file(excel_path: str) -> Dict[str, Any]:
    """
    Convenience function to validate an Excel file

    Args:
        excel_path: Path to Excel file

    Returns:
        Dictionary with validation results
    """
    validator = ExcelValidator(excel_path)
    return validator.validate()


def main():
    """Command-line interface for Excel validation"""
    if len(sys.argv) < 2:
        print("Usage: python excel_validator.py <path_to_excel_file>")
        print("\nExample:")
        print('  python excel_validator.py "D:\\Test\\file.xlsx"')
        sys.exit(1)

    excel_path = sys.argv[1]

    # Validate the file
    validator = ExcelValidator(excel_path)
    results = validator.validate()

    # Exit with appropriate code
    sys.exit(0 if results["is_valid"] else 1)


if __name__ == "__main__":
    main()
