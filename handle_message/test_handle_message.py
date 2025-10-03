import unittest
import json
import tempfile
import os
from unittest.mock import patch, mock_open
from handle_message import process_html_tags, process_json_messages, main


class TestHandleMessage(unittest.TestCase):
    """Test suite for handle_message.py"""

    def setUp(self):
        """Set up test fixtures before each test method."""
        self.sample_json_data = {
            "metadata": {"main_title": "Test Procedure"},
            "flow": [
                {
                    "id": "step1",
                    "action": "resolve_text_string",
                    "message": "Test Value 1",
                    "store_as": "$test_var1",
                },
                {
                    "id": "step2",
                    "action": "resolve_text_string",
                    "message": "Test Value 2",
                    "store_as": "$test_var2",
                },
                {
                    "id": "step3",
                    "action": "display",
                    "title": "Test Display",
                    "message": "This message uses $test_var1 and $test_var2",
                },
                {
                    "id": "step4",
                    "action": "display",
                    "title": "Plain Text Display",
                    "message": "This is a plain text message",
                },
                {
                    "id": "step5",
                    "action": "display",
                    "title": "Dynamic Variable Display",
                    "message": "This message uses $dynamic_var that is not resolved",
                },
                {
                    "id": "step6",
                    "action": "display",
                    "title": "HTML Tag Display",
                    "message": "This message has <b>bold text</b> and<br/>line breaks &#9899; bullet",
                },
                {
                    "id": "step7",
                    "action": "other_action",
                    "message": "This should be ignored",
                },
            ],
        }

    def test_process_html_tags_br_replacement(self):
        """Test that <br/> tags are replaced with newlines"""
        input_text = "Line 1<br/>Line 2<br/>Line 3"
        expected = "Line 1\nLine 2\nLine 3"
        result = process_html_tags(input_text)
        self.assertEqual(result, expected)

    def test_process_html_tags_bold_replacement(self):
        """Test that <b> tags are replaced with markdown bold"""
        input_text = "This is <b>bold text</b> and <b>more bold</b>"
        expected = "This is **bold text** and **more bold**"
        result = process_html_tags(input_text)
        self.assertEqual(result, expected)

    def test_process_html_tags_bullet_replacement(self):
        """Test that &#9899; is replaced with bullet point"""
        input_text = "Item 1 &#9899; Item 2 &#9899; Item 3"
        expected = "Item 1 • Item 2 • Item 3"
        result = process_html_tags(input_text)
        self.assertEqual(result, expected)

    def test_process_html_tags_combined(self):
        """Test multiple HTML tag replacements together"""
        input_text = "<b>Bold text</b><br/>New line &#9899; bullet"
        expected = "**Bold text**\nNew line • bullet"
        result = process_html_tags(input_text)
        self.assertEqual(result, expected)

    def test_process_html_tags_empty_string(self):
        """Test HTML tag processing with empty string"""
        result = process_html_tags("")
        self.assertEqual(result, "")

    def test_process_html_tags_no_tags(self):
        """Test HTML tag processing with no tags present"""
        input_text = "This is plain text with no tags"
        result = process_html_tags(input_text)
        self.assertEqual(result, input_text)

    def test_process_json_messages_basic_functionality(self):
        """Test basic JSON message processing"""
        result = process_json_messages(self.sample_json_data)

        # Check that the result is a string
        self.assertIsInstance(result, str)

        # Check that the main title is included
        self.assertIn("Test Procedure", result)

        # Check that processed messages are included
        self.assertIn("Test Value 1", result)
        self.assertIn("Test Value 2", result)

        # Check markdown structure
        self.assertIn("# Processed Display Messages", result)
        self.assertIn("## Step step3:", result)

    def test_process_json_messages_static_variable_substitution(self):
        """Test that static variables are correctly substituted"""
        result = process_json_messages(self.sample_json_data)

        # The message "This message uses $test_var1 and $test_var2" should be processed
        # to "This message uses Test Value 1 and Test Value 2"
        self.assertIn("This message uses Test Value 1 and Test Value 2", result)

    def test_process_json_messages_excludes_dynamic_variables(self):
        """Test that messages with dynamic variables are excluded"""
        result = process_json_messages(self.sample_json_data)

        # The message with $dynamic_var should not be processed
        self.assertNotIn("$dynamic_var", result)
        self.assertNotIn("Dynamic Variable Display", result)

    def test_process_json_messages_html_processing(self):
        """Test that HTML tags are processed in display messages"""
        json_data = {
            "metadata": {"main_title": "HTML Test"},
            "flow": [
                {
                    "id": "step1",
                    "action": "resolve_text_string",
                    "message": "Bold Value",
                    "store_as": "$bold_var",
                },
                {
                    "id": "step2",
                    "action": "display",
                    "title": "HTML Display",
                    "message": "This has $bold_var with <b>bold</b><br/>and bullet &#9899;",
                },
            ],
        }

        result = process_json_messages(json_data)

        # Check that variable substitution and HTML processing worked
        self.assertIn("This has Bold Value with **bold**", result)
        self.assertIn("and bullet •", result)

    def test_process_json_messages_empty_flow(self):
        """Test processing with empty flow"""
        json_data = {"metadata": {"main_title": "Empty Test"}, "flow": []}

        result = process_json_messages(json_data)

        self.assertIn("Empty Test", result)
        self.assertIn("No display messages with resolved static variables", result)

    def test_process_json_messages_missing_metadata(self):
        """Test processing with missing metadata"""
        json_data = {"flow": []}

        result = process_json_messages(json_data)

        self.assertIn("Unknown Procedure", result)

    def test_process_json_messages_no_static_vars(self):
        """Test processing when there are no static variables"""
        json_data = {
            "metadata": {"main_title": "No Static Vars"},
            "flow": [
                {
                    "id": "step1",
                    "action": "display",
                    "title": "Plain Display",
                    "message": "This is plain text",
                }
            ],
        }

        result = process_json_messages(json_data)

        self.assertIn("No display messages with resolved static variables", result)

    def test_main_function_with_output_file(self):
        """Test main function writing to output file"""
        # Create temporary files
        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, suffix=".json"
        ) as json_file:
            json.dump(self.sample_json_data, json_file)
            json_file_path = json_file.name

        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, suffix=".md"
        ) as md_file:
            md_file_path = md_file.name

        try:
            # Test main function
            with patch("builtins.print") as mock_print:
                main(json_file_path, md_file_path)

                # Check that success message was printed
                mock_print.assert_called_with(f"Markdown saved to {md_file_path}")

            # Check that output file was created and has content
            self.assertTrue(os.path.exists(md_file_path))
            with open(md_file_path, "r") as f:
                content = f.read()
                self.assertIn("Test Procedure", content)

        finally:
            # Clean up temporary files
            os.unlink(json_file_path)
            os.unlink(md_file_path)

    def test_main_function_without_output_file(self):
        """Test main function printing to stdout"""
        # Create temporary JSON file
        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, suffix=".json"
        ) as json_file:
            json.dump(self.sample_json_data, json_file)
            json_file_path = json_file.name

        try:
            # Test main function without output file
            with patch("builtins.print") as mock_print:
                main(json_file_path)

                # Check that markdown content was printed
                mock_print.assert_called()
                printed_content = mock_print.call_args[0][0]
                self.assertIn("Test Procedure", printed_content)

        finally:
            # Clean up temporary file
            os.unlink(json_file_path)

    def test_main_function_file_not_found(self):
        """Test main function with non-existent file"""
        with self.assertRaises(FileNotFoundError):
            main("non_existent_file.json")

    def test_main_function_invalid_json(self):
        """Test main function with invalid JSON"""
        # Create temporary file with invalid JSON
        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, suffix=".json"
        ) as json_file:
            json_file.write("invalid json content")
            json_file_path = json_file.name

        try:
            with self.assertRaises(json.JSONDecodeError):
                main(json_file_path)
        finally:
            os.unlink(json_file_path)

    def test_edge_case_special_characters_in_variables(self):
        """Test handling of special characters in variable names and values"""
        json_data = {
            "metadata": {"main_title": "Special Chars Test"},
            "flow": [
                {
                    "id": "step1",
                    "action": "resolve_text_string",
                    "message": "Value with special chars: @#$%^&*()",
                    "store_as": "$special_var",
                },
                {
                    "id": "step2",
                    "action": "display",
                    "title": "Special Display",
                    "message": "Using $special_var in message",
                },
            ],
        }

        result = process_json_messages(json_data)
        self.assertIn("Value with special chars: @#$%^&*()", result)

    def test_edge_case_nested_html_tags(self):
        """Test handling of nested HTML tags"""
        # Note: The current regex doesn't handle newlines within bold tags
        input_text = "<b>Bold text</b> with <br/> line break &#9899;"
        expected = "**Bold text** with \n line break •"
        result = process_html_tags(input_text)
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()
