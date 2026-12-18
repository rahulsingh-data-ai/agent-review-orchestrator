# Agent review orchestrator

A store feed arrives late. The delivery count is wrong, but the warehouse total still matches the source. This LangGraph workflow runs both checks, preserves their evidence, and sends a proposed next step to a human reviewer. All three feeds in the demo are fictional.

## Walk through an incident

Use Python 3.11+ in a virtual environment. The commands assume a fresh local database.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python cli.py submit north-inventory "Missing store delivery"
python cli.py work
python cli.py list
python cli.py review 1 approve "Compare the manifest with the regional owner"
python cli.py submit north-inventory "Late delivery on the same feed"
python cli.py work
python cli.py list
```

The first incident stops at `awaiting_review` with the expected and received delivery counts. The second includes the first reviewer's decision and reason in its proposal. Start a `daily-orders` incident to see a healthy feed close automatically, or use `west-ledger` for a warehouse mismatch.

## Who does what

| Graph node | Responsibility |
| --- | --- |
| Supervisor | Selects the first diagnostic based on the note and schedules the other check. The offline planner uses a deterministic rule. |
| Delivery specialist | Compares the expected manifest count with observed receipts for the selected feed. |
| Reconciliation specialist | Computes the difference between the warehouse and reference totals. |
| Reviewer | Assembles findings, includes a prior human decision for this feed when available, and escalates discrepancies. |

The optional model planner chooses between two read-only tools. Its output must match a tool name. To try a model, set `PLANNER=openai` with `OPENAI_MODEL` and `OPENAI_API_KEY`, or `PLANNER=anthropic` with `ANTHROPIC_MODEL` and `ANTHROPIC_API_KEY`. Only the incident note goes to the planner. Approving a proposal records a decision in the local database. Remediation is left to the operator.

## Queue, memory and recovery

SQLite persists the queue, evidence, proposals and review decisions across CLI processes. A worker claims the oldest eligible job in a transaction and releases the database lock before invoking the graph. After a crash, a new worker can reclaim the job when its two-minute lease expires. The old worker's token cannot overwrite the new result. Failed runs can be requeued with `python cli.py retry ID`. Repeated human decisions are rejected.

The demo uses exact feed IDs to retrieve prior decisions, which keeps memory scoped and inspectable. One `work` command processes one item. For an interactive local review screen, install `streamlit` and run `streamlit run dashboard.py --server.address 127.0.0.1` from the same directory. Both interfaces share `incidents.sqlite`. Use a separate database for independent CLI demos with `python cli.py --db other.sqlite ...`.
