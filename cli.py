import argparse
import json
from contextlib import closing
from agents import FIXTURES
from queue_store import connect, review, retry, submit, work_one

parser = argparse.ArgumentParser(description="Data quality incident review")
parser.add_argument("--db", default="incidents.sqlite")
cmd = parser.add_subparsers(dest="command", required=True)
create = cmd.add_parser("submit")
create.add_argument("feed", choices=FIXTURES)
create.add_argument("note")
cmd.add_parser("work")
cmd.add_parser("list")
reviewer = cmd.add_parser("review")
reviewer.add_argument("id", type=int)
reviewer.add_argument("decision", choices=["approve","reject"])
reviewer.add_argument("reason")
cmd.add_parser("retry").add_argument("id", type=int)
if __name__ == "__main__":
    args = parser.parse_args()
    with closing(connect(args.db)) as db:
        if args.command == "submit":
            print(submit(db,args.feed,args.note))
        elif args.command == "work":
            print(work_one(db))
        elif args.command == "review":
            review(db,args.id,args.decision,args.reason)
        elif args.command == "retry":
            retry(db,args.id)
        else:
            for row in db.execute("SELECT id,feed,state,evidence,proposal,decision,reason FROM incidents ORDER BY id"):
                item = dict(row)
                item["evidence"] = json.loads(item["evidence"] or "[]")
                print(json.dumps(item))
