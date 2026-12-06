age = 30
Age = 31  # a different variable!
team_name = "Voice"
print("My age is", age)
print(age, Age, team_name, sep=" | ")

customer_name = "Asha"  # str
open_tickets = 12       # int
avg_wait_min = 3.75     # float
is_premium = True       # bool
for value in (customer_name, open_tickets, avg_wait_min, is_premium):
    print(type(value))
