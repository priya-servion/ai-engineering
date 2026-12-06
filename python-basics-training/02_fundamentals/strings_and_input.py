first = "Asha"
last = "Rao"
full_name = first + " " + last
print(full_name.upper())
print(len(full_name))
print(full_name[0:4])
print(f"Hello, {full_name}!")

name = input("Your name: ")
calls = int(input("Calls handled today: "))  # str -> int
target = 40
print(f"Hi {name}!")
print(f"You need {target - calls} more calls.")
