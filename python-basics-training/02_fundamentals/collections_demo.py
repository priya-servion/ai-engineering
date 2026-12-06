tasks = ["review", "test", "deploy"]
tasks.append("monitor")
tasks[1] = "run tests"
print(tasks)
print(tasks[0], len(tasks))

agent = {"name": "Ravi", "calls": 42}
agent["calls"] += 1
print(agent["name"], agent["calls"])
print(agent.get("shift", "Not assigned"))
