"""Interactive human review in the terminal, with a SQLite checkpointer.

Because the checkpoints are saved in checkpoints.db, you can close the program while it
waits for approval and resume the same run later with the same thread id.

    python review_cli.py --thread proj-1 "We need an internal HR assistant ..."   # start
    python review_cli.py --thread proj-1                                           # resume later
"""
import argparse
import json

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from workflow import build_graph, pending_interrupt


def show(question):
    print("\n" + "=" * 70)
    if question["type"] == "error":
        print(f"ERROR: {question['error']}\n{question['message']}")
        return
    recs = question["recommendations"]
    print(f"Revision {question['revision']}  |  {recs['summary']}\n")
    for i, r in enumerate(recs["recommendations"], start=1):
        print(f"{i}. [{r['area']}] {r['recommendation']}\n   why: {r['reason']}  (playbook: {r['playbook_section']})")
    for w in question.get("automatic_check_warnings", []):
        print(f"   ! automatic check: {w}")
    print(f"\n{question['message']}")


def ask_human(question):
    if question["type"] == "error":
        return {"action": input("retry / cancel > ").strip().lower()}
    action = input("approve / reject / changes > ").strip().lower()
    feedback = input("feedback > ").strip() if action in ("reject", "changes") else ""
    return {"action": action, "feedback": feedback, "reviewer": input("your name > ").strip() or "reviewer"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--thread", required=True, help="run id, use the same one to resume")
    parser.add_argument("request", nargs="*", help="project requirements (only when starting)")
    args = parser.parse_args()
    config = {"configurable": {"thread_id": args.thread}}

    with SqliteSaver.from_conn_string("checkpoints.db") as checkpointer:
        graph = build_graph(checkpointer)

        if pending_interrupt(graph, config) is None:
            if graph.get_state(config).values.get("status"):
                print("This run has already finished:\n")
                print(graph.get_state(config).values["final"])
                return
            if not args.request:
                parser.error("give the requirements to start a new run")
            print(f"Starting run {args.thread} ...")
            graph.invoke({"request": " ".join(args.request)}, config)
        else:
            print(f"Resuming run {args.thread}, it is waiting for a person.")

        while (question := pending_interrupt(graph, config)) is not None:
            show(question)
            graph.invoke(Command(resume=ask_human(question)), config)

        values = graph.get_state(config).values
        print("\n" + "=" * 70 + f"\nStatus: {values['status']}\n\n{values['final']}")
        print("\nPath:", " -> ".join(values["log"]))
        print("Review history:", json.dumps(values.get("feedback", []), indent=2))


if __name__ == "__main__":
    main()
