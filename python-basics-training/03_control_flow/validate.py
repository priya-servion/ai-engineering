raw = "abc"  # imagine this came from input()
try:
    calls = int(raw)
except ValueError:
    print("Please enter a whole number.")
else:
    print("Calls today:", calls)
finally:
    print("Validation finished.")
