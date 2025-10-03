#!/usr/bin/env python3

import re


# Test the parsing logic on the actual file content
def test_parsing():
    with open(
        r"d:\Test\Chrysler\code\example\16eti_UDS_JK_ECM_JKProgram_Variant_Coding_processed.txt",
        "r",
    ) as f:
        content = f.read()

    lines = content.split("\n")
    variable_to_xmit = {}

    print("Looking for variable assignments and substring operations...\n")

    for i, line in enumerate(lines, 1):
        # Test variable assignment detection
        if (
            "Transmit Message Bytes(HEX):" in line
            and "Result to store:" in line
            and "String Variable:" in line
        ):
            print(f"Line {i}: Found variable assignment line:")
            print(f"  {line[:200]}...")

            # Extract the XMIT command
            xmit_match = re.search(
                r"Transmit Message Bytes\(HEX\):\s*([0-9A-F]+)", line, re.IGNORECASE
            )
            # Extract the variable name
            var_matches = re.findall(r"String Variable:\s*(\$\w+)", line, re.IGNORECASE)

            if xmit_match and var_matches:
                xmit = xmit_match.group(1).upper()
                for var_name in var_matches:
                    variable_to_xmit[var_name] = xmit
                    print(f"  -> XMIT: {xmit}, Variable: {var_name}")
            print()

        # Test substring operation detection
        def parse_substring_operations(text):
            substring_operations = []
            pattern = r"\$(\w+)\.substring\((\d+),\s*(\d+)\)\s*(==|!=|in)\s*[\'\"\\[]?([0-9A-F]+)[\'\"\\]]?"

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
                        "byte_index": start_pos // 2,
                        "source_line": match.group(0),
                    }
                )

            return substring_operations

        substring_ops = parse_substring_operations(line)
        if substring_ops:
            print(f"Line {i}: Found substring operation:")
            print(f"  {line}")
            for op in substring_ops:
                var_name = op["variable"]
                xmit = variable_to_xmit.get(var_name)
                print(
                    f"  -> Variable: {var_name}, XMIT: {xmit}, Byte: {op['byte_index']}"
                )
                print(f"     Operation: {op['source_line']}")
            print()

    print(f"\nVariable to XMIT mappings found: {len(variable_to_xmit)}")
    for var, xmit in variable_to_xmit.items():
        print(f"  {var} -> {xmit}")


if __name__ == "__main__":
    test_parsing()
