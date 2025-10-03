import openpyxl

wb = openpyxl.load_workbook(r"..\example\19eti_KWP_PCM-24-06-019.xlsx", data_only=True)
sheet = wb["Table Conversions"]

found = False
for i, row in enumerate(sheet.iter_rows(min_row=1)):
    row_values = [cell.value for cell in row]
    if row_values and str(row_values[0]) == "10270":
        found = True
        print(f"Row {i+1}: {row_values[:8]}")
        continue
    elif found and row_values[0] is None and row_values[3]:
        print(f"Row {i+1}: {row_values[:8]}")
    elif found and row_values[0] is not None:
        break
