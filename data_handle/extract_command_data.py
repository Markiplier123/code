import json
import re
from collections import OrderedDict


def to_title_case(camel_str):
    """Convert camelCase or PascalCase to Title Case with spaces."""
    result = re.sub(r"(?<!^)(?=[A-Z])", " ", camel_str)
    return result.title()


def extract_item_name_token(name):
    """Extract meaningful token for Item_Name from a name string.

    If last token after underscore is numeric, take the token before it.
    Otherwise, take the last token.

    Examples:
    - serviceStatus_2 → serviceStatus
    - leftFrontLevelAdjustingStatus → leftFrontLevelAdjustingStatus
    - someValue_123 → someValue
    """
    if not name or "_" not in name:
        return name

    tokens = name.split("_")
    if len(tokens) < 2:
        return name

    last_token = tokens[-1]

    # Check if last token is purely numeric
    if last_token.isdigit():
        # Take the token before the numeric suffix
        return tokens[-2] if len(tokens) >= 2 else last_token
    else:
        # Take the last token as usual
        return last_token


def parse_name_components(name):
    """Parse name string into components: xmit, byte_index, size_bytes, bit_index, size_bits, tail."""
    # Pattern should match: <xmit>_<byte_index>_<size_bytes>_<bit_index>_<size_bits>_<tail>
    # where size_bits is optional
    pattern = r"^([A-Fa-f0-9]+)_(\d+)_(\d+)_(\d+)_(\d+)_(.+)$"
    match = re.match(pattern, name)
    if match:
        return {
            "xmit": match.group(1),
            "byte_index": int(match.group(2)),
            "size_bytes": int(match.group(3)),
            "bit_index": int(match.group(4)),
            "size_bits": int(match.group(5)),
            "tail": match.group(6),
        }

    # Try pattern without size_bits: <xmit>_<byte_index>_<size_bytes>_<bit_index>_<tail>
    pattern_no_size_bits = r"^([A-Fa-f0-9]+)_(\d+)_(\d+)_(\d+)_(.+)$"
    match = re.match(pattern_no_size_bits, name)
    if match:
        return {
            "xmit": match.group(1),
            "byte_index": int(match.group(2)),
            "size_bytes": int(match.group(3)),
            "bit_index": int(match.group(4)),
            "size_bits": None,
            "tail": match.group(5),
        }

    return None


def normalize_label(label):
    """Normalize label for fuzzy matching (case-insensitive, no spaces/punctuation)."""
    return re.sub(r"[^a-zA-Z0-9]", "", label.lower()) if label else ""


def is_non_empty(value):
    """Check if a value is non-empty (not None, not empty string, not empty after strip)."""
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    return bool(value)


def scan_flow_for_variable_usage(flow_steps, variable):
    """Scan all flow steps recursively for variable usage and return usage flags."""
    usage_flags = {"has_livedata": False, "has_compare": False, "has_message": False}

    def scan_step(step):
        if not isinstance(step, dict):
            return

        action = step.get("action", "").lower()

        # Scan all string values in the step
        def scan_value(value):
            if isinstance(value, str):
                # Look for variable tokens matching $[A-Za-z_]\w*
                tokens = re.findall(r"\$[A-Za-z_]\w*", value)
                for token in tokens:
                    # Handle special case: if token starts with str/Str, map to base variable
                    base_token = token
                    if token.lower().startswith("$str"):
                        # Extract base variable name (e.g., $strEngineTemp -> $engineTemp)
                        base_name = token[4:]  # Remove $str
                        if base_name:
                            # Convert first character to lowercase to match variable naming
                            base_name = (
                                base_name[0].lower() + base_name[1:]
                                if len(base_name) > 1
                                else base_name.lower()
                            )
                            base_token = "$" + base_name

                    if base_token == variable or token == variable:
                        # Classify based on action
                        if action and "livedata" in action:
                            usage_flags["has_livedata"] = True
                        elif action and "branch" in action:
                            usage_flags["has_compare"] = True
                        elif action and "display" in action:
                            usage_flags["has_message"] = True
                        else:
                            # Check content context for classification
                            if "livedata" in value.lower():
                                usage_flags["has_livedata"] = True
                            elif any(
                                keyword in value.lower()
                                for keyword in ["compare", "branch", "condition", "if"]
                            ):
                                usage_flags["has_compare"] = True
                            elif any(
                                keyword in value.lower()
                                for keyword in ["display", "message", "show"]
                            ):
                                usage_flags["has_message"] = True
            elif isinstance(value, dict):
                for v in value.values():
                    scan_value(v)
            elif isinstance(value, list):
                for item in value:
                    scan_value(item)

        # Scan all values in the step
        scan_value(step)

        # Recursively scan nested structures
        for key in ["children", "steps", "sub_step", "branches", "flow"]:
            if key in step:
                nested = step[key]
                if isinstance(nested, list):
                    for nested_step in nested:
                        scan_step(nested_step)
                elif isinstance(nested, dict):
                    scan_step(nested)

    # Scan all flow steps
    if isinstance(flow_steps, list):
        for step in flow_steps:
            scan_step(step)
    elif isinstance(flow_steps, dict):
        scan_step(flow_steps)

    return usage_flags


def classify_read_item(item_name, store_var, conversion, flow_steps):
    """Classify read item based on type and usage according to prompt specifications."""

    # Determine item type based on conversion
    if conversion and conversion.get("kind") == "table":
        item_type = "NON_DEC"
    else:
        # conversion.kind == "linear" OR conversion.kind != "table" OR conversion.kind missing
        item_type = "DEC"

    # Check where this item appears in the flow
    usage_flags = {"has_livedata": False, "has_compare": False, "has_message": False}

    def check_step_for_item(step):
        """Check if the item appears in a specific step."""
        if not isinstance(step, dict):
            return False

        # Convert step to string and check if item name appears
        step_str = json.dumps(step).lower()
        return item_name.lower() in step_str

    # Scan all flow steps for the item
    if isinstance(flow_steps, list):
        for step in flow_steps:
            if not isinstance(step, dict):
                continue

            action = step.get("action", "").lower()

            # Check if this item appears in this step
            if check_step_for_item(step):
                if action == "livedata":
                    usage_flags["has_livedata"] = True
                elif action == "branch":
                    usage_flags["has_compare"] = True
                elif action == "display":
                    usage_flags["has_message"] = True

    # Also check using the original variable scanning as fallback
    if store_var:
        var_usage = scan_flow_for_variable_usage(flow_steps, store_var)
        usage_flags["has_livedata"] = (
            usage_flags["has_livedata"] or var_usage["has_livedata"]
        )
        usage_flags["has_compare"] = (
            usage_flags["has_compare"] or var_usage["has_compare"]
        )
        usage_flags["has_message"] = (
            usage_flags["has_message"] or var_usage["has_message"]
        )

    # Apply classification rules
    if item_type == "DEC":
        if usage_flags["has_livedata"] and usage_flags["has_compare"]:
            return "read_DEC_hybrid"
        elif usage_flags["has_compare"]:
            return "read_DEC_compare"
        else:
            return "read_DEC_livedata"

    else:  # item_type == "NON_DEC"
        if (
            usage_flags["has_livedata"]
            and not usage_flags["has_compare"]
            and not usage_flags["has_message"]
        ):
            return "read_NON_DEC_livedata"
        elif (
            usage_flags["has_compare"]
            and not usage_flags["has_livedata"]
            and not usage_flags["has_message"]
        ):
            return "read_NON_DEC_compare"
        elif (
            usage_flags["has_message"]
            and not usage_flags["has_livedata"]
            and not usage_flags["has_compare"]
        ):
            return "read_NON_DEC_message"
        else:
            return "read_NON_DEC_default"  # multi-use or no usage


def iterate_all_livedata_names(step):
    """Extract all item names from livedata_show, items, and sub_step as per prompt."""
    names = []

    # Handle step.items[] (existing logic)
    items = step.get("items", [])
    for item in items:
        name = item.get("name")
        if name:
            names.append(name)

    # Handle step.livedata_show (new requirement from prompt)
    livedata_show = step.get("livedata_show")
    if livedata_show:
        # Handle as object with items
        if isinstance(livedata_show, dict) and "items" in livedata_show:
            for item in livedata_show.get("items", []):
                name = item.get("name")
                if name:
                    names.append(name)
        # Handle as array
        elif isinstance(livedata_show, list):
            for entry in livedata_show:
                if isinstance(entry, dict) and "items" in entry:
                    for item in entry.get("items", []):
                        name = item.get("name")
                        if name:
                            names.append(name)
                # Handle direct name entries if any
                elif isinstance(entry, dict) and "name" in entry:
                    name = entry.get("name")
                    if name:
                        names.append(name)

    # Handle step.sub_step[] (new requirement for sub-steps)
    sub_steps = step.get("sub_step", [])
    for sub_step in sub_steps:
        # Get items from each sub-step
        sub_items = sub_step.get("items", [])
        for item in sub_items:
            name = item.get("name")
            if name:
                names.append(name)

        # Also handle livedata_show within sub-steps if it exists
        sub_livedata_show = sub_step.get("livedata_show")
        if sub_livedata_show:
            if isinstance(sub_livedata_show, dict) and "items" in sub_livedata_show:
                for item in sub_livedata_show.get("items", []):
                    name = item.get("name")
                    if name:
                        names.append(name)
            elif isinstance(sub_livedata_show, list):
                for entry in sub_livedata_show:
                    if isinstance(entry, dict) and "items" in entry:
                        for item in entry.get("items", []):
                            name = item.get("name")
                            if name:
                                names.append(name)

    return names


def derive_positive_response(frame_bytes):
    """Derive positive response by replacing service ID with positive response."""
    if not frame_bytes or not isinstance(frame_bytes, str):
        return None
    parts = frame_bytes.split()
    if len(parts) < 2:
        return None

    # Extended service ID mappings as per prompt requirements
    service_mappings = {
        "22": "62",
        "31": "71",
        "2F": "6F",
        "2E": "6E",
        "21": "61",
        "3D": "7D",
        "34": "74",
        "35": "75",
        "36": "76",
        "37": "77",
        "10": "50",
        "11": "51",
        "27": "67",
        "28": "68",
        "85": "C5",
    }

    # Special handling for frames starting with 10 (length/header)
    if parts[0].upper() == "10":
        # For frames starting with 10, service ID is at position 2
        if len(parts) < 3:
            return None
        service_id = parts[2].upper()
        positive_service_id = service_mappings.get(service_id)
        if not positive_service_id:
            return None
        parts[2] = positive_service_id
        return " ".join(parts)
    else:
        # Standard handling - service ID at position 1
        service_id = parts[1].upper()
        positive_service_id = service_mappings.get(service_id)
        if not positive_service_id:
            return None
        parts[1] = positive_service_id
        return " ".join(parts)


def create_base_row():
    """Create a base row template with all fields initialized properly per prompt."""
    return {
        "Message_Name": None,
        "Item_Name(LiveData)": None,
        "Action": None,
        "Label": None,
        "Res_Byte_Size": None,
        "Res_Bit_Size": None,
        "Res_Byte_Pos": None,
        "Res_Bit_Pos": None,
        "Res_Sign": None,
        "Res_Float_Point": None,
        "Res_Unit": None,
        "Res_Endian": None,
        "Res_Formula_ID": None,
        "Res_Formula": None,
        "Res_a(Dec)": None,
        "Res_b(Dec)": None,
        "Res_Min": None,  # Will be set to 'N/A' for read actions
        "Res_Max": None,  # Will be set to 'N/A' for read actions
        "Req_Byte_Size": None,
        "Req_Bit_Size": None,
        "Req_Byte_Pos": None,
        "Req_Bit_Pos": None,
        "Req_Sign": None,
        "Req_Float_Point": None,
        "Req_Unit": None,
        "Req_Endian": None,
        "Req_Formula_ID": None,
        "Req_Formula": None,
        "Req_a(Dec)": None,
        "Req_b(Dec)": None,
        "Request": None,
        "Response": None,
    }


def create_row_with_base_data(
    message_name, item_name, action, label, request, response
):
    """Create a row with base data populated and proper defaults per prompt."""
    row = create_base_row()
    row.update(
        {
            "Message_Name": message_name,
            "Item_Name(LiveData)": item_name,
            "Action": action,
            "Label": label,
            "Request": request,
            "Response": response,
        }
    )

    # Special logic for read_response: all Res_* and Req_* fields should be null
    if label == "read_response":
        # All Res_* and Req_* fields remain null (already set by create_base_row)
        # Only keep the basic fields populated above
        return row

    # Special logic for write_plain: similar to read_response, all Res_* and Req_* fields should be null
    if label == "write_plain":
        # All Res_* and Req_* fields remain null (already set by create_base_row)
        # Only keep the basic fields populated above
        return row

    # Set proper defaults based on action and label per prompt specifications
    if action == "read":
        # Handle different read classifications
        if label.startswith("read_") and label != "read_response":
            # For all read classifications except read_response
            if label in ["read_DEC_compare", "read_NON_DEC_compare"]:
                # Compare types don't fill Item_Name(LiveData) and have special formula handling
                row["Res_Min"] = "N/A"
                row["Res_Max"] = "N/A"
                row["Res_a(Dec)"] = 1
                row["Res_b(Dec)"] = 0
            else:
                # Other read types (livedata, hybrid, message, default)
                row["Res_Min"] = "N/A"
                row["Res_Max"] = "N/A"
                row["Res_a(Dec)"] = 1
                row["Res_b(Dec)"] = 0
        # Req fields should be null for read actions
        row["Req_a(Dec)"] = None
        row["Req_b(Dec)"] = None
    elif action == "write":
        # For write actions, Res_Min/Res_Max should be null, Req coefficients should be set
        row["Res_Min"] = None
        row["Res_Max"] = None
        row["Res_a(Dec)"] = None
        row["Res_b(Dec)"] = None
        row["Req_a(Dec)"] = 1
        row["Req_b(Dec)"] = 0
        # Set formula for write actions based on conversion kind - default to FormulaID_0007
        row["Req_Formula_ID"] = "FormulaID_0007"
        row["Req_Formula"] = "f(x)= a*x(HEX)+b"
        # Write actions always have null Req_Sign, Req_Float_Point, Req_Endian
        row["Req_Sign"] = None
        row["Req_Float_Point"] = None
        row["Req_Endian"] = None

    return row


def determine_formula_info(size_bits, conversion, data_type=None, classification=None):
    """Determine formula ID, formula string, a, and b values based on conversion data and classification per prompt specs."""

    # Handle special cases for NON_DEC_compare classification
    if classification == "read_NON_DEC_compare":
        return "FormulaID_0002", "f(x)= a*x+b(HEX)", 1, 0

    # Handle NON_DEC_livedata with special formula
    if classification == "read_NON_DEC_livedata":
        return "FormulaID_0005", "f(x)= x&a", None, None

    # Original logic for other cases
    if size_bits > 0:
        return "FormulaID_0003", "f(x)= a*x+b(BIN)", 1, 0
    elif conversion.get("kind") == "table":
        return "FormulaID_0002", "f(x)= a*x+b(HEX)", 1, 0
    elif data_type == "HEX":  # Check for HEX data type
        return "FormulaID_0002", "f(x)= a*x+b(HEX)", 1, 0
    else:  # conversion.kind == "linear" or other/default case
        factor_m = conversion.get("factor_m")
        offset_b = conversion.get("offset_b")
        return (
            "FormulaID_0001",
            "f(x)= a*x+b(DEC)",
            factor_m if factor_m is not None else 1,
            offset_b if offset_b is not None else 0,
        )


def add_row_if_unique(rows, seen, row):
    """Add row to rows list if it's unique based on Message_Name and Label."""
    key = (row["Message_Name"], row["Label"])
    if key not in seen:
        seen.add(key)
        rows.append(row)


def match_logical_definition(name, flow_xmit, logical_definitions):
    """Match logical definition by xmit and positional data or fuzzy label."""
    components = parse_name_components(name)
    if not components:
        return None
    xmit = components["xmit"] or flow_xmit
    for ld in logical_definitions:
        if ld.get("xmit") != xmit:
            continue
        if (
            ld.get("byte_index") == components["byte_index"]
            and ld.get("size_bytes") == components["size_bytes"]
            and ld.get("bit_index") == components["bit_index"]
            and (
                components["size_bits"] is None
                or ld.get("size_bits") == components["size_bits"]
            )
        ):
            return ld
    # Fallback to fuzzy label matching
    norm_tail = normalize_label(components["tail"])
    for ld in logical_definitions:
        if ld.get("xmit") == xmit and normalize_label(ld.get("label")) == norm_tail:
            return ld
    return None


def extract_command_data(json_data):
    """
    Extract command data from JSON according to the prompt specifications.

    COMPREHENSIVE IMPLEMENTATION with READ command classification logic:

    1. COMPLETE livedata_show support (object or array) with items[].name
    2. PROPER Item_Name(LiveData) processing: last token after underscore + Title Case conversion
    3. READ COMMAND CLASSIFICATION into 7 categories:
       - read_DEC_livedata: DEC type with livedata usage
       - read_DEC_compare: DEC type with compare usage (no Item_Name)
       - read_DEC_hybrid: DEC type with both livedata and compare usage
       - read_NON_DEC_livedata: NON_DEC type with only livedata usage (FormulaID_0005)
       - read_NON_DEC_compare: NON_DEC type with only compare usage (FormulaID_0002, no Item_Name)
       - read_NON_DEC_message: NON_DEC type with only message usage
       - read_NON_DEC_default: NON_DEC type with multi-use or no usage
    4. ITEM TYPE CLASSIFICATION: DEC (linear/other) vs NON_DEC (table conversion)
    5. USAGE DETECTION: Recursive flow scanning for variable tokens ($variable)
    6. CORRECT decimal places logic: scaled_min first, then scaled_max fallback
    7. FIXED formula assignment for all scenarios:
       - Various read classifications with specific formula rules
       - write actions: always FormulaID_0007 with f(x)= a*x(HEX)+b
    5. PROPER Res_Min/Res_Max handling: use scaled values or 'N/A' for reads, null for writes
    6. CORRECT Res_a/Res_b: factor_m/offset_b for FormulaID_0001, else 1/0 for reads
    7. FIXED Req_a/Req_b: always 1/0 for writes, null for reads
    8. PROPER Endian logic: 'High_Low' when size_bits=0/null, 'N/A' when size_bits>0, null when no match
    9. EXTENDED service ID mappings for response derivation
    10. ENHANCED non-empty value checking for write classification
    11. PROPER null vs 'N/A' handling per prompt specifications
    12. CORRECT field defaults for write actions (Req_Sign, Req_Float_Point, Req_Endian always null)
    """
    flow = json_data.get("flow", [])
    commands = json_data.get("commands", {})
    logical_definitions = commands.get("logical_definitions", [])
    xmit_definitions = commands.get("xmit_definitions", [])

    rows = []
    seen = set()  # For deduplication by (Message_Name, Label)

    for step in flow:
        action = step.get("action", "").lower()
        fcc = step.get("full_command_can", {})
        fcc_name = fcc.get("name")
        fcc_frame_bytes = fcc.get("frame_bytes")
        response_bytes = derive_positive_response(fcc_frame_bytes)
        xmit = step.get("xmit")

        # Handle regular steps with actions
        if action in ["read", "write"]:
            if action == "read":
                # Handle read_response
                if fcc_name:
                    row = create_row_with_base_data(
                        fcc_name,
                        "N/A",
                        "read",
                        "read_response",
                        fcc_frame_bytes,
                        response_bytes,
                    )
                    add_row_if_unique(rows, seen, row)

                # Handle read_response for sub-steps
                sub_steps = step.get("sub_step", [])
                for sub_step in sub_steps:
                    sub_fcc = sub_step.get("full_command_can", {})
                    sub_fcc_name = sub_fcc.get("name")
                    sub_fcc_frame_bytes = sub_fcc.get("frame_bytes")
                    sub_response_bytes = derive_positive_response(sub_fcc_frame_bytes)
                    if sub_fcc_name:
                        row = create_row_with_base_data(
                            sub_fcc_name,
                            "N/A",
                            "read",
                            "read_response",
                            sub_fcc_frame_bytes,
                            sub_response_bytes,
                        )
                        add_row_if_unique(rows, seen, row)

                # Handle classified read data - use new function to get all names
                names = iterate_all_livedata_names(step)
                for name in names:
                    if not name:
                        continue
                    # Build Item_Name(LiveData) - extract meaningful token and convert to Title Case
                    meaningful_token = extract_item_name_token(name)
                    item_label = to_title_case(meaningful_token)

                    # Match logical definition
                    ld = match_logical_definition(name, xmit, logical_definitions)

                    # Determine parent frame bytes - check if this name comes from a sub-step
                    parent_frame_bytes = fcc_frame_bytes
                    parent_response_bytes = response_bytes

                    # Check if this name comes from a sub-step
                    for sub_step in sub_steps:
                        sub_items = sub_step.get("items", [])
                        for sub_item in sub_items:
                            if sub_item.get("name") == name:
                                sub_fcc = sub_step.get("full_command_can", {})
                                parent_frame_bytes = (
                                    sub_fcc.get("frame_bytes") or parent_frame_bytes
                                )
                                parent_response_bytes = (
                                    derive_positive_response(parent_frame_bytes)
                                    or parent_response_bytes
                                )
                                break

                    # If still using default and step has items, use step's command
                    if parent_frame_bytes == fcc_frame_bytes and step.get("items"):
                        parent_frame_bytes = fcc_frame_bytes
                        parent_response_bytes = response_bytes

                    if ld:
                        conversion = ld.get("conversion", {})
                        size_bits = ld.get("size_bits") or 0

                        # Determine store variable for classification
                        # First check if the item itself has a store_as field
                        item_store_as = None

                        # Look for the item in step.items or sub_step items
                        for item in step.get("items", []):
                            if item.get("name") == name:
                                item_store_as = item.get("store_as")
                                break

                        # Also check sub_steps
                        if not item_store_as:
                            for sub_step in sub_steps:
                                for sub_item in sub_step.get("items", []):
                                    if sub_item.get("name") == name:
                                        item_store_as = sub_item.get("store_as")
                                        break
                                if item_store_as:
                                    break

                        # Use item's store_as if available, otherwise use logical definition's store_as
                        store_var = (
                            item_store_as or ld.get("store_as") or ld.get("store_var")
                        )
                        if not store_var and ld.get("label"):
                            # Convert label to camelCase and add $ prefix
                            camel_label = re.sub(r"[^a-zA-Z0-9]", "", ld.get("label"))
                            camel_label = (
                                camel_label[0].lower() + camel_label[1:]
                                if camel_label
                                else ""
                            )
                            store_var = "$" + camel_label if camel_label else None

                        # Classify the item
                        classification = classify_read_item(
                            name, store_var, conversion, flow
                        )

                        # Get decimal places directly from conversion object
                        decimals = conversion.get("decimal_places")
                        # Endian logic: 'High_Low' if size_bits is null/0, otherwise 'N/A'
                        endian = "High_Low" if size_bits == 0 else "N/A"

                        # Get scaled min/max properly
                        scaled_min = conversion.get("scaled_min")
                        scaled_max = conversion.get("scaled_max")
                        res_min = scaled_min if scaled_min is not None else "N/A"
                        res_max = scaled_max if scaled_max is not None else "N/A"

                        # Get formula info with classification
                        formula_id, formula, a_dec, b_dec = determine_formula_info(
                            size_bits, conversion, ld.get("data_type"), classification
                        )

                        # Get sign directly from conversion object, with fallback to data_type for backward compatibility
                        res_sign = (
                            conversion.get("sign")
                            if conversion.get("sign") is not None
                            else ld.get("data_type")
                        )
                        res_endian = endian

                        # First rule: if Res_Formula_ID is FormulaID_0003 or FormulaID_0002, Res_Sign = "Unsigned"
                        if formula_id in ["FormulaID_0003", "FormulaID_0002"]:
                            res_sign = "Unsigned"

                        # Second rule: if Res_Formula_ID is FormulaID_0001, Res_Endian = "High-Low"
                        if formula_id == "FormulaID_0001":
                            res_endian = "High-Low"

                        # Third rule: if Res_Formula_ID is FormulaID_0003 or FormulaID_0002, Res_Float_Point = null
                        res_float_point = decimals
                        if formula_id in ["FormulaID_0003", "FormulaID_0002"]:
                            res_float_point = None

                        # Handle special cases for compare and message classifications
                        final_item_label = item_label
                        if classification in [
                            "read_DEC_compare",
                            "read_NON_DEC_compare",
                            "read_NON_DEC_message",
                        ]:
                            final_item_label = None  # No Item_Name(LiveData) for compare and message types

                        row = create_row_with_base_data(
                            name,
                            final_item_label,
                            "read",
                            classification,
                            parent_frame_bytes,
                            parent_response_bytes,
                        )
                        row.update(
                            {
                                "Res_Byte_Size": ld.get("size_bytes"),
                                "Res_Bit_Size": size_bits,
                                "Res_Byte_Pos": ld.get("byte_index"),
                                "Res_Bit_Pos": ld.get("bit_index"),
                                "Res_Sign": res_sign,
                                "Res_Float_Point": res_float_point,
                                "Res_Unit": conversion.get("units"),
                                "Res_Endian": res_endian,
                                "Res_Formula_ID": formula_id,
                                "Res_Formula": formula,
                                "Res_a(Dec)": a_dec,
                                "Res_b(Dec)": b_dec,
                                "Res_Min": res_min,
                                "Res_Max": res_max,
                            }
                        )
                    else:
                        # No logical definition found - use default classification
                        classification = "read_DEC_livedata"  # Default classification when no LD found

                        row = create_row_with_base_data(
                            name,
                            item_label,
                            "read",
                            classification,
                            parent_frame_bytes,
                            parent_response_bytes,
                        )
                        # All Res_* fields remain null except those set by create_row_with_base_data
                        # Endian should be null when no match found
                        row["Res_Endian"] = None

                    add_row_if_unique(rows, seen, row)

            elif action == "write":
                defs = [d for d in xmit_definitions if d.get("xmit") == xmit]
                has_add = (
                    any(
                        is_non_empty(d.get("value_to_write_variable"))
                        or is_non_empty(d.get("payload_hex"))
                        for d in defs
                    )
                    or is_non_empty(step.get("value_to_write_variable"))
                    or is_non_empty(step.get("payload_hex"))
                )
                label = "write_add" if has_add else "write_plain"

                # Message name handling as per prompt: fcc_name or str(xmit) if name is absent
                message_name = fcc_name if fcc_name else (str(xmit) if xmit else "")

                row = create_row_with_base_data(
                    message_name,
                    "N/A",
                    "write",
                    label,
                    fcc_frame_bytes,
                    response_bytes,
                )

                # Only populate additional fields for write_add, not for write_plain
                if label == "write_add" and defs:
                    xd = defs[0]  # Take first matched xmit_definition
                    conversion = xd.get("conversion", {})

                    # Set formula based on conversion kind
                    if conversion.get("kind") == "linear":
                        row["Req_Formula_ID"] = "FormulaID_0008"
                        row["Req_Formula"] = "f(x)= a*x(DEC)+b"
                    # else: keep default FormulaID_0007 set by create_row_with_base_data

                    row.update(
                        {
                            "Req_Byte_Size": xd.get("size_bytes"),
                            "Req_Bit_Size": xd.get("size_bits") or 0,
                            "Req_Byte_Pos": xd.get("byte_index"),
                            "Req_Bit_Pos": xd.get("bit_index"),
                            "Req_Unit": conversion.get("units"),
                            # Formula fields updated above based on conversion kind
                        }
                    )
                # For write_plain, no additional fields are populated (similar to read_response format)

                add_row_if_unique(rows, seen, row)

        # Handle steps with sub-steps that don't have a top-level action
        sub_steps = step.get("sub_step", [])
        if sub_steps and action not in ["read", "write"]:
            for sub_step in sub_steps:
                sub_action = sub_step.get("action", "").lower()
                if sub_action not in ["read", "write"]:
                    continue

                sub_fcc = sub_step.get("full_command_can", {})
                sub_fcc_name = sub_fcc.get("name")
                sub_fcc_frame_bytes = sub_fcc.get("frame_bytes")
                sub_response_bytes = derive_positive_response(sub_fcc_frame_bytes)
                sub_xmit = sub_step.get("xmit")

                if sub_action == "read":
                    # Handle read_response for sub-step
                    if sub_fcc_name:
                        row = create_row_with_base_data(
                            sub_fcc_name,
                            "N/A",
                            "read",
                            "read_response",
                            sub_fcc_frame_bytes,
                            sub_response_bytes,
                        )
                        add_row_if_unique(rows, seen, row)

                    # Handle classified read data for sub-step items
                    sub_items = sub_step.get("items", [])
                    for item in sub_items:
                        name = item.get("name")
                        if not name:
                            continue

                        # Build Item_Name(LiveData) - extract meaningful token and convert to Title Case
                        meaningful_token = extract_item_name_token(name)
                        item_label = to_title_case(meaningful_token)

                        # Match logical definition
                        ld = match_logical_definition(
                            name, sub_xmit, logical_definitions
                        )

                        if ld:
                            conversion = ld.get("conversion", {})
                            size_bits = ld.get("size_bits") or 0

                            # Determine store variable for classification
                            store_var = ld.get("store_as") or ld.get("store_var")
                            if not store_var and ld.get("label"):
                                # Convert label to camelCase and add $ prefix
                                camel_label = re.sub(
                                    r"[^a-zA-Z0-9]", "", ld.get("label")
                                )
                                camel_label = (
                                    camel_label[0].lower() + camel_label[1:]
                                    if camel_label
                                    else ""
                                )
                                store_var = "$" + camel_label if camel_label else None

                            # Classify the item
                            classification = classify_read_item(
                                name, store_var, conversion, flow
                            )

                            # Get decimal places directly from conversion object
                            decimals = conversion.get("decimal_places")
                            # Endian logic: 'High_Low' if size_bits is null/0, otherwise 'N/A'
                            endian = "High_Low" if size_bits == 0 else "N/A"

                            # Get scaled min/max properly
                            scaled_min = conversion.get("scaled_min")
                            scaled_max = conversion.get("scaled_max")
                            res_min = scaled_min if scaled_min is not None else "N/A"
                            res_max = scaled_max if scaled_max is not None else "N/A"

                            # Get formula info with classification
                            formula_id, formula, a_dec, b_dec = determine_formula_info(
                                size_bits,
                                conversion,
                                ld.get("data_type"),
                                classification,
                            )

                            # Get sign directly from conversion object, with fallback to data_type for backward compatibility
                            res_sign = (
                                conversion.get("sign")
                                if conversion.get("sign") is not None
                                else ld.get("data_type")
                            )
                            res_endian = endian

                            # First rule: if Res_Formula_ID is FormulaID_0003 or FormulaID_0002, Res_Sign = "Unsigned"
                            if formula_id in ["FormulaID_0003", "FormulaID_0002"]:
                                res_sign = "Unsigned"

                            # Second rule: if Res_Formula_ID is FormulaID_0001, Res_Endian = "High-Low"
                            if formula_id == "FormulaID_0001":
                                res_endian = "High-Low"

                            # Third rule: if Res_Formula_ID is FormulaID_0003 or FormulaID_0002, Res_Float_Point = null
                            res_float_point = decimals
                            if formula_id in ["FormulaID_0003", "FormulaID_0002"]:
                                res_float_point = None

                            # Handle special cases for compare and message classifications
                            final_item_label = item_label
                            if classification in [
                                "read_DEC_compare",
                                "read_NON_DEC_compare",
                                "read_NON_DEC_message",
                            ]:
                                final_item_label = None  # No Item_Name(LiveData) for compare and message types

                            row = create_row_with_base_data(
                                name,
                                final_item_label,
                                "read",
                                classification,
                                sub_fcc_frame_bytes,
                                sub_response_bytes,
                            )
                            row.update(
                                {
                                    "Res_Byte_Size": ld.get("size_bytes"),
                                    "Res_Bit_Size": size_bits,
                                    "Res_Byte_Pos": ld.get("byte_index"),
                                    "Res_Bit_Pos": ld.get("bit_index"),
                                    "Res_Sign": res_sign,
                                    "Res_Float_Point": res_float_point,
                                    "Res_Unit": conversion.get("units"),
                                    "Res_Endian": res_endian,
                                    "Res_Formula_ID": formula_id,
                                    "Res_Formula": formula,
                                    "Res_a(Dec)": a_dec,
                                    "Res_b(Dec)": b_dec,
                                    "Res_Min": res_min,
                                    "Res_Max": res_max,
                                }
                            )
                        else:
                            # No logical definition found - use default classification
                            classification = "read_DEC_livedata"  # Default classification when no LD found

                            row = create_row_with_base_data(
                                name,
                                item_label,
                                "read",
                                classification,
                                sub_fcc_frame_bytes,
                                sub_response_bytes,
                            )
                            # All Res_* fields remain null except those set by create_row_with_base_data
                            # Endian should be null when no match found
                            row["Res_Endian"] = None

                        add_row_if_unique(rows, seen, row)

                elif sub_action == "write":
                    # Handle write actions from sub-steps (if needed)
                    defs = [d for d in xmit_definitions if d.get("xmit") == sub_xmit]
                    has_add = (
                        any(
                            is_non_empty(d.get("value_to_write_variable"))
                            or is_non_empty(d.get("payload_hex"))
                            for d in defs
                        )
                        or is_non_empty(sub_step.get("value_to_write_variable"))
                        or is_non_empty(sub_step.get("payload_hex"))
                    )
                    label = "write_add" if has_add else "write_plain"

                    # Message name handling as per prompt: fcc_name or str(xmit) if name is absent
                    message_name = (
                        sub_fcc_name
                        if sub_fcc_name
                        else (str(sub_xmit) if sub_xmit else "")
                    )

                    row = create_row_with_base_data(
                        message_name,
                        "N/A",
                        "write",
                        label,
                        sub_fcc_frame_bytes,
                        sub_response_bytes,
                    )

                    # Only populate additional fields for write_add, not for write_plain
                    if label == "write_add" and defs:
                        xd = defs[0]  # Take first matched xmit_definition
                        conversion = xd.get("conversion", {})

                        # Set formula based on conversion kind
                        if conversion.get("kind") == "linear":
                            row["Req_Formula_ID"] = "FormulaID_0008"
                            row["Req_Formula"] = "f(x)= a*x(DEC)+b"
                        # else: keep default FormulaID_0007 set by create_row_with_base_data

                        row.update(
                            {
                                "Req_Byte_Size": xd.get("size_bytes"),
                                "Req_Bit_Size": xd.get("size_bits") or 0,
                                "Req_Byte_Pos": xd.get("byte_index"),
                                "Req_Bit_Pos": xd.get("bit_index"),
                                "Req_Unit": conversion.get("units"),
                                # Formula fields updated above based on conversion kind
                            }
                        )
                    # For write_plain, no additional fields are populated (similar to read_response format)

                    add_row_if_unique(rows, seen, row)

    return rows


def main():
    # Load JSON file
    with open("../json/merged_flow_and_commands_adjusted_pump_override.json", "r") as f:
        json_data = json.load(f)

    # Extract data
    result = extract_command_data(json_data)

    # Output as JSON array
    with open("../extracted_command_data.json", "w") as f:
        json.dump(result, f, indent=2)


if __name__ == "__main__":
    main()
