wait_minutes = 7
is_premium = True

if wait_minutes > 10:
    priority = "High"
elif wait_minutes > 5 or is_premium:
    priority = "Medium"
else:
    priority = "Low"
print("Priority:", priority)
