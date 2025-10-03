"""
Batch Excel Validator
Validates multiple Excel files from command_file.txt or a directory
"""

import os
import re
import sys
from excel_validator import ExcelValidator


def extract_excel_paths_from_command_file(command_file_path: str) -> list:
    """
    Extract all unique Excel file paths from command_file.txt
    """
    excel_paths = set()

    with open(command_file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Pattern to match --excel "path" or --excel path
    pattern = r'--excel\s+"([^"]+)"|--excel\s+([^\s]+)'

    for match in re.finditer(pattern, content):
        excel_path = match.group(1) or match.group(2)
        if excel_path and excel_path.lower().endswith(".xlsx"):
            excel_paths.add(excel_path)

    return sorted(list(excel_paths))


def validate_multiple_files(excel_paths: list, verbose: bool = False):
    """
    Validate multiple Excel files and generate a summary report
    """
    print(f"\n{'='*80}")
    print(f"BATCH EXCEL VALIDATION")
    print(f"{'='*80}")
    print(f"Found {len(excel_paths)} Excel file(s) to validate\n")

    results = {
        "total": len(excel_paths),
        "valid": 0,
        "invalid": 0,
        "missing": 0,
        "details": [],
    }

    for i, excel_path in enumerate(excel_paths, 1):
        print(f"\n[{i}/{len(excel_paths)}] Validating: {os.path.basename(excel_path)}")
        print(f"Path: {excel_path}")

        validator = ExcelValidator(excel_path)

        if verbose:
            # Full validation output
            validation_result = validator.validate()
        else:
            # Quick validation
            validation_result = validator.validate()
            # Suppress detailed output in non-verbose mode
            if not validation_result["is_valid"]:
                print(f"  ✗ INVALID")
                for error in validation_result["errors"]:
                    print(f"    • {error}")
            else:
                print(f"  ✓ VALID - {validation_result['worksheet_count']} sheets")

        # Collect statistics
        if not validation_result["file_exists"]:
            results["missing"] += 1
            status = "MISSING"
        elif validation_result["is_valid"]:
            results["valid"] += 1
            status = "VALID"
        else:
            results["invalid"] += 1
            status = "INVALID"

        results["details"].append(
            {
                "path": excel_path,
                "filename": os.path.basename(excel_path),
                "status": status,
                "sheet_count": validation_result["worksheet_count"],
                "errors": validation_result["errors"],
                "warnings": validation_result["warnings"],
            }
        )

        print(f"{'-'*80}")

    # Print summary
    print(f"\n{'='*80}")
    print(f"VALIDATION SUMMARY")
    print(f"{'='*80}")
    print(f"Total files: {results['total']}")
    print(f"  ✓ Valid:   {results['valid']}")
    print(f"  ✗ Invalid: {results['invalid']}")
    print(f"  ⚠ Missing: {results['missing']}")

    # Show invalid files
    if results["invalid"] > 0:
        print(f"\n{'='*80}")
        print(f"INVALID FILES")
        print(f"{'='*80}")
        for detail in results["details"]:
            if detail["status"] == "INVALID":
                print(f"\n{detail['filename']}")
                print(f"  Path: {detail['path']}")
                print(f"  Issues:")
                for error in detail["errors"]:
                    print(f"    • {error}")

    # Show missing files
    if results["missing"] > 0:
        print(f"\n{'='*80}")
        print(f"MISSING FILES")
        print(f"{'='*80}")
        for detail in results["details"]:
            if detail["status"] == "MISSING":
                print(f"  • {detail['filename']}")

    print(f"\n{'='*80}\n")

    return results


def main():
    """Main entry point for batch validation"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Batch validate Excel files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Validate all Excel files from command_file.txt
  python batch_excel_validator.py --command-file command_file.txt
  
  # Validate specific files
  python batch_excel_validator.py --files "D:\Test\Chrysler\Actuator Calib\19eti_UDS_HVAC_PN-42-01-006.xlsx"
  
  # Validate with verbose output
  python batch_excel_validator.py --command-file command_file.txt --verbose
        """,
    )

    parser.add_argument(
        "--command-file", help="Path to command_file.txt containing Excel paths"
    )
    parser.add_argument(
        "--files", nargs="+", help="List of Excel file paths to validate"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show detailed validation output for each file",
    )

    args = parser.parse_args()

    excel_paths = []

    # Get Excel paths from command file
    if args.command_file:
        if not os.path.exists(args.command_file):
            print(f"Error: Command file not found: {args.command_file}")
            sys.exit(1)

        excel_paths.extend(extract_excel_paths_from_command_file(args.command_file))

    # Add manually specified files
    if args.files:
        excel_paths.extend(args.files)

    # Remove duplicates while preserving order
    seen = set()
    unique_paths = []
    for path in excel_paths:
        if path not in seen:
            seen.add(path)
            unique_paths.append(path)

    if not unique_paths:
        print("Error: No Excel files to validate")
        print("Use --command-file or --files to specify files")
        parser.print_help()
        sys.exit(1)

    # Validate all files
    results = validate_multiple_files(unique_paths, verbose=args.verbose)

    # Exit with error code if any files are invalid
    if results["invalid"] > 0 or results["missing"] > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
