"""Support ticket triage - mini project from the Python Basics course.

Extensions done (from the "Try it" note on the slide):
  1. Added a fourth ticket.
  2. Added a "Critical" level for waits over 120 minutes.
  3. Optionally read an extra ticket's wait time with input().
"""

tickets = [
    {"id": 101, "wait": 12, "premium": False},
    {"id": 102, "wait": 3, "premium": True},
    {"id": 103, "wait": 2, "premium": False},
    {"id": 104, "wait": 150, "premium": False},
]


def triage(ticket):
    if ticket["wait"] > 120:
        return "Critical"
    if ticket["wait"] > 10:
        return "High"
    if ticket["premium"]:
        return "Medium"
    return "Low"


def read_wait_time():
    """Ask for a wait time; keep asking until a whole number is entered."""
    while True:
        raw = input("Wait time in minutes for a new ticket (blank to skip): ").strip()
        if raw == "":
            return None
        try:
            return int(raw)
        except ValueError:
            print("Please enter a whole number.")


def main():
    wait = read_wait_time()
    if wait is not None:
        premium = input("Premium customer? (y/n): ").strip().lower() == "y"
        tickets.append({"id": 105, "wait": wait, "premium": premium})

    counts = {}
    for t in tickets:
        level = triage(t)
        counts[level] = counts.get(level, 0) + 1
        print(f"Ticket {t['id']}: {level}")
    print("Summary:", counts)


if __name__ == "__main__":
    main()
