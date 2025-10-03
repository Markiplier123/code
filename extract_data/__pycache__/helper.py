from tabulate import tabulate
import pandas as pd
import sys
import os

sys.path.append(".")


# Function to color text
def get_color_text(text: str, color: str):
    """
    Colors a given text string in the terminal.
    Input: text (str) - The string to be colored, color (str) - The desired color
    Output: The colored string
    """
    colors = {
        "red": "\033[91m",
        "green": "\033[92m",
        "yellow": "\033[93m",
        "orange": "\033[38;5;208m",  # ANSI code for orange
        "blue": "\033[94m",
    }
    reset = "\033[0m"  # Reset color to default

    if color.lower() not in colors:
        return text  # Return original string if color is invalid
    return f"{colors[color.lower()]}{text}{reset}"


def get_absolute_path(path: str) -> str:
    """Get the absolute path of a given path relative to the project root.
    Args:
        path (str): Input path which should be relative to project root.
    Returns:
        str: Full absolute path of the input path.
    """
    # Get the project root directory (chrysler folder)
    current_file_dir = os.path.dirname(os.path.abspath(__file__))
    # Go up from src/special_function/ultils to project root
    project_root = os.path.join(current_file_dir, "..", "..", "..")
    project_root = os.path.abspath(project_root)

    # Join with the relative path and normalize
    full_path = os.path.join(project_root, path)
    return os.path.abspath(full_path)


def clean_description(text):
    """
    Retains the main description while removing advertisements or spam links/keywords.

    Args:
        text (str): Original multiline description.

    Returns:
        str: Cleaned description.
    """
    if not isinstance(text, str) or not text.strip():
        return ""

    # Keywords related to advertisements or unnecessary content
    ad_keywords = [
        "http",
        "www",
        "youtu",
        "click here",
        "subscribe",
        "buy now",
        "discount",
        "amazon",
        "shop now",
        "limited time",
        "join",
        "perks",
        "affiliate",
        "as an amazon associate",
        "promotion",
        "watch now",
        "video link",
        "earn from qualifying purchases",
    ]

    lines = text.strip().split("\n")
    clean_lines = []

    for line in lines:
        line_lower = line.lower()
        if any(kw in line_lower for kw in ad_keywords):
            break  # Stop processing at the first line containing an advertisement keyword
        clean_lines.append(line.strip())

    return "\n".join(clean_lines).strip()


def format_number(number, separator="."):
    """
    Format a number with thousand separators.
    Args:
        number: The number to format (int, str, or float).
        separator: The character to use as the thousand separator (default: ".").
    Returns:
        A string with the formatted number (e.g., "46.325.812").
    """
    try:
        # Convert input to integer (handles string or numeric input)
        num = int(
            float(str(number))
        )  # Handles floats by truncating, strings by parsing
        # Format with commas, then replace with desired separator
        formatted = "{:,}".format(num).replace(",", separator)
        return formatted
    except (ValueError, TypeError) as e:
        # Return original input as string if conversion fails
        return str(number)


# Function to format text as bold or italic
def format_text(text, style):
    """
    Formats a given text string as bold or italic in the terminal.
    Input: text (str) - The string to be formatted, style (str) - "bold" or "italic"
    Output: The formatted string
    """
    styles = {"bold": "\033[1m", "italic": "\033[3m"}
    reset = "\033[0m"

    if style.lower() not in styles:
        return text  # Return original string if style is invalid
    return f"{styles[style.lower()]}{text}{reset}"


# Function to format data into a table
def format_table(data):
    """
    Formats given data into a visually appealing table.
    Input: data - Can be a pandas DataFrame or dictionary
    Output: Formatted table string
    """
    if isinstance(data, pd.DataFrame):
        # If input is a DataFrame
        return tabulate(data, headers="keys", tablefmt="pretty", showindex=False)
    elif isinstance(data, dict):
        # If input is a dictionary
        df = pd.DataFrame(data)
        return tabulate(df, headers="keys", tablefmt="pretty", showindex=False)
    else:
        return "Invalid input data. Please provide a DataFrame or dictionary."


def clean_path(path):
    """Remove " " and ' ' from the path string.
    Args:
        path (_type_): _path to be cleaned_
    Returns:
        _type_: string
    """
    # Remove leading and trailing whitespace
    path = path.strip().replace("'", "").replace('"', "")
    return path


def read_prompt(path):
    """
    Read a prompt from a file.
    Args:
        path (str): Path to the file containing the prompt.
    Returns:
        str: The content of the prompt.
    """
    with open(path, "r", encoding="utf-8") as file:
        prompt = file.read()
    return prompt


def split_file(path, number=3000):
    """Read an xlsx file and split it into smaller chunks.
    Each chunk is saved as a new xlsx file in the same directory.

    Args:
        path (str): Path to the xlsx file.
        number (int, optional): Number of rows per chunk. Defaults to 3000.

    Returns:
        list: List of paths to the chunk files.
    """
    list_path = []
    df = pd.read_excel(path)
    total_rows = len(df)
    # Use step in range to define chunk start indexes
    for i in range(0, total_rows, number):
        df_chunk = df.iloc[i : i + number]
        chunk_path = path.replace(".xlsx", f"_{int(i/number)}.xlsx")
        df_chunk.to_excel(chunk_path, index=False)
        print(f"Chunk {int(i/number)} saved to {chunk_path}")
        list_path.append(chunk_path)
    return list_path
