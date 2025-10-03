import os 

class RootData:
    path= ''
    txt_file= list()
    csv_file= list()
    step_no_pattern = r'^\d+(\.\d+)*\s+'

    def __init__(self, folder_path= None) -> None:
        self.path= folder_path
        self.txt_file, self.csv_file=  self.get_data_list()

    def get_data_list(self):
        """ Make a input folder into list contains filename and
        finally, return a list (name only)
        Returns:
            _type_: _description_
        """
        try:
            files = os.listdir(self.path)
        except OSError as e:
            print(f"Error accessing directory: {e}")
            raise
        if files:
            txt_file = [file for file in files if file.endswith('.txt') and not file.startswith('.')]
            csv_file = [file for file in files if file.endswith('.csv') and not file.startswith('.')]
        else:
            txt_file = []
            csv_file= []
        return txt_file, csv_file

    def get_full_path(self, name) -> str:
        # This function need parser "EACH" file. So this will separated function
        file_path = os.path.join(self.path, name)
        return file_path




