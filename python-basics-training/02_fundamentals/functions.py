def average_handle_time(total_seconds, calls):
    """Return average handle time in minutes."""
    if calls == 0:
        return 0
    return round(total_seconds / calls / 60, 1)


def greet(name, greeting="Hello"):
    return f"{greeting}, {name}!"


print(average_handle_time(5400, 12))
print(average_handle_time(0, 0))
print(greet("Asha"))
print(greet("Ravi", greeting="Welcome"))
