channels = ["voice", "chat", "email"]
for channel in channels:
    print("Checking:", channel)

for n in range(1, 4):
    print("Round", n)

for i, ch in enumerate(channels, start=1):
    print(i, ch.upper())

attempts = 0
while attempts < 5:
    attempts += 1
    if attempts == 2:
        continue  # skip attempt 2
    print("Attempt", attempts)
    if attempts == 4:
        break  # stop early
print("Done after", attempts, "attempts")
