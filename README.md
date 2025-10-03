# JSON to Excel Processor

This project combines the functionality of `extract_command_data.py` and `map_json_to_excel.py` into a single, streamlined solution for processing JSON data and mapping it to Excel templates.

## Overview

The `JsonToExcelProcessor` takes:
- **Input**: Raw JSON data file + Excel template file  
- **Output**: Mapped Excel file with processed data

## Features

- **Data Extraction**: Processes complex JSON containing flow and command definitions
- **Data Transformation**: Converts raw data into structured format with proper labeling
- **Excel Mapping**: Maps processed data to Excel template with automatic value normalization
- **Error Handling**: Comprehensive error handling and validation
- **Configurable**: Customizable sheet names, header rows, and data start positions

## Quick Start

### Basic Usage

```python
from json_to_excel_processor import JsonToExcelProcessor

# Create processor instance
processor = JsonToExcelProcessor()

# Process files
result = processor.process(
    input_json_path="your_data.json",
    template_excel_path="your_template.xlsx", 
    output_excel_path="output.xlsx"
)

print(f"Output saved to: {result}")
```

### Command Line Usage

```cmd
python json_to_excel_processor.py input.json template.xlsx output.xlsx
```

With custom options:
```cmd
python json_to_excel_processor.py input.json template.xlsx output.xlsx --data-sheet "Data" --header-row 2 --start-row 5
```

### Example Script

Run the provided example:
```cmd
python example_usage.py
```

## Configuration Options

| Parameter | Default | Description |
|-----------|---------|-------------|
| `data_sheet_name` | "Data" | Name of the worksheet in the template |
| `header_row` | 2 | Row number containing column headers |
| `start_row` | 5 | Row number where data insertion begins |

## File Requirements

### Input JSON Structure
Your JSON file should contain:
```json
{
  "flow": [...],
  "commands": {
    "logical_definitions": [...],
    "xmit_definitions": [...]
  }
}
```

### Excel Template Requirements
- Must contain a worksheet with the specified name (default: "Data")
- Headers must be present at the specified row (default: row 2)
- Data will be inserted starting at the specified row (default: row 5)

## Data Processing

The processor extracts and transforms the following data types:

### Read Operations
- **read_response**: Basic response data
- **read_live_data**: Live data with conversion formulas and units

### Write Operations  
- **write_plain**: Simple write operations
- **write_add**: Write operations with additional parameters

### Generated Columns
- Message_Name, Action, Label
- Response data (Res_*): Byte size, bit size, positions, formulas, etc.
- Request data (Req_*): Byte size, bit size, positions, formulas, etc.  
- Request/Response hex data

## Error Handling

The processor handles:
- Missing input files
- Invalid JSON format
- Missing template sheets
- Missing headers
- Data conversion errors

## Dependencies

```
openpyxl>=3.0.0
```

Install with:
```cmd
pip install openpyxl
```

## Example Files

- `json_to_excel_processor.py` - Main processor class
- `example_usage.py` - Usage demonstration
- Your existing files work as input:
  - `merged_flow_and_commands_adjusted_etc.json`
  - Excel templates (`SF_Template.xlsx`, etc.)

## Migration from Separate Files

If you were using the separate files before:

**Old way:**
```python
# Step 1: Extract data
python extract_command_data.py  # Creates extracted_command_data.json

# Step 2: Map to Excel  
python map_json_to_excel.py     # Uses extracted_command_data.json + template
```

**New way:**
```python
# Single step
processor = JsonToExcelProcessor()
processor.process("input.json", "template.xlsx", "output.xlsx")
```

## Support

For issues or questions about the processor, check:
1. File paths are correct and files exist
2. JSON structure matches expected format
3. Excel template contains required sheet and headers
4. All dependencies are installed
