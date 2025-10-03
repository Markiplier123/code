# data_extractor.py
# Python project to extract command data from Word procedure and Excel database
# Based on the logic described in merged_data_extraction_prompt_v3.txt
# Outputs JSON in the specified format
# Dependencies: python-docx, xlwings, comtypes, PyPDF2
# Usage: python data_extractor.py --word path/to/word.docx --excel path/to/excel.xlsx --ecu PCM

import argparse
from datetime import datetime, timezone
from functools import wraps
import json
import os
import re
import time
from typing import Dict, List, Any, Optional
from docx import Document
import xlwings as xw

# Import the preprocessing modules
try:
    from word_to_txt import DocxTableExtractor
    from text_processor import TextProcessor

    PREPROCESSING_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Preprocessing modules not available: {e}")
    print("Falling back to original Word parsing methods.")
    PREPROCESSING_AVAILABLE = False
    DocxTableExtractor = None
    TextProcessor = None


def retry_on_com_error(max_retries=3, delay=2, backoff=2):
    """Decorator to retry xlwings operations on COM errors"""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            retries = 0
            current_delay = delay

            while retries < max_retries:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    error_msg = str(e)
                    # Check for RPC/COM errors
                    if (
                        "RPC server is unavailable" in error_msg
                        or "com_error" in error_msg
                        or "pywintypes" in str(type(e))
                    ):
                        retries += 1
                        if retries >= max_retries:
                            print(
                                f"\nERROR: Failed after {max_retries} attempts: {error_msg}"
                            )
                            print("Possible causes:")
                            print("  - Excel process crashed or became unresponsive")
                            print("  - Excel was closed manually during processing")
                            print("  - Antivirus software blocked COM operations")
                            print("  - Large file caused memory issues")
                            print(
                                "\nPlease try: Restart Excel, close all instances, check file integrity"
                            )
                            raise

                        print(
                            f"\nWarning: COM error occurred (attempt {retries}/{max_retries}): {error_msg}"
                        )
                        print(f"Retrying in {current_delay} seconds...")
                        time.sleep(current_delay)
                        current_delay *= backoff
                    else:
                        # Not a COM error, raise immediately
                        raise

            return func(*args, **kwargs)

        return wrapper

    return decorator


class Qualifier:
    """Represents a qualifier with ID and pattern from Qualifiers sheet"""

    def __init__(self, kind: str, id_: Optional[int], pattern: str):
        self.kind = kind
        self.id = id_
        self.pattern = pattern

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "id": self.id,
            "pattern": self.pattern,
        }


class Conversion:
    def __init__(self, kind: str, id_: Optional[int], name: str, **kwargs):
        self.kind = kind
        self.id = id_
        self.name = name
        self.units = kwargs.get("units", "")
        self.factor_m = kwargs.get("factor_m")
        self.offset_b = kwargs.get("offset_b")
        self.mask = kwargs.get("mask")
        self.min_hex = kwargs.get("min_hex")
        self.max_hex = kwargs.get("max_hex")
        self.raw_min = kwargs.get("raw_min", "")
        self.raw_max = kwargs.get("raw_max", "")
        self.scaled_min = kwargs.get("scaled_min")
        self.scaled_max = kwargs.get("scaled_max")
        self.table = kwargs.get("table")
        self.length_type = kwargs.get("length_type", "")
        self.min_length = kwargs.get("min_length")
        self.max_length = kwargs.get("max_length")
        self.encoding_type = kwargs.get("encoding_type", "")
        self.sign = kwargs.get("sign", "")
        self.decimal_places = kwargs.get("decimal_places")

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "kind": self.kind,
            "id": self.id,
            "name": self.name,
            "units": self.units,
            "mask": self.mask,
            "min_hex": self.min_hex,
            "max_hex": self.max_hex,
            "raw_min": self.raw_min,
            "raw_max": self.raw_max,
            "length_type": self.length_type,
            "min_length": self.min_length,
            "max_length": self.max_length,
            "encoding_type": self.encoding_type,
            "sign": self.sign,
            "decimal_places": self.decimal_places,
        }
        if self.kind == "linear":
            d.update(
                {
                    "factor_m": self.factor_m,
                    "offset_b": self.offset_b,
                    "scaled_min": self.scaled_min,
                    "scaled_max": self.scaled_max,
                }
            )
        elif self.kind == "table":
            d["table"] = self.table
        return {k: v for k, v in d.items() if v is not None}


class LogicalDefinition:
    def __init__(
        self,
        ecu: str,
        xmit: str,
        identifier_type: str,
        identifier: str,
        label: str,
        rx_tx: str,
        byte_index: int,
        bit_index: int,
        size_bytes: int,
        size_bits: Optional[int],
        data_type: str,
        conversion: Conversion,
        source_trace: Dict[str, str],
        qualifier: bool = False,
        qualifier_obj: Optional["Qualifier"] = None,
        bit_field: Optional[bool] = None,
    ):
        self.ecu = ecu
        self.xmit = xmit
        self.identifier_type = identifier_type
        self.identifier = identifier
        self.label = label
        self.rx_tx = rx_tx
        self.byte_index = byte_index
        self.bit_index = bit_index
        self.size_bytes = size_bytes
        self.size_bits = size_bits
        self.data_type = data_type
        self.conversion = conversion
        self.source_trace = source_trace
        self.qualifier = qualifier
        self.qualifier_obj = qualifier_obj
        # Determine if this is a bit-level field
        if bit_field is not None:
            self.bit_field = bit_field
        else:
            # Auto-detect: bit field if size_bits > 0 and size_bits < 8, or if size_bytes == 0
            self.bit_field = (
                size_bits is not None and size_bits > 0 and size_bits < 8
            ) or (size_bytes == 0 and size_bits is not None and size_bits > 0)

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "ecu": self.ecu,
            "xmit": self.xmit,
            "identifier_type": self.identifier_type,
            "identifier": self.identifier,
            "label": self.label,
            "rx_tx": self.rx_tx,
            "byte_index": self.byte_index,
            "bit_index": self.bit_index,
            "size_bytes": self.size_bytes,
            "size_bits": self.size_bits,
            "data_type": self.data_type,
            "bit_field": self.bit_field,
        }
        # Add qualifier object before conversion if present
        if self.qualifier_obj:
            result["qualifier"] = self.qualifier_obj.to_dict()

        result["conversion"] = self.conversion.to_dict()
        result["source_trace"] = self.source_trace
        return result


class XmitDefinition:
    def __init__(
        self,
        ecu: str,
        xmit: str,
        service: str,
        subfunction: Optional[str],
        identifier_type: str,
        identifier: str,
        purpose: str,
        positive_response_prefix: str,
        io_control: Optional[Dict[str, str]],
        source_trace: Dict[str, str],
        **kwargs,
    ):
        self.ecu = ecu
        self.xmit = xmit
        self.service = service
        self.subfunction = subfunction
        self.identifier_type = identifier_type
        self.identifier = identifier
        self.purpose = purpose
        self.positive_response_prefix = positive_response_prefix.replace(
            "$", ""
        ).upper()  # No $ or spaces
        self.io_control = io_control
        self.source_trace = source_trace
        self.label = kwargs.get("label")
        self.rx_tx = kwargs.get("rx_tx")
        self.byte_index = kwargs.get("byte_index")
        self.bit_index = kwargs.get("bit_index")
        self.size_bytes = kwargs.get("size_bytes")
        self.size_bits = kwargs.get("size_bits")
        self.data_type = kwargs.get("data_type")
        self.conversion = kwargs.get("conversion")
        self.value_to_write_variable = kwargs.get("value_to_write_variable", "")
        self.payload_hex = kwargs.get("payload_hex")
        self.xmit_full = kwargs.get("xmit_full")

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "ecu": self.ecu,
            "xmit": self.xmit,
            "service": self.service,
            "subfunction": self.subfunction,
            "identifier_type": self.identifier_type,
            "identifier": self.identifier,
            "purpose": self.purpose,
            "positive_response_prefix": self.positive_response_prefix,
            "io_control": self.io_control,
            "source_trace": self.source_trace,
            "value_to_write_variable": self.value_to_write_variable,
        }
        if self.payload_hex:
            d["payload_hex"] = self.payload_hex
        if self.xmit_full:
            d["xmit_full"] = self.xmit_full
        if self.label:
            d["label"] = self.label
            d["rx_tx"] = self.rx_tx
            d["byte_index"] = self.byte_index
            d["bit_index"] = self.bit_index
            d["size_bytes"] = self.size_bytes
            d["size_bits"] = self.size_bits
            d["data_type"] = self.data_type
            d["conversion"] = self.conversion.to_dict() if self.conversion else None
        return {k: v for k, v in d.items() if v is not None}


class DataExtractor:
    def __init__(
        self,
        word_path: str,
        excel_path: str,
        ecu_filter: str,
        processed_txt_path: Optional[str] = None,
    ):
        self.word_path = word_path
        self.excel_path = excel_path
        self.ecu_filter = ecu_filter
        self.processed_txt_path = (
            processed_txt_path  # Optional direct path to processed file
        )
        self.logical_defs: List[LogicalDefinition] = []
        self.xmit_defs: List[XmitDefinition] = []
        self.conversions: Dict[int, Conversion] = {}
        self.word_logical_table = {}
        self.word_xmit_table = {}
        self.excel_sheets = {}
        self.excel_app = None  # xlwings App instance
        self.excel_wb = None  # xlwings Workbook instance
        self.variables = {}  # For resolving $var from Word
        self.procedure_writes = (
            {}
        )  # xmit -> [{"payload_hex": "FF", "value_to_write_variable": "$myVar"}]
        self.logical_id_table = (
            {}
        )  # logical_id -> {ecu, xmit, rx_tx, byte_index, bit_index}
        self.qualifier_xmits = (
            set()
        )  # Set of (xmit, byte_index, bit_index) tuples that are qualifiers
        self.qualifier_patterns = (
            {}
        )  # Map of (xmit, byte, bit) -> {id: int, pattern: str}
        self.qualifying_services_summary = (
            []
        )  # List of qualifying com services from Qualifiers sheet summary table
        # Set folder path based on available file paths
        if word_path:
            self.folder_path = os.path.dirname(word_path)
        elif processed_txt_path:
            self.folder_path = os.path.dirname(processed_txt_path)
        else:
            self.folder_path = ""

    def run(self) -> Dict[str, Any]:
        # If direct processed text path is provided, use it
        if self.processed_txt_path and os.path.exists(self.processed_txt_path):
            print(f"Using provided processed file: {self.processed_txt_path}")
            self.parse_processed_file(self.processed_txt_path)
        else:
            # Try to use existing processed file first
            if not self.try_existing_processed_file():
                # If no existing processed file, try preprocessing
                if not self.preprocess_word():
                    # If preprocessing fails, fall back to original Word parsing
                    self.parse_word()

        # Open Excel once and keep it open for all parsing operations
        try:
            self.open_excel()
            self.parse_excel()
            self.parse_qualifiers()  # Parse qualifier sheet to identify qualifiers
            self.extract_logical_definitions()  # Also needs Excel access
            self.extract_xmit_definitions()  # Also needs Excel access

        finally:
            self.close_excel()  # Always close Excel, even if errors occur

        # Create aggregated bit field entries after all individual bit fields are extracted
        print("\n" + "=" * 60)
        print("CREATING AGGREGATED BIT FIELD ENTRIES")
        print("=" * 60)
        aggregated_bit_fields = self.create_aggregated_bit_fields()

        # Add aggregated entries to logical_defs
        for agg_def in aggregated_bit_fields:
            self.logical_defs.append(agg_def)

        print(f"\nTotal logical definitions: {len(self.logical_defs)}")
        print(
            f"  - Individual bit fields: {sum(1 for ld in self.logical_defs if ld.bit_field and 'group of bits' not in ld.label)}"
        )
        print(
            f"  - Aggregated bit fields: {sum(1 for ld in self.logical_defs if ld.bit_field and 'group of bits' in ld.label)}"
        )
        print(
            f"  - Non-bit fields: {sum(1 for ld in self.logical_defs if not ld.bit_field)}"
        )

        self.dedup_cross_category()
        return self.build_output_json()

    def parse_processed_file(self, processed_path: str):
        """Parse a processed text file directly"""
        try:
            with open(processed_path, "r", encoding="utf-8") as f:
                processed_text = f.read()

            # Parse sections separated by '-----\n'
            sections = re.split(r"\n-----+\n", processed_text)

            # First pass: Parse logical and XMIT definitions to build lookup tables
            for section in sections:
                section = section.strip()
                if "Logical Definitions" in section:
                    self.parse_logical_from_txt(section)
                elif "XMIT Definitions" in section:
                    self.parse_xmit_from_txt(section)

            # Second pass: Parse procedure sections (depends on logical_id_table)
            for section in sections:
                section = section.strip()
                if (
                    section
                    and "Logical Definitions" not in section
                    and "XMIT Definitions" not in section
                ):
                    # This is likely the procedure section
                    self.parse_procedure_from_txt(section)

            print("Successfully parsed processed file")
        except Exception as e:
            print(f"Error parsing processed file: {e}")
            raise

    def try_existing_processed_file(self) -> bool:
        """Try to use an existing processed text file"""
        # Skip if no word_path provided
        if not self.word_path:
            return False

        # Check for processed file in the same directory
        txt_filename = (
            os.path.splitext(os.path.basename(self.word_path))[0] + "_processed.txt"
        )
        processed_path = os.path.join(self.folder_path, txt_filename)

        if os.path.exists(processed_path):
            print(f"Found existing processed file: {processed_path}")
            try:
                with open(processed_path, "r", encoding="utf-8") as f:
                    processed_text = f.read()

                # Parse sections separated by '-----\n'
                sections = re.split(r"\n-----+\n", processed_text)
                for section in sections:
                    section = section.strip()
                    if "Logical Definitions" in section:
                        self.parse_logical_from_txt(section)
                    elif "XMIT Definitions" in section:
                        self.parse_xmit_from_txt(section)
                    elif section and not any(
                        keyword in section
                        for keyword in ["Logical Definitions", "XMIT Definitions"]
                    ):
                        # This is the procedure section
                        self.parse_procedure_from_txt(section)

                print("Successfully parsed existing processed file")
                return True
            except Exception as e:
                print(
                    f"Warning: Failed to parse existing processed file ({e}). Trying preprocessing..."
                )
                return False

        return False

    def preprocess_word(self):
        """Preprocess Word document using DocxTableExtractor and TextProcessor"""
        if not PREPROCESSING_AVAILABLE:
            print("Preprocessing not available - using original Word parsing")
            return False

        # Skip if no word_path provided
        if not self.word_path:
            print("No Word file provided - skipping preprocessing")
            return False

        try:
            # Step 1: Convert DOCX to TXT using DocxTableExtractor
            extractor = DocxTableExtractor(self.folder_path)
            extractor.process_folder()  # Outputs <filename>.txt

            # Step 2: Process TXT to structured _processed.txt using TextProcessor
            processor = TextProcessor(self.folder_path)
            processor.process_data()  # Outputs <filename>_processed.txt

            # Step 3: Parse the processed TXT file
            txt_filename = (
                os.path.splitext(os.path.basename(self.word_path))[0] + "_processed.txt"
            )
            processed_path = os.path.join(self.folder_path, txt_filename)

            if os.path.exists(processed_path):
                with open(processed_path, "r", encoding="utf-8") as f:
                    processed_text = f.read()

                # Parse sections separated by '-----\n'
                sections = re.split(r"\n-----+\n", processed_text)
                for section in sections:
                    section = section.strip()
                    if "Logical Definitions" in section:
                        self.parse_logical_from_txt(section)
                    elif "XMIT Definitions" in section:
                        self.parse_xmit_from_txt(section)
                    elif section and not any(
                        keyword in section
                        for keyword in ["Logical Definitions", "XMIT Definitions"]
                    ):
                        # This is the procedure section
                        self.parse_procedure_from_txt(section)

                print("Preprocessing completed successfully")
                return True  # Indicate successful preprocessing
            else:
                print(
                    f"Warning: Processed file {processed_path} not found. Falling back to original parsing."
                )
                return False

        except Exception as e:
            print(
                f"Warning: Preprocessing failed ({e}). Falling back to original parsing."
            )
            return False

    def parse_logical_from_txt(self, text):
        """Parse logical definitions from processed text"""
        lines = text.split("\n")
        for line in lines:
            # Skip header line and empty lines
            if not line.strip() or (
                "ECU" in line and "Logical" in line and "XMIT" in line
            ):
                continue

            # Look for lines that contain pipe-separated data with ECU info
            if "|" in line and self.ecu_filter in line:
                cells = [c.strip() for c in re.split(r"\s*\|\s*", line) if c.strip()]
                if len(cells) >= 6:
                    try:
                        ecu = cells[0]
                        logical_id = cells[1]
                        xmit = cells[2]
                        rx_tx = cells[3]
                        byte = int(cells[4])
                        bit = int(cells[5])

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
                    except (ValueError, IndexError) as e:
                        # Skip malformed lines
                        continue

    def parse_xmit_from_txt(self, text):
        """Parse XMIT definitions from processed text"""
        lines = text.split("\n")
        for line in lines:
            # Skip header line and empty lines
            if not line.strip() or "ECU" in line and "XMIT" in line:
                continue

            # Look for lines that contain pipe-separated data with ECU info
            if "|" in line and self.ecu_filter in line:
                cells = [c.strip() for c in re.split(r"\s*\|\s*", line) if c.strip()]
                if len(cells) >= 2:
                    try:
                        ecu = cells[0]
                        xmit = cells[1]
                        self.word_xmit_table[xmit] = {"ecu": ecu}
                    except IndexError as e:
                        continue

    def parse_substring_operations(self, text):
        """
        Extract substring operations from procedure text and map them to logical definitions.

        Patterns to match:
        - $variableName.substring(start, end) == 'hexValue'
        - $variableName.substring(start, end) in ['val1', 'val2']
        - Any comparison using .substring()
        """
        substring_operations = []

        # Regex pattern to match substring operations
        pattern = r"\$(\w+)\.substring\((\d+),\s*(\d+)\)\s*(==|!=|in)\s*[\'\"\[]?([0-9A-F]+)[\'\"\]]?"

        for match in re.finditer(pattern, text, re.IGNORECASE):
            var_name = match.group(1)
            start_pos = int(match.group(2))
            end_pos = int(match.group(3))
            operator = match.group(4)
            compare_value = match.group(5).upper()

            substring_operations.append(
                {
                    "variable": f"${var_name}",
                    "start": start_pos,
                    "end": end_pos,
                    "operator": operator,
                    "compare_value": compare_value,
                    "byte_index": start_pos
                    // 2,  # Convert hex string position to byte index
                    "source_line": match.group(0),
                }
            )

        return substring_operations

    def parse_procedure_from_txt(self, text):
        """Parse procedure steps from processed text to extract reads/writes and variables"""
        lines = text.split("\n")  # Lines are separated by newlines, not backticks

        # Track variable assignments from transmit commands
        variable_to_xmit = {}  # Maps $variable -> xmit command

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Extract ComServiceData[Name='...'] references and create logical definitions
            com_service_matches = re.findall(r"ComServiceData\[Name='([^']+)'\]", line)
            if com_service_matches:
                # Find the associated XMIT from the same line
                xmit_match = re.search(
                    r"Transmit message:\s*([0-9A-F]+)", line, re.IGNORECASE
                )
                # Also check for processed file format
                if not xmit_match:
                    xmit_match = re.search(
                        r"Transmit Message Bytes\(HEX\):\s*([0-9A-F]+)",
                        line,
                        re.IGNORECASE,
                    )
                if xmit_match:
                    xmit = xmit_match.group(1).upper()

                    # For each ComServiceData field name found, create a logical entry
                    for field_name in com_service_matches:
                        # Store the field name with its associated XMIT for later processing
                        field_key = f"{xmit}_{field_name}"
                        self.logical_id_table[field_key] = {
                            "ecu": self.ecu_filter,
                            "xmit": xmit,
                            "rx_tx": "RX",  # These are reads
                            "byte_index": None,  # Will be resolved from Excel
                            "bit_index": None,  # Will be resolved from Excel
                            "field_name": field_name,  # Store the field name for Excel lookup
                        }

            # For processed files, also look for read operations with string variables that store results
            # Pattern: "Transmit Message Bytes(HEX): 22B526`...`Result to store: //RawData/rawResponse`String Variable: $variableName"
            if (
                "Transmit Message Bytes(HEX):" in line
                and "Result to store:" in line
                and "String Variable:" in line
            ):
                # Extract the XMIT command
                xmit_match = re.search(
                    r"Transmit Message Bytes\(HEX\):\s*([0-9A-F]+)", line, re.IGNORECASE
                )
                # Extract the variable name
                var_matches = re.findall(
                    r"String Variable:\s*(\$\w+)", line, re.IGNORECASE
                )

                if xmit_match and var_matches:
                    xmit = xmit_match.group(1).upper()
                    for var_name in var_matches:
                        # Track variable assignment from transmit response
                        variable_to_xmit[var_name] = xmit

                        # Create a logical entry for this read operation
                        # Use the variable name as a field identifier
                        field_key = f"{xmit}_{var_name}"
                        self.logical_id_table[field_key] = {
                            "ecu": self.ecu_filter,
                            "xmit": xmit,
                            "rx_tx": "RX",  # This is a read
                            "byte_index": None,  # Will be resolved from Excel
                            "bit_index": None,  # Will be resolved from Excel
                            "field_name": var_name,  # Store the variable name for Excel lookup
                        }

                    # Also add to word_xmit_table if not present
                    if xmit not in self.word_xmit_table:
                        self.word_xmit_table[xmit] = {"ecu": self.ecu_filter}

            # Parse substring operations on this line
            substring_ops = self.parse_substring_operations(line)

            for op in substring_ops:
                var_name = op["variable"]
                xmit = variable_to_xmit.get(var_name)

                if xmit:
                    # Create a logical entry for this substring operation
                    field_key = f"{xmit}_byte{op['byte_index']}_substring"

                    self.logical_id_table[field_key] = {
                        "ecu": self.ecu_filter,
                        "xmit": xmit,
                        "rx_tx": "RX",
                        "byte_index": op["byte_index"],
                        "bit_index": 0,
                        "substring_operation": op,
                        "source_type": "substring",
                    }

            # Look for variable definitions (e.g., HexNumber Variable: $engineCoolant)
            match_var = re.search(
                r"HexNumber Variable:\s*(\$[\w]+)", line, re.IGNORECASE
            )
            if match_var:
                var_name = match_var.group(1)
                # For now, set placeholder - could be enhanced to resolve from previous reads
                self.variables[var_name] = "placeholder"

            # Look for Javascript Expression variable definitions (e.g., Javascript Expression: "hex_value"`String Variable: $VarString1)
            if "Javascript Expression:" in line and "String Variable:" in line:
                # Extract the hex value from Javascript Expression
                js_match = re.search(
                    r'Javascript Expression:\s*"([0-9A-F]+)"', line, re.IGNORECASE
                )
                # Extract the variable name
                var_match = re.search(
                    r"String Variable:\s*(\$\w+)", line, re.IGNORECASE
                )

                if js_match and var_match:
                    hex_value = js_match.group(1).upper()
                    var_name = var_match.group(1)
                    self.variables[var_name] = hex_value

            # Look for write commands in different formats
            # Format 1: Write to logical ID (processed file format)
            if "Write to logical ID" in line:
                # Extract logical ID and value from the backtick-separated fields
                parts = line.split("`")
                logical_id = None
                value_to_write = None

                for part in parts:
                    if "Logical ID(s):" in part:
                        match = re.search(r"Logical ID\(s\):\s*(\d+)", part)
                        if match:
                            logical_id = match.group(1)
                    elif "Value(s) to write:" in part:
                        match = re.search(
                            r"Value\(s\) to write:\s*([0-9A-F$]\w*)", part
                        )
                        if match:
                            value_to_write = match.group(1)

                if logical_id and value_to_write:
                    # Find the corresponding XMIT from logical_id_table
                    if logical_id in self.logical_id_table:
                        xmit = self.logical_id_table[logical_id].get("xmit", "")
                        if xmit:
                            payload = None
                            var = None

                            if value_to_write.startswith("$"):
                                var = value_to_write  # variable-driven write
                            else:
                                payload = value_to_write.upper()

                            # Store multiple payload variations for the same xmit
                            self.procedure_writes.setdefault(xmit, []).append(
                                {
                                    "payload_hex": payload,
                                    "value_to_write_variable": var or "",
                                }
                            )

                            # Also add to word_xmit_table if not present
                            if xmit not in self.word_xmit_table:
                                ecu = self.logical_id_table[logical_id].get(
                                    "ecu", "PCM"
                                )
                                self.word_xmit_table[xmit] = {"ecu": ecu}

            # Format 2: Transmit message (original format)
            match_write = re.search(
                r"Transmit message:\s*([0-9A-F]+)", line, re.IGNORECASE
            )
            # Format 3: Transmit Message Bytes(HEX) (processed file format)
            if not match_write:
                match_write = re.search(
                    r"Transmit Message Bytes\(HEX\):\s*([0-9A-F]+)", line, re.IGNORECASE
                )

            if match_write:
                xmit = match_write.group(1).upper()
                payload = None
                var = None

                # Look for data to write (e.g., Data to convert and write::FF)
                m_data = re.search(
                    r"Data to convert and write::\s*([0-9A-F$]\w*)", line, re.I
                )
                if m_data:
                    token = m_data.group(1)
                    if token.startswith("$"):
                        var = token  # variable-driven write
                    else:
                        payload = token.upper()

                # Store multiple payload variations for the same xmit
                self.procedure_writes.setdefault(xmit, []).append(
                    {
                        "payload_hex": payload,
                        "value_to_write_variable": var or "",
                    }
                )

                # Also add to word_xmit_table if not present (important for processed files!)
                if xmit not in self.word_xmit_table:
                    self.word_xmit_table[xmit] = {"ecu": self.ecu_filter}

            # Look for read commands (e.g., Read from logical ID)
            if re.search(r"Read from logical ID", line, re.IGNORECASE):
                # Extract logical ID if present
                match_logical = re.search(
                    r"Logical ID\(s\):\s*(\d+)", line, re.IGNORECASE
                )
                if match_logical:
                    logical_id = match_logical.group(1)
                    # Could store for variable resolution

    def parse_word(self):
        """Parse Word document for logical and XMIT definitions"""
        if not self.word_path:
            print("No Word file provided - skipping Word parsing")
            return

        if not os.path.exists(self.word_path):
            print(f"Warning: Word file {self.word_path} not found.")
            return

        doc = Document(self.word_path)
        in_logical = False
        in_xmit = False

        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]

                # Check for section headers
                if len(cells) > 0:
                    cell_text = cells[0].lower()
                    if "logical definition" in cell_text:
                        in_logical = True
                        in_xmit = False
                        continue
                    elif "xmit definition" in cell_text:
                        in_xmit = True
                        in_logical = False
                        continue

                # Parse logical definitions
                if in_logical and len(cells) >= 6 and cells[0] == self.ecu_filter:
                    try:
                        ecu = cells[0]
                        logical_id = cells[1]
                        xmit = cells[2]
                        rx_tx = cells[3]
                        byte = int(cells[4])
                        bit = int(cells[5])

                        self.word_logical_table.setdefault(xmit, []).append(
                            {
                                "ecu": ecu,
                                "logical_id": logical_id,
                                "rx_tx": rx_tx,
                                "byte_index": byte,
                                "bit_index": bit,
                            }
                        )
                    except (ValueError, IndexError):
                        continue

                # Parse XMIT definitions
                if in_xmit and len(cells) >= 2 and cells[0] == self.ecu_filter:
                    try:
                        ecu = cells[0]
                        xmit = cells[1]
                        self.word_xmit_table[xmit] = {"ecu": ecu}
                    except IndexError:
                        continue

                # Check for empty row (end of table section)
                if not any(cell.strip() for cell in cells):
                    in_logical = False
                    in_xmit = False

        # Parse procedure steps for reads/writes and variables
        for para in doc.paragraphs:
            text = para.text.strip()

            # Variable definitions, e.g., HexNumber Variable: $engineCoolant
            match_var = re.search(r"HexNumber Variable:\s*(\$[\w]+)", text)
            if match_var:
                var_name = match_var.group(1)
                self.variables[var_name] = "placeholder"

            # Write to XMIT - look for transmit messages
            match_write = re.search(r"Transmit message:\s*([0-9A-F]+)", text)
            if match_write:
                xmit = match_write.group(1).upper()
                payload = None
                var = None

                # Look for data to write
                match_data = re.search(
                    r"Data to convert and write::\s*([0-9A-F$]\w*)", text
                )
                if match_data:
                    token = match_data.group(1)
                    if token.startswith("$"):
                        var = token  # variable-driven write
                    else:
                        payload = token.upper()

                # Store multiple payload variations for the same xmit
                self.procedure_writes.setdefault(xmit, []).append(
                    {
                        "payload_hex": payload,
                        "value_to_write_variable": var or "",
                    }
                )

    def open_excel(self):
        """Open Excel workbook and keep it open for multiple operations"""
        if not os.path.exists(self.excel_path):
            print(f"Warning: Excel file {self.excel_path} not found.")
            return

        try:
            print("Opening Excel workbook...")
            self.excel_app = xw.App(visible=False, add_book=False)
            self.excel_app.display_alerts = False
            self.excel_app.screen_updating = False

            self.excel_wb = self.excel_app.books.open(
                self.excel_path, read_only=True, update_links=False
            )
            self.excel_sheets = {sheet.name: sheet for sheet in self.excel_wb.sheets}
            print(f"Successfully loaded {len(self.excel_sheets)} sheets")
        except Exception as e:
            print(f"\nERROR: Failed to open Excel file: {e}")
            print(f"Error type: {type(e).__name__}")
            import traceback

            traceback.print_exc()
            raise

    def close_excel(self):
        """Close Excel workbook and quit Excel application"""
        print("\nClosing Excel workbook...")
        try:
            if self.excel_wb:
                self.excel_wb.close()
        except Exception as e:
            print(f"Warning: Error closing workbook: {e}")

        try:
            if self.excel_app:
                self.excel_app.quit()
        except Exception as e:
            print(f"Warning: Error quitting Excel app: {e}")

        print("Excel cleanup completed")

    def parse_excel(self):
        """Parse Excel file for conversion definitions"""
        if not self.excel_sheets:
            print("Warning: Excel sheets not loaded. Call open_excel() first.")
            return

        try:  # Parse Linear Conversions
            linear_sheet = self.excel_sheets.get("Linear Conversions")
            if linear_sheet:
                print("\nParsing Linear Conversions...")
                # Get all data starting from row 7
                max_row = self._safe_get_max_row(linear_sheet)
                print(f"Processing {max_row - 6} linear conversion rows...")

                for row_idx in range(7, max_row + 1):
                    # Read the entire row at once for efficiency
                    cells = self._safe_read_range(
                        linear_sheet, f"A{row_idx}:L{row_idx}"
                    )
                    if not cells or cells[0] is None:
                        continue

                    # Handle potential parsing errors
                    try:
                        # Handle scientific notation and invalid values
                        id_val = cells[0]
                        if isinstance(id_val, str):
                            # Skip non-numeric strings that can't be converted
                            if (
                                not id_val.replace(".", "")
                                .replace("-", "")
                                .replace("e", "")
                                .replace("E", "")
                                .isdigit()
                            ):
                                continue
                            # Handle scientific notation
                            if (
                                "e" in str(id_val).lower() and len(str(id_val)) < 5
                            ):  # Skip short scientific notation like 'e13'
                                continue
                        id_ = int(
                            float(id_val)
                        )  # Convert via float first to handle scientific notation
                    except (ValueError, TypeError):
                        continue  # Skip invalid ID values

                    name = cells[1] if cells[1] else ""
                    size_str = cells[2] if cells[2] else ""

                    try:
                        factor_m = float(cells[3]) if cells[3] is not None else None
                        offset_b = float(cells[4]) if cells[4] is not None else None
                        scaled_min = float(cells[8]) if cells[8] is not None else None
                        scaled_max = float(cells[9]) if cells[9] is not None else None
                    except (ValueError, TypeError):
                        factor_m = offset_b = scaled_min = scaled_max = None

                    data_type = cells[5] if cells[5] else ""
                    sign = cells[5] if cells[5] else ""  # Type column mapping to sign
                    units = cells[7] if cells[7] else ""
                    raw_min = cells[10] if len(cells) > 10 else ""
                    raw_max = cells[11] if len(cells) > 11 else ""
                    decimal_places = (
                        cells[6] if len(cells) > 6 else None
                    )  # Decimal Places column

                    # Handle decimal_places conversion to int if it's a valid number
                    try:
                        if (
                            decimal_places is not None
                            and str(decimal_places).replace(".", "").isdigit()
                        ):
                            decimal_places = int(float(decimal_places))
                        else:
                            decimal_places = None
                    except (ValueError, TypeError):
                        decimal_places = None

                    if not size_str:  # Skip rows without size information
                        continue

                    size = self.parse_size(size_str)
                    mask = self.calculate_mask(size["bytes"], size["bits"])
                    min_hex = raw_min
                    max_hex = raw_max
                    self.conversions[id_] = Conversion(
                        kind="linear",
                        id_=id_,
                        name=name,
                        factor_m=factor_m,
                        offset_b=offset_b,
                        units=units,
                        scaled_min=scaled_min,
                        scaled_max=scaled_max,
                        raw_min=raw_min,
                        raw_max=raw_max,
                        min_hex=min_hex,
                        max_hex=max_hex,
                        mask=mask,
                        sign=sign,
                        decimal_places=decimal_places,
                    )

            # Parse Table Conversions
            table_sheet = self.excel_sheets.get("Table Conversions")
            if table_sheet:
                print("\nParsing Table Conversions...")
                current_id = None
                table_entries = []
                max_row = self._safe_get_max_row(table_sheet)
                print(f"Processing {max_row - 4} table conversion rows...")

                for row_idx in range(5, max_row + 1):
                    cells = self._safe_read_range(table_sheet, f"A{row_idx}:G{row_idx}")
                    if cells and cells[0] is not None:
                        if current_id is not None:
                            self.conversions[current_id] = Conversion(
                                kind="table",
                                id_=current_id,
                                name=current_name,
                                table=table_entries,
                                mask=current_mask,
                                min_hex=current_min,
                                max_hex=current_max,
                            )
                        try:
                            # Handle potential parsing errors for table IDs too
                            id_val = cells[0]
                            if (
                                isinstance(id_val, str)
                                and "e" in str(id_val).lower()
                                and len(str(id_val)) < 5
                            ):
                                continue
                            current_id = int(float(id_val)) if id_val else None
                        except (ValueError, TypeError):
                            current_id = None
                            continue
                        current_name = cells[1] if cells[1] else ""
                        size_str = cells[2] if cells[2] else ""
                        size = (
                            self.parse_size(size_str)
                            if size_str
                            else {"bytes": 0, "bits": None}
                        )
                        current_mask = cells[4] if len(cells) > 4 else ""
                        current_min = cells[5] if len(cells) > 5 else ""
                        current_max = cells[6] if len(cells) > 6 else ""
                        table_entries = []

                        # Check if the first row also contains a table entry (cells[3] has encoding name)
                        if len(cells) > 3 and cells[3]:
                            # This row contains both conversion definition AND first table entry
                            raw = None
                            text = cells[3]

                            # Try to find raw value in different columns
                            if cells[2] and str(cells[2]).strip():
                                raw_candidate = str(cells[2]).strip()
                                if (
                                    raw_candidate.startswith("$")
                                    or raw_candidate.isdigit()
                                    or raw_candidate.lower()
                                    in [
                                        "false",
                                        "true",
                                        "default",
                                        "programming",
                                        "extended",
                                    ]
                                ):
                                    raw = raw_candidate

                            # If no raw value found yet, try other columns
                            if raw is None:
                                # Check columns 5 (Min) and 6 (Max) for potential raw values
                                for col_idx in [5, 6]:
                                    if (
                                        len(cells) > col_idx
                                        and cells[col_idx]
                                        and str(cells[col_idx]).strip()
                                    ):
                                        candidate = str(cells[col_idx]).strip()
                                        if (
                                            candidate.startswith("$")
                                            or candidate.isdigit()
                                        ):
                                            raw = candidate
                                            break

                            table_entries.append({"raw": raw, "text": text})

                    elif len(cells) > 3 and cells[3]:
                        # For table entries, check if we have encoding names in the row
                        # The raw value should come from a column that contains hex values
                        # Usually this would be in a separate encoding section or the Min column
                        raw = None
                        text = cells[3]

                        # Try to find raw value in different columns
                        # Check if cells[2] contains a hex-like value (for encoding names)
                        if cells[2] and str(cells[2]).strip():
                            raw_candidate = str(cells[2]).strip()
                            # If it looks like a hex value or number, use it
                            if (
                                raw_candidate.startswith("$")
                                or raw_candidate.isdigit()
                                or raw_candidate.lower()
                                in [
                                    "false",
                                    "true",
                                    "default",
                                    "programming",
                                    "extended",
                                ]
                            ):
                                raw = raw_candidate

                        # If no raw value found yet, try other columns
                        if raw is None:
                            # Check columns 5 (Min) and 6 (Max) for potential raw values
                            for col_idx in [5, 6]:
                                if (
                                    len(cells) > col_idx
                                    and cells[col_idx]
                                    and str(cells[col_idx]).strip()
                                ):
                                    candidate = str(cells[col_idx]).strip()
                                    if candidate.startswith("$") or candidate.isdigit():
                                        raw = candidate
                                        break

                        table_entries.append({"raw": raw, "text": text})

                if current_id:
                    self.conversions[current_id] = Conversion(
                        kind="table",
                        id_=current_id,
                        name=current_name,
                        table=table_entries,
                        mask=current_mask,
                        min_hex=current_min,
                        max_hex=current_max,
                    )

            # Parse Identical Conversions
            identical_sheet = self.excel_sheets.get("Identical Conversions")
            if identical_sheet:
                print("\nParsing Identical Conversions...")
                max_row = self._safe_get_max_row(identical_sheet)
                print(f"Processing {max_row - 4} identical conversion rows...")

                for row_idx in range(5, max_row + 1):
                    cells = self._safe_read_range(
                        identical_sheet, f"A{row_idx}:G{row_idx}"
                    )
                    if not cells or cells[0] is None:
                        continue

                    try:
                        # Handle potential parsing errors for identical conversion IDs
                        id_val = cells[0]
                        if (
                            isinstance(id_val, str)
                            and "e" in str(id_val).lower()
                            and len(str(id_val)) < 5
                        ):
                            continue
                        id_ = int(float(id_val))
                    except (ValueError, TypeError):
                        continue

                    name = cells[1] if cells[1] else ""
                    length_type = cells[2] if cells[2] else ""
                    size_str = cells[3] if cells[3] else ""

                    try:
                        min_length = int(cells[4]) if cells[4] is not None else None
                        max_length = int(cells[5]) if cells[5] is not None else None
                    except (ValueError, TypeError):
                        min_length = max_length = None

                    encoding_type = cells[6] if len(cells) > 6 else ""

                    if not size_str:  # Skip rows without size information
                        continue

                    size = self.parse_size(size_str)
                    mask = self.calculate_mask(size["bytes"], size["bits"])
                    self.conversions[id_] = Conversion(
                        kind="identical",
                        id_=id_,
                        name=name,
                        length_type=length_type,
                        min_length=min_length,
                        max_length=max_length,
                        encoding_type=encoding_type,
                        mask=mask,
                    )

        except Exception as e:
            print(f"\nERROR: Failed to parse Excel conversions: {e}")
            print(f"Error type: {type(e).__name__}")
            import traceback

            traceback.print_exc()
            raise

    @retry_on_com_error(max_retries=3, delay=1)
    def _safe_read_range(self, sheet, range_str: str):
        """Safely read a range from Excel with retry logic"""
        try:
            return sheet.range(range_str).value
        except Exception as e:
            print(f"Warning: Error reading range {range_str}: {e}")
            raise

    @retry_on_com_error(max_retries=3, delay=1)
    def _safe_get_max_row(self, sheet):
        """Safely get max row from Excel sheet with retry logic"""
        try:
            return sheet.range("A" + str(sheet.cells.last_cell.row)).end("up").row
        except Exception as e:
            print(f"Warning: Error getting max row: {e}")
            # Fallback to a reasonable default
            return 1000

    def parse_size(self, size_str: str) -> Dict[str, int]:
        if not size_str or size_str.upper() == "NA":
            return {"bytes": 0, "bits": None}

        # Handle byte[bit] format
        match = re.match(r"(\d+)\s*\[(\d+)\]", size_str)
        if match:
            return {"bytes": int(match.group(1)), "bits": int(match.group(2))}

        # Handle simple byte format
        try:
            size_parts = size_str.split()
            if size_parts and size_parts[0].replace(".", "").isdigit():
                return {"bytes": int(float(size_parts[0])), "bits": None}
        except (ValueError, IndexError):
            pass

        # Default fallback for invalid size strings
        return {"bytes": 0, "bits": None}

    def calculate_mask(self, bytes_: int, bits: Optional[int]) -> str:
        if bits is not None and bits > 0:
            mask_val = (1 << bits) - 1
        else:
            mask_val = (1 << (bytes_ * 8)) - 1
        return f"${mask_val:X}"

    def parse_qualifiers(self):
        """Parse the Qualifiers sheet to identify which xmits are used as qualifiers"""
        qualifier_sheet = self.excel_sheets.get("Qualifiers")
        if not qualifier_sheet:
            print("Warning: Qualifiers sheet not found in Excel file")
            return

        print("\nParsing Qualifiers sheet...")

        # ===== PART 1: Parse "Qualifying Com Services Summary" table =====
        print("\n--- Parsing Qualifying Com Services Summary table ---")
        # Find the first table header (SID, ID, Description)
        summary_header_row = None
        for row_idx in range(1, 15):  # Check rows 1-14
            cells = self._safe_read_range(qualifier_sheet, f"A{row_idx}:G{row_idx}")
            if not cells:
                continue
            # Look for the header with "SID", "ID", "Description"
            if any(cell and "SID" in str(cell) for cell in cells[:3]) and any(
                cell and "Description" in str(cell) for cell in cells[:3]
            ):
                summary_header_row = row_idx
                break

        if summary_header_row:
            print(
                f"Found Qualifying Com Services Summary header at row {summary_header_row}"
            )

            # Parse the summary table rows until we hit the next table
            summary_services = []
            empty_row_count = 0
            for row_idx in range(
                summary_header_row + 1, summary_header_row + 20
            ):  # Check up to 20 rows
                cells = self._safe_read_range(qualifier_sheet, f"A{row_idx}:G{row_idx}")

                # Debug: print what we're reading
                print(f"  Row {row_idx}: {cells}")

                if not cells or not any(cells):
                    empty_row_count += 1
                    # Allow up to 2 consecutive empty rows before stopping (in case of formatting rows)
                    if empty_row_count >= 2:
                        print(
                            f"  Stopping at row {row_idx} due to consecutive empty rows"
                        )
                        break
                    continue
                else:
                    empty_row_count = 0  # Reset counter when we find a non-empty row

                # Check if this row is the start of the second table (Qualifier pattern format section)
                if any(cell and "QualSet ID" in str(cell) for cell in cells):
                    print(
                        f"  Stopping at row {row_idx} - found QualSet ID (next table)"
                    )
                    break

                # Check if this is the "Qualifier pattern format" row
                if any(cell and "Qualifier pattern" in str(cell) for cell in cells):
                    print(
                        f"  Stopping at row {row_idx} - found 'Qualifier pattern format'"
                    )
                    break

                # Extract SID, ID, Description columns
                sid = str(cells[0]).strip() if cells[0] else ""
                service_id = str(cells[1]).strip() if cells[1] else ""
                description = str(cells[2]).strip() if cells[2] else ""

                # Extract the yes/no flags for Engineering, Manufacturing, Service (columns D, E, F)
                engineering = (
                    str(cells[3]).strip().lower() == "yes"
                    if len(cells) > 3 and cells[3]
                    else False
                )
                manufacturing = (
                    str(cells[4]).strip().lower() == "yes"
                    if len(cells) > 4 and cells[4]
                    else False
                )
                service = (
                    str(cells[5]).strip().lower() == "yes"
                    if len(cells) > 5 and cells[5]
                    else False
                )

                if sid or service_id or description:  # Only add if there's some data
                    summary_services.append(
                        {
                            "sid": sid,
                            "id": service_id,
                            "description": description,
                            "engineering": engineering,
                            "manufacturing": manufacturing,
                            "service": service,
                        }
                    )
                    print(
                        f"  ✓ Qualifying Service: SID={sid}, ID={service_id}, Desc={description}, Eng={engineering}, Mfg={manufacturing}, Svc={service}"
                    )

            print(f"Total qualifying services found: {len(summary_services)}")
            # Store in instance variable for later use
            self.qualifying_services_summary = summary_services
        else:
            print(
                "Warning: Could not find Qualifying Com Services Summary table header"
            )
            self.qualifying_services_summary = []

        # ===== PART 2: Parse "Qualifiers" table =====
        print("\n--- Parsing Qualifiers table ---")
        # Find the second table header row (QualSet ID, Pattern)
        header_row = None
        for row_idx in range(1, 21):  # Check rows 1-20
            cells = self._safe_read_range(qualifier_sheet, f"A{row_idx}:J{row_idx}")
            if not cells:
                continue
            # Look for the header with "QualSet ID" and "Pattern"
            if any(cell and "QualSet ID" in str(cell) for cell in cells) or any(
                cell and "Pattern" in str(cell) for cell in cells[:3]
            ):
                header_row = row_idx
                break

        if not header_row:
            print("Warning: Could not find Qualifiers table header")
            return

        # Parse qualifier patterns from the table
        # Pattern format: {Xmit}.{BytePosition}.{BitPosition}.{DDE name} [{ByteLength}.{BitLength}] = {Encoding}
        pattern_regex = (
            r"([0-9A-F]{4})\.([0-9]+)\.([0-9]+)\.[^\[]+\[([0-9]+)\.([0-9]+)\]"
        )

        max_row = self._safe_get_max_row(qualifier_sheet)
        print(f"Processing {max_row - header_row} qualifier rows...")

        for row_idx in range(header_row + 1, max_row + 1):
            cells = self._safe_read_range(qualifier_sheet, f"A{row_idx}:J{row_idx}")
            if not cells or not any(cells):
                continue

            # First cell typically contains QualSet ID
            qualifier_id = None
            try:
                if cells[0] is not None and str(cells[0]).strip():
                    qualifier_id = int(cells[0])
            except (ValueError, TypeError):
                pass

            # Look for pattern in the cells (typically column 1 or 2)
            full_pattern = None
            for cell_idx, cell in enumerate(cells[1:3], 1):  # Check columns 1-2
                if cell and isinstance(cell, str):
                    # Store the full pattern text
                    if not full_pattern:
                        full_pattern = cell.strip()

                    # Try to find pattern matches in the cell
                    matches = re.finditer(pattern_regex, cell, re.IGNORECASE)
                    for match in matches:
                        xmit = match.group(1).upper()
                        byte_pos = int(match.group(2))
                        bit_pos = int(match.group(3))
                        byte_len = int(match.group(4))
                        bit_len = int(match.group(5))

                        # Add to qualifier set
                        key = (xmit, byte_pos, bit_pos)
                        self.qualifier_xmits.add(key)

                        # Store qualifier ID and pattern
                        if qualifier_id and full_pattern:
                            self.qualifier_patterns[key] = {
                                "id": qualifier_id,
                                "pattern": full_pattern,
                            }

                        print(
                            f"Found qualifier: {xmit}.{byte_pos}.{bit_pos} (ID: {qualifier_id})"
                        )

        # Also check for qualifier IDs directly in Excel sheets (Routines, Read Write Data)
        # Look for Qualifier ID column in data sheets
        for sheet_name in ["Routines", "Read Write Data"]:
            sheet = self.excel_sheets.get(sheet_name)
            if not sheet:
                continue

            # Find rows with Qualifier IDs
            max_row = self._safe_get_max_row(sheet)
            for row_idx in range(5, max_row + 1):
                cells = self._safe_read_range(sheet, f"A{row_idx}:G{row_idx}")
                if not cells or len(cells) < 7:
                    continue

                # Check if there's a Qualifier ID in the appropriate column (usually column C or D)
                # Based on the screenshot, column D is "Qualifier ID"
                qualifier_id_from_sheet = None
                try:
                    if (
                        cells[3] is not None
                        and str(cells[3]).strip()
                        and str(cells[3]).isdigit()
                    ):
                        qualifier_id_from_sheet = int(cells[3])
                except (ValueError, TypeError, IndexError):
                    pass

                if qualifier_id_from_sheet and qualifier_id_from_sheet in [
                    qp["id"] for qp in self.qualifier_patterns.values() if qp
                ]:
                    # Find the pattern associated with this ID
                    matching_pattern = None
                    for key, qual_data in self.qualifier_patterns.items():
                        if qual_data["id"] == qualifier_id_from_sheet:
                            matching_pattern = qual_data["pattern"]
                            break

                    # This row has a qualifier - extract byte/bit info
                    # The first column typically has byte[bit] format
                    if cells[0]:
                        byte_bit_str = str(cells[0]).strip()
                        byte_match = re.match(r"(\d+)\s*\[(\d+)\]", byte_bit_str)
                        if byte_match:
                            row_byte = int(byte_match.group(1))
                            row_bit = int(byte_match.group(2))
                            # This qualifier applies to this specific row
                            print(
                                f"Found qualifier ID {qualifier_id_from_sheet} in {sheet_name} sheet at byte {row_byte}, bit {row_bit}"
                            )

        print(f"Total qualifiers identified: {len(self.qualifier_xmits)}")

    def is_qualifying_service(self, service: str, identifier: str = None) -> bool:
        """Check if a specific identifier is marked as a qualifying service in the Qualifiers sheet

        The Qualifying Com Services Summary table has columns: SID | ID | Description
        Where SID is the service type (e.g., $22) and ID is the specific identifier (e.g., $F10B)
        Only the specific ID is checked - the SID is just metadata.

        Args:
            service: The service code like "$22", "$31", etc. (not used for matching, kept for compatibility)
            identifier: The specific identifier like "$F10B", "$D003", etc.

        Returns:
            True if this specific identifier is marked as qualifying
        """
        if not hasattr(self, "qualifying_services_summary"):
            return False

        # Must have an identifier to check
        if not identifier:
            return False

        # Remove $ prefix and convert to uppercase for comparison
        identifier_hex = identifier.lstrip("$").upper()

        # Check if this specific identifier appears in the qualifying services summary
        for qual_service in self.qualifying_services_summary:
            service_id = qual_service.get("id", "").strip().lstrip("$").upper()

            # Match only on the specific identifier (ID column), not the service type (SID column)
            if service_id and service_id == identifier_hex:
                is_qualifying = (
                    qual_service.get("engineering", False)
                    or qual_service.get("manufacturing", False)
                    or qual_service.get("service", False)
                )
                if is_qualifying:
                    print(
                        f"  ✓ Detected as QUALIFIER by identifier match: {identifier} (from Qualifying Com Services Summary)"
                    )
                return is_qualifying

        return False

    def normalize_xmit(self, xmit: str) -> Dict[str, Any]:
        x = xmit.upper()

        # IO Control $2F
        m = re.match(r"^2F([0-9A-F]{4})([0-9A-F]{2})([0-9A-F]*)$", x)
        if m:
            did, ctrl, params = m.group(1), m.group(2), m.group(3) or ""
            pos = f"{int('2F',16)+0x40:02X}" + did + ctrl  # 6F + DID + CT
            return {
                "service": "$2F",
                "identifier_type": "io_control",
                "identifier": f"${did}",
                "io_control": {"control_type": f"${ctrl}", "parameters": f"${params}"},
                "positive_response_prefix": pos,
            }

        # DID Read $22
        m = re.match(r"^22([0-9A-F]{4})$", x)
        if m:
            did = m.group(1)
            return {
                "service": "$22",
                "identifier_type": "did",
                "identifier": f"${did}",
                "positive_response_prefix": f"{int('22',16)+0x40:02X}{did}",  # 62 + DID
            }

        # DID Write $2E
        m = re.match(r"^2E([0-9A-F]{4})$", x)
        if m:
            did = m.group(1)
            return {
                "service": "$2E",
                "identifier_type": "did",
                "identifier": f"${did}",
                "positive_response_prefix": f"{int('2E',16)+0x40:02X}{did}",  # 6E + DID
            }

        # Session Control $10XX
        m = re.match(r"^10([0-9A-F]{2})$", x)
        if m:
            sub = m.group(1)
            return {
                "service": "$10",
                "identifier_type": "session",
                "subfunction": f"${sub}",
                "identifier": "$0000",
                "positive_response_prefix": f"{int('10',16)+0x40:02X}{sub}",  # 50 + SF
            }

        # ECU Reset $11XX
        m = re.match(r"^11([0-9A-F]{2})$", x)
        if m:
            sub = m.group(1)
            return {
                "service": "$11",
                "identifier_type": "reset",
                "subfunction": f"${sub}",
                "identifier": "$0000",
                "positive_response_prefix": f"{int('11',16)+0x40:02X}{sub}",  # 51 + SF
            }

        # RoutineControl $31SF (2-digit subfunction only)
        m = re.match(r"^31([0-9A-F]{2})$", x)
        if m:
            sf = m.group(1)
            return {
                "service": "$31",
                "subfunction": f"${sf}",
                "identifier_type": "routine_id",
                "identifier": f"${sf}",  # For simple routines, identifier = subfunction
                "positive_response_prefix": f"{int('31',16)+0x40:02X}{sf}",  # 71 + SF
            }

        # RoutineControl $32/$33 with 2-digit routine ID (similar to $31)
        m = re.match(r"^3([23])([0-9A-F]{2})$", x)
        if m:
            service_digit = m.group(1)
            rid = m.group(2)
            service_val = f"3{service_digit}"
            return {
                "service": f"${service_val}",
                "subfunction": f"${rid}",
                "identifier_type": "routine_id",
                "identifier": f"${rid}",  # For simple routines, identifier = routine_id
                "positive_response_prefix": f"{int(service_val,16)+0x40:02X}{rid}",  # 72/73 + RID
            }

        # RoutineControl $31SF RID (handle both 2 and 4 digit RIDs)
        m = re.match(r"^31([0-9A-F]{2})([0-9A-F]{2,4})$", x)
        if m:
            sf, rid = m.group(1), m.group(2)
            # Ensure RID is properly formatted
            if len(rid) == 2:
                rid = f"{rid}"  # Keep 2-digit RID as is
            return {
                "service": "$31",
                "subfunction": f"${sf}",
                "identifier_type": "routine_id",
                "identifier": f"${rid}",
                "positive_response_prefix": f"{int('31',16)+0x40:02X}{sf}{rid}",  # 71 + SF + RID
            }

        # LID Read $21
        m = re.match(r"^21([0-9A-F]{2})$", x)
        if m:
            lid = m.group(1)
            return {
                "service": "$21",
                "identifier_type": "lid",
                "identifier": f"${lid}",
                "positive_response_prefix": f"{int('21',16)+0x40:02X}{lid}",  # 61 + LID
            }

        # IO Control $30
        m = re.match(r"^30([0-9A-F]{4})([0-9A-F]{2})([0-9A-F]*)$", x)
        if m:
            did, ctrl, params = m.group(1), m.group(2), m.group(3) or ""
            pos = f"{int('30',16)+0x40:02X}" + did + ctrl  # 70 + DID + CT
            return {
                "service": "$30",
                "identifier_type": "io_control",
                "identifier": f"${did}",
                "io_control": {"control_type": f"${ctrl}", "parameters": f"${params}"},
                "positive_response_prefix": pos,
            }

        # RoutineControl $32/$33 with subfunction and RID
        m = re.match(r"^3[23]([0-9A-F]{2})([0-9A-F]{4})$", x)
        if m:
            service_val = x[0:2]
            sf, rid = m.group(1), m.group(2)
            return {
                "service": f"${service_val}",
                "subfunction": f"${sf}",
                "identifier_type": "routine_id",
                "identifier": f"${rid}",
                "positive_response_prefix": f"{int(service_val,16)+0x40:02X}{sf}{rid}",
            }

        return {}

    def get_sheet_for_service(self, service: str) -> str:
        mapping = {
            "$22": "Read Write Data",
            "$21": "Read Write Data",
            "$2E": "Read Write Data",
            "$31": "Routines",
            "$32": "Routines",
            "$33": "Routines",
            "$2F": "IO Control",
            "$30": "IO Control",
            "$10": "Session Control",
            "$11": "ECU Reset",
        }
        return mapping.get(service, "")

    def find_excel_block(self, sheet_name: str, identifier: str) -> Dict[str, Any]:
        sheet = self.excel_sheets.get(sheet_name)
        if not sheet:
            return {}

        # Find the identifier block
        max_row = self._safe_get_max_row(sheet)
        for row_idx in range(1, max_row + 1):
            cells = self._safe_read_range(sheet, f"A{row_idx}:H{row_idx}")
            if not cells:
                continue
            # Filter out None values for pattern matching
            non_empty_cells = [c for c in cells if c is not None]
            # Use exact match with word boundary to avoid substring matches
            # e.g., $B526 should not match $B52B - use word boundary \b after the identifier
            pattern = rf"\${re.escape(identifier[1:])}\b.*-"
            if non_empty_cells and re.search(pattern, str(non_empty_cells[0])):
                block = {"identifier_block": non_empty_cells[0], "rows": []}

                # Parse subsequent rows for byte/bit/label etc.
                # Look ahead more rows to handle empty rows in between
                empty_row_count = 0
                max_empty_rows = (
                    10  # Allow up to 10 consecutive empty rows before stopping
                )

                for sub_row_idx in range(row_idx + 1, max_row + 1):
                    sub_cells = self._safe_read_range(
                        sheet, f"A{sub_row_idx}:H{sub_row_idx}"
                    )
                    if not sub_cells:
                        sub_cells = []

                    # If first cell is None or empty, count as empty row
                    if not sub_cells or sub_cells[0] is None:
                        empty_row_count += 1
                        if empty_row_count >= max_empty_rows:
                            break  # Stop after too many consecutive empty rows
                        continue
                    else:
                        empty_row_count = 0  # Reset counter when we find data

                    # Skip header-like rows that don't contain byte[bit] data
                    first_cell_str = str(sub_cells[0]).strip()
                    # First, check if we hit another identifier block - if so, stop parsing
                    if first_cell_str.startswith("$") and " - " in first_cell_str:
                        continue  # Skip other identifier blocks but keep parsing

                    # Skip other header-like rows that don't contain byte[bit] data
                    if first_cell_str in [
                        "Byte",
                        "[Bit]",
                        "Read Data By Identifier Request",
                        "Read Data By Identifier Positive Response",
                    ]:
                        continue

                    # Ensure we have enough columns
                    while len(sub_cells) < 8:
                        sub_cells.append(None)

                    byte_bit = sub_cells[0]
                    label = sub_cells[1] if sub_cells[1] else ""
                    qualifier_id = (
                        sub_cells[2] if len(sub_cells) > 2 else None
                    )  # Column C (Qualifier ID)
                    default = sub_cells[3] if len(sub_cells) > 3 else ""
                    size_str = sub_cells[4] if len(sub_cells) > 4 else ""
                    conv_type = sub_cells[5] if len(sub_cells) > 5 else ""
                    conv_name = sub_cells[6] if len(sub_cells) > 6 else ""

                    # Extract qualifier_id as integer
                    qual_id_int = None
                    try:
                        if (
                            qualifier_id is not None
                            and str(qualifier_id).strip()
                            and str(qualifier_id).strip().isdigit()
                        ):
                            qual_id_int = int(qualifier_id)
                    except (ValueError, TypeError):
                        pass

                    try:
                        conv_id = (
                            int(sub_cells[7])
                            if len(sub_cells) > 7
                            and sub_cells[7] is not None
                            and str(sub_cells[7]) != "-"
                            else None
                        )
                    except (ValueError, TypeError):
                        conv_id = None

                    # Only add rows that have meaningful byte_bit data and conv_id
                    if byte_bit and conv_id is not None:
                        block["rows"].append(
                            {
                                "byte_bit": byte_bit,
                                "label": label,
                                "qualifier_id": qual_id_int,
                                "default": default,
                                "size_str": size_str,
                                "conv_type": conv_type,
                                "conv_name": conv_name,
                                "conv_id": conv_id,
                                "excel_row_index": sub_row_idx,
                            }
                        )
                return block
        return {}

    def find_excel_row_by_byte(self, block, target_byte, target_bit):
        """Find Excel row matching specific byte/bit position"""
        for excel_row in block.get("rows", []):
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

            if excel_byte == target_byte and excel_bit == target_bit:
                if excel_row["conv_id"] is not None:
                    return excel_row

        return None

    def extract_all_bit_fields_from_byte(
        self,
        sheet_name: str,
        identifier: str,
        target_byte: int,
        xmit: str,
        norm: Dict[str, Any],
    ) -> List[LogicalDefinition]:
        """Extract all bit fields from a specific byte position in Excel"""
        bit_field_definitions = []

        # Find the Excel block for this identifier
        block = self.find_excel_block(sheet_name, identifier)
        if not block:
            return bit_field_definitions

        # Find all rows that match the target byte
        byte_rows = []
        for excel_row in block["rows"]:
            byte_bit = excel_row["byte_bit"]
            match = re.match(r"(\d+)\s*\[(\d+)\]", str(byte_bit))
            if match:
                excel_byte = int(match.group(1))
                excel_bit = int(match.group(2))
                if excel_byte == target_byte and excel_row["conv_id"] is not None:
                    byte_rows.append(
                        {**excel_row, "byte_index": excel_byte, "bit_index": excel_bit}
                    )

        # NEW: Keep only the first consecutive group of rows
        # Sort by excel_row_index to ensure proper ordering
        if len(byte_rows) > 1:
            byte_rows.sort(key=lambda x: x.get("excel_row_index", 0))

            # Find the first consecutive group
            first_consecutive_group = [byte_rows[0]]
            for i in range(1, len(byte_rows)):
                prev_row_idx = byte_rows[i - 1].get("excel_row_index", 0)
                curr_row_idx = byte_rows[i].get("excel_row_index", 0)

                # Check if current row is consecutive (gap of 1)
                if curr_row_idx - prev_row_idx == 1:
                    first_consecutive_group.append(byte_rows[i])
                else:
                    # Found a gap - stop and only keep the first group
                    print(
                        f"Found gap in bit field rows for byte {target_byte} in {identifier}: "
                        f"keeping first consecutive group (rows {first_consecutive_group[0].get('excel_row_index')}-"
                        f"{first_consecutive_group[-1].get('excel_row_index')}), "
                        f"discarding subsequent groups starting at row {curr_row_idx}"
                    )
                    break

            # Use only the first consecutive group
            byte_rows = first_consecutive_group

        # Create logical definitions for each bit field found
        for row in byte_rows:
            conv_id = row["conv_id"]
            conversion = self.conversions.get(conv_id)
            if not conversion:
                continue

            size = self.parse_size(row["size_str"])

            # Only include if it's actually a bit field (not a full byte)
            if size["bits"] and size["bits"] > 0 and size["bits"] < 8:
                # Create label with bit position info
                bit_range = f"bit {row['bit_index']}"
                if size["bits"] > 1:
                    end_bit = row["bit_index"] + size["bits"] - 1
                    bit_range = (
                        f"bits {row['bit_index']}-{end_bit}, {size['bits']} bits"
                    )

                label = f"{row['label']} ({bit_range})"

                # Create source trace
                source_trace = {
                    "primary_sheet": sheet_name,
                    "identifier_block": row.get("identifier_block", ""),
                    "rows_hint": f"Auto-extracted bit field from byte {target_byte}: {bit_range}",
                    "extraction_method": "bit_field_expansion",
                }

                # Check if this is a qualifier
                qualifier_key = (xmit.upper(), target_byte, row["bit_index"])
                is_qualifier = qualifier_key in self.qualifier_xmits

                qualifier_obj = None
                if is_qualifier and qualifier_key in self.qualifier_patterns:
                    qual_data = self.qualifier_patterns[qualifier_key]
                    qualifier_obj = Qualifier(
                        kind="qualifier",
                        id_=qual_data["id"],
                        pattern=qual_data["pattern"],
                    )

                log_def = LogicalDefinition(
                    ecu=self.ecu_filter,
                    xmit=xmit,
                    identifier_type=norm["identifier_type"],
                    identifier=norm["identifier"],
                    label=label,
                    rx_tx="RX",
                    byte_index=target_byte,
                    bit_index=row["bit_index"],
                    size_bytes=size["bytes"],
                    size_bits=size["bits"],
                    data_type=self.infer_data_type(conversion.kind, conversion),
                    conversion=conversion,
                    source_trace=source_trace,
                    qualifier=is_qualifier,
                    qualifier_obj=qualifier_obj,
                )
                bit_field_definitions.append(log_def)

        return bit_field_definitions

    def find_excel_row_by_field_name(
        self, sheet_name: str, identifier: str, field_name: str
    ) -> Dict[str, Any]:
        """Find a specific row in Excel by matching field name in the Byte / Bit Description column"""
        block = self.find_excel_block(sheet_name, identifier)
        if not block:
            return None

        # Clean up the field name for better matching
        # Remove $ prefix and convert to lowercase for comparison
        clean_field_name = field_name.lstrip("$").lower()
        # Handle camelCase to space separation
        clean_field_name = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean_field_name)

        # Search for the field name in the labels (Byte / Bit Description column)
        for row in block["rows"]:
            if row["label"]:
                label_clean = row["label"].lower()

                # Try exact match first
                if clean_field_name in label_clean:
                    # Extract byte and bit information from byte_bit column
                    byte_bit = row["byte_bit"]
                    byte_index = 0
                    bit_index = 0

                    # Parse byte[bit] format
                    match = re.match(r"(\d+)\s*\[(\d+)\]", str(byte_bit))
                    if match:
                        byte_index = int(match.group(1))
                        bit_index = int(match.group(2))
                    else:
                        # Handle simple byte format
                        try:
                            byte_index = int(str(byte_bit))
                            bit_index = 0
                        except (ValueError, TypeError):
                            continue

                    # Return the row with parsed byte/bit information
                    return {
                        **row,
                        "byte_index": byte_index,
                        "bit_index": bit_index,
                        "identifier_block": block["identifier_block"],
                    }

                # Try partial word matching for better flexibility
                field_words = clean_field_name.split()
                if len(field_words) > 1:
                    # Check if all words from field name appear in label
                    if all(word in label_clean for word in field_words):
                        # Extract byte and bit information from byte_bit column
                        byte_bit = row["byte_bit"]
                        byte_index = 0
                        bit_index = 0

                        # Parse byte[bit] format
                        match = re.match(r"(\d+)\s*\[(\d+)\]", str(byte_bit))
                        if match:
                            byte_index = int(match.group(1))
                            bit_index = int(match.group(2))
                        else:
                            # Handle simple byte format
                            try:
                                byte_index = int(str(byte_bit))
                                bit_index = 0
                            except (ValueError, TypeError):
                                continue

                        # Return the row with parsed byte/bit information
                        return {
                            **row,
                            "byte_index": byte_index,
                            "bit_index": bit_index,
                            "identifier_block": block["identifier_block"],
                        }

        # If no specific match found, return the first row with a conversion ID
        # This handles cases where we want to read the entire response
        for row in block["rows"]:
            if row["conv_id"] is not None:
                # Extract byte and bit information from byte_bit column
                byte_bit = row["byte_bit"]
                byte_index = 0
                bit_index = 0

                # Parse byte[bit] format
                match = re.match(r"(\d+)\s*\[(\d+)\]", str(byte_bit))
                if match:
                    byte_index = int(match.group(1))
                    bit_index = int(match.group(2))
                else:
                    # Handle simple byte format
                    try:
                        byte_index = int(str(byte_bit))
                        bit_index = 0
                    except (ValueError, TypeError):
                        continue

                # Return the row with parsed byte/bit information
                return {
                    **row,
                    "byte_index": byte_index,
                    "bit_index": bit_index,
                    "identifier_block": block["identifier_block"],
                }

        return None

    def extract_logical_definitions(self):
        """Extract logical definitions from both traditional logical IDs and substring operations"""
        print("\n" + "=" * 60)
        print("EXTRACTING LOGICAL DEFINITIONS")
        print("=" * 60)
        print(f"Total logical IDs to process: {len(self.logical_id_table)}")

        processed_count = 0
        for logical_id, logical_data in self.logical_id_table.items():
            processed_count += 1
            if processed_count % 10 == 0:
                print(
                    f"Progress: Processed {processed_count}/{len(self.logical_id_table)} logical IDs..."
                )

            print(f"\n[{processed_count}] Processing logical_id: {logical_id}")

            if logical_data["rx_tx"] != "RX":
                print(f"  -> Skipping (not RX, is {logical_data['rx_tx']})")
                continue  # Only process reads

            # Step 1: Get the XMIT for this logical ID
            xmit = logical_data["xmit"]
            print(f"  -> XMIT: {xmit}")

            # Step 2: Parse the XMIT to get service and identifier
            norm = self.normalize_xmit(xmit)
            if not norm:
                print(f"  -> Skipping (could not normalize XMIT)")
                continue
            print(
                f"  -> Service: {norm.get('service')}, Identifier: {norm.get('identifier')}"
            )

            # Step 3: Find the Excel sheet for this service
            sheet_name = self.get_sheet_for_service(norm["service"])
            if not sheet_name:
                print(f"  -> Skipping (no Excel sheet for service {norm['service']})")
                continue
            print(f"  -> Excel sheet: {sheet_name}")

            # NEW: Handle substring-based entries
            if logical_data.get("source_type") == "substring":
                print(f"  -> Processing as SUBSTRING operation")
                substring_op = logical_data.get("substring_operation")
                target_byte = substring_op["byte_index"]
                target_bit = 0
                print(f"  -> Target byte: {target_byte}, bit: {target_bit}")

                # Find matching Excel row
                print(f"  -> Finding Excel block...")
                block = self.find_excel_block(sheet_name, norm["identifier"])
                if not block:
                    print(f"  -> Skipping (Excel block not found)")
                    continue
                print(f"  -> Excel block found with {len(block.get('rows', []))} rows")

                matching_row = self.find_excel_row_by_byte(
                    block, target_byte, target_bit
                )
                if not matching_row:
                    continue

                # Get conversion from Excel
                conv_id = matching_row["conv_id"]
                conversion = self.conversions.get(conv_id)
                if not conversion:
                    continue

                size = self.parse_size(matching_row["size_str"])

                # Create label that includes substring info
                label = f"{matching_row['label']} (substring {substring_op['start']}:{substring_op['end']})"

                # Create source trace with substring details
                source_trace = {
                    "primary_sheet": sheet_name,
                    "identifier_block": matching_row.get("identifier_block", ""),
                    "rows_hint": f"Substring operation: {substring_op['source_line']}",
                    "extraction_method": "substring_parsing",
                }

                # Check if this xmit is a qualifier
                qualifier_key = (xmit.upper(), target_byte, target_bit)
                is_qualifier = qualifier_key in self.qualifier_xmits

                # Also check if this service is a qualifying service based on Excel summary table
                qualifier_detected_via_summary = False
                if not is_qualifier and norm.get("service"):
                    is_qualifier = self.is_qualifying_service(
                        norm["service"], norm.get("identifier")
                    )
                    if is_qualifier:
                        qualifier_detected_via_summary = True

                # Create Qualifier object if this is a qualifier
                qualifier_obj = None
                if is_qualifier:
                    if qualifier_key in self.qualifier_patterns:
                        # Use pattern from qualifier_patterns if available
                        qual_data = self.qualifier_patterns[qualifier_key]
                        qualifier_obj = Qualifier(
                            kind="qualifier",
                            id_=qual_data["id"],
                            pattern=qual_data["pattern"],
                        )
                    elif qualifier_detected_via_summary:
                        # Create qualifier object for summary-based detection
                        # Pattern format: (XMIT.Byte.Bit.Label [ByteLen.BitLen] = value)
                        pattern = (
                            f"({xmit}.{target_byte}.{target_bit}.{label} [0.1] = True)"
                        )
                        qualifier_obj = Qualifier(
                            kind="qualifier",
                            id_=None,  # No ID from summary table
                            pattern=pattern,
                        )

                log_def = LogicalDefinition(
                    ecu=logical_data["ecu"],
                    xmit=xmit,
                    identifier_type=norm["identifier_type"],
                    identifier=norm["identifier"],
                    label=label,
                    rx_tx=logical_data["rx_tx"],
                    byte_index=target_byte,
                    bit_index=target_bit,
                    size_bytes=size["bytes"],
                    size_bits=size["bits"],
                    data_type=self.infer_data_type(conversion.kind, conversion),
                    conversion=conversion,
                    source_trace=source_trace,
                    qualifier=is_qualifier,
                    qualifier_obj=qualifier_obj,
                )
                self.logical_defs.append(log_def)

                # NEW: If this is a bit field from substring, extract all other bit fields from the same byte
                if log_def.bit_field:  # Check if this is detected as a bit field
                    additional_bit_fields = self.extract_all_bit_fields_from_byte(
                        sheet_name, norm["identifier"], target_byte, xmit, norm
                    )

                    # Add all additional bit fields, avoiding duplicates
                    for additional_def in additional_bit_fields:
                        # Check if we already have this exact bit field
                        duplicate = False
                        for existing_def in self.logical_defs:
                            if (
                                existing_def.xmit == additional_def.xmit
                                and existing_def.byte_index == additional_def.byte_index
                                and existing_def.bit_index == additional_def.bit_index
                            ):
                                duplicate = True
                                break

                        if not duplicate:
                            self.logical_defs.append(additional_def)
                            print(
                                f"Auto-extracted bit field: {additional_def.label} at byte {additional_def.byte_index} bit {additional_def.bit_index}"
                            )

                continue

            # Step 4: Check if this is a field name-based entry or traditional byte/bit entry
            if "field_name" in logical_data and logical_data["field_name"]:
                # This is a ComServiceData field name entry
                field_name = logical_data["field_name"]
                print(f"  -> Processing as FIELD NAME entry: {field_name}")
                print(f"  -> Looking up field name in Excel...")
                matching_row = self.find_excel_row_by_field_name(
                    sheet_name, norm["identifier"], field_name
                )

                if not matching_row:
                    print(f"  -> Skipping (field name not found in Excel)")
                    continue
                print(f"  -> Field name matched in Excel")

                # Extract byte/bit from the matching row
                target_byte = matching_row["byte_index"]
                target_bit = matching_row["bit_index"]

            else:
                # Traditional approach: use byte/bit positions from logical_id_table
                target_byte = logical_data["byte_index"]
                target_bit = logical_data["bit_index"]
                print(f"  -> Processing as TRADITIONAL byte/bit entry")
                print(f"  -> Target byte: {target_byte}, bit: {target_bit}")

                if target_byte is None or target_bit is None:
                    print(f"  -> Skipping (byte or bit is None)")
                    continue

                # Find the identifier block in Excel
                print(f"  -> Finding Excel block...")
                block = self.find_excel_block(sheet_name, norm["identifier"])
                if not block:
                    print(f"  -> Skipping (Excel block not found)")
                    continue
                print(f"  -> Excel block found with {len(block.get('rows', []))} rows")

                # Find the specific Excel row that matches our byte/bit position
                print(
                    f"  -> Searching for matching row in {len(block['rows'])} Excel rows..."
                )
                matching_row = None
                row_search_count = 0
                for excel_row in block["rows"]:
                    row_search_count += 1
                    if row_search_count % 50 == 0:
                        print(f"     Searched {row_search_count} rows...")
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

                    if excel_byte == target_byte and excel_bit == target_bit:
                        if excel_row["conv_id"] is not None:  # Must have a conversion
                            matching_row = excel_row
                            print(
                                f"  -> Found matching row at byte {excel_byte}, bit {excel_bit}"
                            )
                            break  # Take the first matching row

                if not matching_row:
                    print(f"  -> Skipping (no matching row found in Excel)")
                    continue

            # Step 5: Create the logical definition
            print(f"  -> Creating logical definition...")
            conv_id = matching_row["conv_id"]
            conversion = self.conversions.get(conv_id)
            if not conversion:
                print(f"  -> Skipping (conversion {conv_id} not found)")
                continue
            print(f"  -> Conversion found: {conversion.kind} (ID: {conv_id})")

            size = self.parse_size(matching_row["size_str"])

            # Prefer Excel column conv_type over heuristic inference
            excel_dtype = (matching_row.get("conv_type") or "").strip()
            if excel_dtype:
                data_type = excel_dtype
            else:
                data_type = self.infer_data_type(conversion.kind, conversion)

            # Create source trace
            if "field_name" in logical_data and logical_data["field_name"]:
                source_trace = {
                    "primary_sheet": sheet_name,
                    "identifier_block": matching_row["identifier_block"],
                    "rows_hint": f"Word Logical Definitions table: XMIT {xmit} → RX Byte {target_byte} Bit {target_bit}",
                }
                label = logical_data["field_name"]  # Use the field name as label
            else:
                source_trace = {
                    "primary_sheet": sheet_name,
                    "identifier_block": matching_row.get("identifier_block", ""),
                    "rows_hint": f'{target_byte} [{target_bit}], {matching_row["label"]}',
                    "logical_id": logical_id,  # Include logical_id in trace
                }
                label = matching_row["label"]  # Use Excel label

            # Check if this xmit is a qualifier
            # The qualifier patterns include the full xmit (e.g., "21EA"), so use the full xmit
            qualifier_key = (xmit.upper(), target_byte, target_bit)
            is_qualifier = qualifier_key in self.qualifier_xmits

            # Also check if this service is a qualifying service based on Excel summary table
            qualifier_detected_via_summary = False
            if not is_qualifier and norm.get("service"):
                is_qualifier = self.is_qualifying_service(
                    norm["service"], norm.get("identifier")
                )
                if is_qualifier:
                    qualifier_detected_via_summary = True

            # Create Qualifier object - check both qualifier_xmits and Excel row qualifier_id
            qualifier_obj = None

            # First, try to get from matching_row's qualifier_id
            row_qualifier_id = (
                matching_row.get("qualifier_id") if matching_row else None
            )
            if row_qualifier_id:
                # Find the pattern for this qualifier ID
                matching_pattern = None
                for key, qual_data in self.qualifier_patterns.items():
                    if qual_data["id"] == row_qualifier_id:
                        matching_pattern = qual_data["pattern"]
                        break

                if matching_pattern:
                    qualifier_obj = Qualifier(
                        kind="qualifier", id_=row_qualifier_id, pattern=matching_pattern
                    )
                    is_qualifier = True

            # If not found in Excel row, check qualifier_xmits
            if (
                not qualifier_obj
                and is_qualifier
                and qualifier_key in self.qualifier_patterns
            ):
                qual_data = self.qualifier_patterns[qualifier_key]
                qualifier_obj = Qualifier(
                    kind="qualifier", id_=qual_data["id"], pattern=qual_data["pattern"]
                )

            # If still not found but detected via summary table, create a basic qualifier object
            if not qualifier_obj and qualifier_detected_via_summary:
                # Pattern format: (XMIT.Byte.Bit.Label [ByteLen.BitLen] = value)
                pattern = f"({xmit}.{target_byte}.{target_bit}.{label} [0.1] = True)"
                qualifier_obj = Qualifier(
                    kind="qualifier",
                    id_=None,  # No ID from summary table
                    pattern=pattern,
                )

            log_def = LogicalDefinition(
                ecu=logical_data["ecu"],
                xmit=xmit,
                identifier_type=norm["identifier_type"],
                identifier=norm["identifier"],
                label=label,
                rx_tx=logical_data["rx_tx"],
                byte_index=target_byte,
                bit_index=target_bit,
                size_bytes=size["bytes"],
                size_bits=size["bits"],
                data_type=data_type,
                conversion=conversion,
                source_trace=source_trace,
                qualifier=is_qualifier,
                qualifier_obj=qualifier_obj,
            )
            self.logical_defs.append(log_def)
            print(f"  -> ✓ Logical definition created: {label}")

        print(f"\n" + "=" * 60)
        print(f"COMPLETED: Extracted {len(self.logical_defs)} logical definitions")
        print("=" * 60)

    def create_aggregated_bit_fields(self):
        """
        Create aggregated bit field entries that combine all individual bit fields
        from the same byte into a single entry showing the total bit coverage.
        """
        # Group bit fields by (xmit, byte_index)
        bit_field_groups = {}

        for log_def in self.logical_defs:
            if not log_def.bit_field:
                continue

            key = (log_def.xmit, log_def.byte_index)
            if key not in bit_field_groups:
                bit_field_groups[key] = []
            bit_field_groups[key].append(log_def)

        # Create aggregated entries for groups with multiple bit fields
        aggregated_defs = []

        for (xmit, byte_index), bit_fields in bit_field_groups.items():
            # Only create aggregated entry if there are multiple bit fields
            if len(bit_fields) < 2:
                continue

            # Sort by bit_index to ensure proper ordering
            bit_fields_sorted = sorted(bit_fields, key=lambda x: x.bit_index)

            # Calculate total size_bits
            total_bits = sum(bf.size_bits for bf in bit_fields_sorted)

            # Find the minimum and maximum bit positions
            min_bit_index = min(bf.bit_index for bf in bit_fields_sorted)
            max_bit_index = max(
                bf.bit_index + bf.size_bits - 1 for bf in bit_fields_sorted
            )

            # Create label showing the bit range
            bit_range = f"bits {min_bit_index}-{max_bit_index}, {total_bits} bits"
            label = f"group of bits ({bit_range})"

            # Use the first bit field as template
            template = bit_fields_sorted[0]

            # Create a simple conversion for the aggregated field
            aggregated_conversion = Conversion(
                kind="identical",
                id_=None,
                name=f"Bit Group ({total_bits} bits)",
                units="",
                mask=self.calculate_mask(0, total_bits),
                length_type="Fixed",
                encoding_type="HEX",
            )

            # Create aggregated logical definition
            aggregated = LogicalDefinition(
                ecu=template.ecu,
                xmit=xmit,
                identifier_type=template.identifier_type,
                identifier=template.identifier,
                label=label,
                rx_tx=template.rx_tx,
                byte_index=byte_index,
                bit_index=min_bit_index,
                size_bytes=0,
                size_bits=total_bits,
                data_type="Table",
                conversion=aggregated_conversion,
                source_trace={
                    "primary_sheet": template.source_trace.get("primary_sheet", ""),
                    "identifier_block": template.source_trace.get(
                        "identifier_block", ""
                    ),
                    "rows_hint": f"Auto-extracted bit field from byte {byte_index}: {bit_range}",
                    "extraction_method": "bit_field_expansion",
                },
                bit_field=True,
            )

            aggregated_defs.append(aggregated)

            print(
                f"Created aggregated bit field for {xmit} byte {byte_index}: {total_bits} bits from {len(bit_fields_sorted)} components"
            )

        return aggregated_defs

    def find_best_excel_match(self, block, word_row, xmit):
        """Find the best Excel row match for a specific logical ID"""
        matching_rows = []

        # First, find all Excel rows that match the byte/bit position
        for excel_row in block.get("rows", []):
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

            if (
                excel_byte == word_row["byte_index"]
                and excel_bit == word_row["bit_index"]
                and excel_row["conv_id"] is not None
            ):
                matching_rows.append(excel_row)

        if not matching_rows:
            return None

        # If only one match, use it
        if len(matching_rows) == 1:
            return matching_rows[0]

        # Multiple matches - apply heuristics to pick the best one
        logical_id = word_row.get("logical_id", "")

        # For Engine Coolant Temperature (logical ID 31971), prefer temperature-related
        if logical_id == "31971" or "221003" in xmit:
            for row in matching_rows:
                label_lower = row["label"].lower()
                if any(
                    keyword in label_lower
                    for keyword in ["engine coolant", "coolant temp", "water temp"]
                ):
                    return row

        # For ETC Learn status (logical ID 36013), prefer ETC-related
        if logical_id == "36013" or "22383A" in xmit:
            for row in matching_rows:
                label_lower = row["label"].lower()
                if any(
                    keyword in label_lower
                    for keyword in ["etc learned", "etc", "throttle", "learn"]
                ):
                    return row

        # Fallback: return the first match with a meaningful name
        for row in matching_rows:
            if row["label"] and row["label"].strip():
                return row

        # Last resort: return the first match
        return matching_rows[0]

    def extract_xmit_definitions(self):
        # First, create a consolidated dictionary to avoid duplicates
        xmit_consolidated = {}

        for xmit, data in self.word_xmit_table.items():
            norm = self.normalize_xmit(xmit)
            if not norm:
                continue
            sheet_name = self.get_sheet_for_service(norm["service"])
            block = self.find_excel_block(sheet_name, norm["identifier"])
            if not block:
                continue

            purpose = (
                block["identifier_block"].split("-")[1].strip()
                if "-" in block["identifier_block"]
                else ""
            )
            io_control = norm.get("io_control")

            # Get all payload variations for this xmit
            proc_list = self.procedure_writes.get(xmit, [])
            if not proc_list:
                # Create a single entry without payload info if none found
                proc_list = [{"payload_hex": None, "value_to_write_variable": ""}]

            # Create unique key for deduplication (exclude payload-specific info)
            base_key = (data["ecu"], xmit, norm["service"], norm["identifier"])

            if base_key not in xmit_consolidated:
                # Create the base definition
                source_trace = {
                    "sheet": sheet_name,
                    "identifier_block": block["identifier_block"],
                    "rows_hint": norm.get("io_control", {}).get("control_type", "")
                    + " - IO Control ...",
                }

                # Check for TX carry-through
                extra_kwargs = {}
                for word_row in self.word_logical_table.get(xmit, []):
                    if word_row["rx_tx"] == "TX":
                        for excel_row in block["rows"]:
                            byte_bit = excel_row["byte_bit"]
                            match = re.match(r"(\d+)\s*\[(\d+)\]", byte_bit)
                            if match:
                                excel_byte = int(match.group(1))
                                excel_bit = int(match.group(2))
                            else:
                                excel_byte = int(byte_bit)
                                excel_bit = 0
                            if (
                                excel_byte == word_row["byte_index"]
                                and excel_bit == word_row["bit_index"]
                            ):
                                conv_id = excel_row["conv_id"]
                                conversion = self.conversions.get(conv_id)

                                # Prefer Excel column conv_type over heuristic inference
                                excel_dtype = (excel_row.get("conv_type") or "").strip()
                                if excel_dtype:
                                    data_type = excel_dtype
                                else:
                                    data_type = (
                                        self.infer_data_type(
                                            conversion.kind, conversion
                                        )
                                        if conversion
                                        else None
                                    )
                                extra_kwargs = {
                                    "label": excel_row["label"],
                                    "rx_tx": "TX",
                                    "byte_index": excel_byte,
                                    "bit_index": excel_bit,
                                    "size_bytes": self.parse_size(
                                        excel_row["size_str"]
                                    )["bytes"],
                                    "size_bits": self.parse_size(excel_row["size_str"])[
                                        "bits"
                                    ],
                                    "data_type": data_type,
                                    "conversion": conversion,
                                }
                                break

                xmit_consolidated[base_key] = {
                    "base_info": {
                        "ecu": data["ecu"],
                        "xmit": xmit,
                        "service": norm["service"],
                        "subfunction": norm.get("subfunction"),
                        "identifier_type": norm["identifier_type"],
                        "identifier": norm["identifier"],
                        "purpose": purpose,
                        "positive_response_prefix": norm["positive_response_prefix"],
                        "io_control": io_control,
                        "source_trace": source_trace,
                        **extra_kwargs,
                    },
                    "payload_variations": [],
                }

            # Add all payload variations to this base definition
            for proc in proc_list:
                value_to_write_variable = proc.get("value_to_write_variable", "")
                payload_hex = None
                xmit_full = None

                # Handle variable references vs fixed hex values
                if value_to_write_variable and value_to_write_variable.startswith("$"):
                    # For variable references, try to resolve the variable value if available
                    resolved_value = self.variables.get(value_to_write_variable)
                    if resolved_value and resolved_value != "placeholder":
                        # Create entry with resolved hex value
                        payload_hex = resolved_value
                        xmit_full = xmit + payload_hex
                    else:
                        # Keep as variable reference only
                        payload_hex = None
                        xmit_full = None
                elif proc.get("payload_hex"):
                    # For fixed hex values
                    payload_hex = proc.get("payload_hex")
                    xmit_full = xmit + payload_hex
                else:
                    # Try to get from IO control parameters as fallback
                    io_params = norm.get("io_control", {}).get("parameters", "")
                    if io_params and not io_params.startswith("$"):
                        payload_hex = io_params.lstrip("$")
                        xmit_full = xmit + payload_hex if payload_hex else None

                xmit_consolidated[base_key]["payload_variations"].append(
                    {
                        "payload_hex": payload_hex,
                        "xmit_full": xmit_full,
                        "value_to_write_variable": value_to_write_variable,
                    }
                )

        # Now create XmitDefinition objects - for now, create one per unique payload
        # This maintains compatibility while reducing duplication
        for base_key, consolidated in xmit_consolidated.items():
            base_info = consolidated["base_info"]

            # If there's only one payload variation, create a single entry
            payload_variations = consolidated["payload_variations"]
            if len(payload_variations) <= 1:
                proc = payload_variations[0] if payload_variations else {}
                xmit_def = XmitDefinition(
                    payload_hex=proc.get("payload_hex"),
                    xmit_full=proc.get("xmit_full"),
                    value_to_write_variable=proc.get("value_to_write_variable", ""),
                    **base_info,
                )
                self.xmit_defs.append(xmit_def)
            else:
                # Create separate entries for significantly different payloads only
                # Group by payload to avoid true duplicates
                unique_payloads = {}
                for proc in payload_variations:
                    payload_key = proc.get("payload_hex", "")
                    if payload_key not in unique_payloads:
                        unique_payloads[payload_key] = proc

                # Create one entry per unique payload
                for proc in unique_payloads.values():
                    xmit_def = XmitDefinition(
                        payload_hex=proc.get("payload_hex"),
                        xmit_full=proc.get("xmit_full"),
                        value_to_write_variable=proc.get("value_to_write_variable", ""),
                        **base_info,
                    )
                    self.xmit_defs.append(xmit_def)

    def infer_data_type(self, kind: str, conversion: Conversion) -> str:
        if kind == "identical":
            return "HEX"
        elif kind == "linear":
            # Better mapping for linear conversions - prefer "Signed" for most cases
            if "Signed" in conversion.name or (
                conversion.scaled_min is not None and conversion.scaled_min < 0
            ):
                return "Signed"
            # For positive linear values, still use "Signed" to match ideal format
            return "Signed"
        elif kind == "table":
            return "Table"
        return "HEX"  # Default

    def dedup_cross_category(self):
        xmit_set = {(def_.ecu, def_.xmit) for def_ in self.logical_defs}
        self.xmit_defs = [
            def_ for def_ in self.xmit_defs if (def_.ecu, def_.xmit) not in xmit_set
        ]

    def build_output_json(self) -> Dict[str, Any]:
        # Determine source file names
        word_filename = ""
        excel_filename = ""

        if self.word_path:
            word_filename = os.path.basename(self.word_path)
        elif self.processed_txt_path:
            # If using processed file, derive original name
            processed_name = os.path.basename(self.processed_txt_path)
            if processed_name.endswith("_processed.txt"):
                word_filename = processed_name.replace("_processed.txt", ".docx")
            else:
                word_filename = processed_name

        if self.excel_path:
            excel_filename = os.path.basename(self.excel_path)

        return {
            "meta": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "ecu": self.ecu_filter,
                "source": {
                    "word": word_filename,
                    "excel": excel_filename,
                },
            },
            "logical_definitions": [def_.to_dict() for def_ in self.logical_defs],
            "xmit_definitions": [def_.to_dict() for def_ in self.xmit_defs],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract command data from Word and Excel"
    )
    parser.add_argument("--word", help="Path to Word file")
    parser.add_argument("--excel", required=True, help="Path to Excel file")
    parser.add_argument("--ecu", default="PCM", help="ECU filter")
    parser.add_argument(
        "--processed", help="Direct path to processed text file (optional)"
    )
    parser.add_argument(
        "--output",
        help="Output JSON file path (optional, defaults to extracted_data.json)",
    )
    args = parser.parse_args()

    # Validate arguments
    if not args.processed and not args.word:
        parser.error("Either --word or --processed must be provided")

    extractor = DataExtractor(args.word, args.excel, args.ecu, args.processed)
    output = extractor.run()

    # Determine output file path
    if args.output:
        output_path = args.output
    else:
        # Default to same directory as the Word file or processed file
        if args.word:
            base_dir = os.path.dirname(args.word)
        elif args.processed:
            base_dir = os.path.dirname(args.processed)
        else:
            base_dir = "."
        output_path = os.path.join(base_dir, "extracted_data.json")

    # Save to JSON file
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        print(f"Successfully saved extracted data to: {output_path}")
    except Exception as e:
        print(f"Error saving JSON file: {e}")
        # Fallback to console output
        print("JSON output:")
        print(json.dumps(output, indent=2))
