#!/usr/bin/env python3
"""
Test script to demonstrate the new Item_Name extraction logic.
"""

import re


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


def test_extraction():
    """Test the extraction logic with various examples."""
    test_cases = [
        "31030305_4_1_0_serviceStatus_1",
        "31030305_4_1_0_serviceStatus_2",
        "31030305_4_1_0_serviceStatus_3",
        "22A00A_7_0_0_1_leftFrontLevelAdjustingStatus",
        "22A034_3_0_0_1_readStoredCalibrationValuesPermanentStatus_1",
        "22A034_3_0_0_1_readStoredCalibrationValuesPermanentStatus_2",
        "someSimpleName",
        "anotherName_withSuffix",
        "testValue_42",
        "complexName_with_multiple_parts_999",
    ]

    print("Testing Item_Name extraction logic:")
    print("=" * 60)

    for test_name in test_cases:
        meaningful_token = extract_item_name_token(test_name)
        item_label = to_title_case(meaningful_token)
        print(f"Input:  {test_name}")
        print(f"Token:  {meaningful_token}")
        print(f"Label:  {item_label}")
        print("-" * 40)


if __name__ == "__main__":
    test_extraction()
