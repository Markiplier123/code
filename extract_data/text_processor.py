import re
import os
import sys

# Add the project root to Python path to enable absolute imports
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.join(current_dir, "..", "..", "..")
project_root = os.path.abspath(project_root)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from root_data import RootData
import helper


class TextProcessor(RootData):
    def __init__(self, folder_path=None):
        super().__init__(folder_path)
        self.step_no_pattern = r"^[1-9]\d*(\.\d+)*\s*"
        self.start_text = [
            "Procedure",
            "procedure",
            "Start of routine",
            "Functional Requirements",
        ]
        self.end_text = ["Logical Definitions", "XMIT Definitions", "Javascript"]
        self.max_step_diff = 1.5  # Maximum allowed difference between consecutive steps
        self.max_substep_diff = (
            0.14  # Maximum allowed difference between consecutive substeps
        )

    def read_text_file(self, path):
        """Read text from a file with error handling"""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as file:
                return file.read().strip()
        except Exception as e:
            print(f"Error reading file {path}: {e}")
            return ""

    def get_output_path(self, input_path):
        """Generate the output file path for processed content"""
        filename = os.path.basename(input_path).replace(".txt", "_processed.txt")
        return os.path.join(self.path, filename)

    def find_procedure_start(self, lines):
        """Find the starting index of the procedure content"""
        for i in range(len(lines) - 1, -1, -1):
            if lines[i].strip() in self.start_text:
                return i + 1
        return 0

    def find_procedure_end(self, lines):
        """Find the ending index of the procedure content"""
        for i, line in enumerate(lines):
            if line.strip() in self.end_text:
                return i
        return len(lines)

    def clean_lines(self, lines, start_idx=0, end_idx=None):
        """Remove empty lines and whitespace"""
        end_idx = len(lines) if end_idx is None else end_idx
        return [line.strip() for line in lines[start_idx:end_idx] if line.strip()]

    def parse_step_number(self, step_text):
        """Convert step number to numeric value for comparison"""
        parts = step_text.strip().split(".")
        if len(parts) == 1:
            return int(parts[0])
        else:
            return float(".".join(parts[:2]))

    def identify_step_indices(self, lines):
        """Identify all step indices in the procedure"""
        step_indices = []
        prev_value = None

        for i, line in enumerate(lines):
            match = re.match(self.step_no_pattern, line)
            if not match:
                if line in self.end_text:
                    break
                continue

            try:
                current_value = self.parse_step_number(match.group())

                if prev_value is not None:
                    # Check if step difference is reasonable
                    if isinstance(prev_value, int) or isinstance(current_value, int):
                        if abs(current_value - prev_value) > self.max_step_diff:
                            continue
                    else:  # Both are float (substeps)
                        if abs(current_value - prev_value) > self.max_substep_diff:
                            continue

                step_indices.append(i)
                prev_value = current_value

            except ValueError:
                pass  # Skip if can't parse as number

        return step_indices

    def group_steps(self, step_indices, lines):
        """Group lines by steps"""
        if not step_indices:
            return []

        step_groups = []

        # Pair start and end indices for each step
        for i in range(len(step_indices) - 1):
            start = step_indices[i]
            end = step_indices[i + 1]
            step_content = lines[start:end]
            step_groups.append("`".join(step_content))

        # Handle the last step
        if step_indices:
            last_step = lines[step_indices[-1] :]
            step_groups.append("`".join(last_step))

        return step_groups

    def process_text(self, text):
        """Process text content into structured steps"""
        # Split main content and appendix if separator exists
        main_text, appendix = text, ""
        if "\n-----\n" in text:
            main_text, appendix = text.split("\n-----\n", 1)
            appendix = "\n-----\n" + appendix.strip()

        # Process main text
        all_lines = main_text.split("\n")
        start_idx = self.find_procedure_start(all_lines)

        # Clean and extract procedure content
        proc_lines = self.clean_lines(all_lines, start_idx)
        end_idx = self.find_procedure_end(proc_lines)

        # Process procedure steps
        step_content = proc_lines[:end_idx]
        remaining_content = proc_lines[end_idx:]

        step_indices = self.identify_step_indices(step_content)
        processed_steps = self.group_steps(step_indices, step_content)

        # Build final result
        result = processed_steps + ["\n"] + remaining_content
        if appendix:
            result.append(appendix)

        return result

    def save_processed_file(self, path, content):
        """Save processed content to file"""
        try:
            with open(path, "w", encoding="utf-8") as file:
                for line in content:
                    file.write(line + "\n")
            return True
        except Exception as e:
            print(f"Error saving to {path}: {e}")
            return False

    def get_txt_file(self):
        """Get list of txt files in the folder"""
        return [
            file
            for file in self.txt_file
            if file.endswith(".txt")
            and not file.startswith(".")
            and not file.endswith("_processed.txt")
        ]

    def process_data(self):
        """Process all txt files in the folder"""
        success_count = 0
        # Get the list of txt files
        self.txt_file = self.get_txt_file()
        for file_path in self.txt_file:
            full_path = self.get_full_path(file_path)
            text = self.read_text_file(full_path)
            if not text:
                continue

            processed_content = self.process_text(text)
            output_path = self.get_output_path(full_path)

            if self.save_processed_file(output_path, processed_content):
                success_count += 1

        print(
            f"\033[92mSuccessfully processed {success_count} files to _processed.txt\033[0m"
        )


# if __name__ == "__main__":
#     input_path = helper.get_absolute_path(r"datas\temps\test - Copy")
#     processor = TextProcessor(input_path)
#     processor.process_data()
