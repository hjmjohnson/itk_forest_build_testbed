#!/usr/bin/env python3
"""ghtp_reply.py — Reply to PR review threads as ONE review, then resolve them.

Every reply in a round goes into a single pending review that is submitted
once, so the PR sends one notification for the round instead of one per
reply (ITK Documentation/AI/pull-requests.md, "Replying to review
comments", from ITK PR #7242 / issue #7171):

    addPullRequestReview        (no event: the review stays pending)
    addPullRequestReviewComment (inReplyTo = the thread's comment), per reply
    submitPullRequestReview     (event COMMENT), once
    resolveReviewThread         for each reply marked resolve

If any reply fails to attach, the pending review is deleted, so nothing is
half-posted.

Usage:
    # A whole round (preferred): replies.json is a list of
    #   {"comment_id": 12345, "body": "Fixed in abc1234.", "resolve": true}
    python3 ghtp_reply.py --owner O --repo R --num N --batch replies.json \\
        [--review-body "Two pushes: ..."] [--dry-run]

    # One reply (still sent as a one-comment review):
    python3 ghtp_reply.py --owner O --repo R --num N \\
        --comment-id 12345 --body "Fixed in abc1234." [--resolve]

Requires: gh CLI (authenticated), python3.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path


def gh(args):
    result = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def graphql(query, **variables):
    args = ["api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        flag = "-F" if isinstance(value, int) and not isinstance(value, bool) else "-f"
        args += [flag, f"{key}={value}"]
    data = json.loads(gh(args))
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"]))
    return data["data"]


def load_replies(args):
    """Return [{comment_id, body, resolve}] from --batch or the single-reply flags."""
    if args.batch:
        replies = json.loads(Path(args.batch).read_text())
    elif args.comment_id is not None and args.body is not None:
        replies = [{"comment_id": args.comment_id, "body": args.body, "resolve": args.resolve}]
    else:
        raise SystemExit("ERROR: give --batch FILE, or both --comment-id and --body")
    out = []
    for r in replies:
        if not str(r.get("body", "")).strip():
            raise SystemExit(f"ERROR: empty body for comment {r.get('comment_id')}")
        out.append(
            {
                "comment_id": int(r["comment_id"]),
                "body": r["body"],
                "resolve": bool(r.get("resolve", False)),
            }
        )
    if not out:
        raise SystemExit("ERROR: no replies given")
    return out


def pr_state(owner, repo, num):
    """PR node id, plus any pending review the viewer already has open."""
    data = graphql(
        """
        query($owner: String!, $repo: String!, $num: Int!) {
          viewer { login }
          repository(owner: $owner, name: $repo) {
            pullRequest(number: $num) {
              id
              reviews(states: PENDING, first: 20) { nodes { id author { login } } }
            }
          }
        }""",
        owner=owner,
        repo=repo,
        num=num,
    )
    pr = data["repository"]["pullRequest"]
    me = data["viewer"]["login"]
    pending = [n["id"] for n in pr["reviews"]["nodes"] if (n.get("author") or {}).get("login") == me]
    return pr["id"], pending


def comment_node_id(owner, repo, num, comment_id):
    """GraphQL node id of a review comment, checked to belong to this PR."""
    c = json.loads(gh(["api", f"repos/{owner}/{repo}/pulls/comments/{comment_id}"]))
    if not c.get("pull_request_url", "").endswith(f"/pulls/{num}"):
        raise RuntimeError(f"comment {comment_id} is not on PR #{num}")
    return c["node_id"]


def lookup_thread_id(owner, repo, num, comment_id):
    """Find the review thread ID that contains a given comment database ID."""
    data = graphql(
        """
        query($owner: String!, $repo: String!, $num: Int!) {
          repository(owner: $owner, name: $repo) {
            pullRequest(number: $num) {
              reviewThreads(first: 100) {
                nodes { id comments(first: 50) { nodes { databaseId } } }
              }
            }
          }
        }""",
        owner=owner,
        repo=repo,
        num=num,
    )
    for thread in data["repository"]["pullRequest"]["reviewThreads"]["nodes"]:
        if any(c["databaseId"] == comment_id for c in thread["comments"]["nodes"]):
            return thread["id"]
    return None


def resolve_thread(thread_id):
    data = graphql(
        """
        mutation($threadId: ID!) {
          resolveReviewThread(input: {threadId: $threadId}) { thread { id isResolved } }
        }""",
        threadId=thread_id,
    )
    return data["resolveReviewThread"]["thread"]["isResolved"]


def post_batch(owner, repo, num, replies, review_body):
    """Attach every reply to one pending review and submit it once."""
    pr_id, pending = pr_state(owner, repo, num)
    if pending:
        raise RuntimeError(
            f"you already have a pending review on #{num} ({pending[0]}); "
            "submit or delete it in the GitHub UI first"
        )
    targets = [(r, comment_node_id(owner, repo, num, r["comment_id"])) for r in replies]

    review_id = graphql(
        """
        mutation($pr: ID!) {
          addPullRequestReview(input: {pullRequestId: $pr}) { pullRequestReview { id } }
        }""",
        pr=pr_id,
    )["addPullRequestReview"]["pullRequestReview"]["id"]

    try:
        for r, node_id in targets:
            graphql(
                """
                mutation($review: ID!, $replyTo: ID!, $body: String!) {
                  addPullRequestReviewComment(input: {
                    pullRequestReviewId: $review, inReplyTo: $replyTo, body: $body
                  }) { comment { id } }
                }""",
                review=review_id,
                replyTo=node_id,
                body=r["body"],
            )
        submitted = graphql(
            """
            mutation($review: ID!, $body: String) {
              submitPullRequestReview(input: {
                pullRequestReviewId: $review, event: COMMENT, body: $body
              }) { pullRequestReview { url } }
            }""",
            review=review_id,
            body=review_body or "",
        )
    except Exception:
        graphql(
            """
            mutation($review: ID!) {
              deletePullRequestReview(input: {pullRequestReviewId: $review}) { clientMutationId }
            }""",
            review=review_id,
        )
        raise
    return submitted["submitPullRequestReview"]["pullRequestReview"]["url"]


def _record_addressed(owner, repo, num, comment_id, script=None):
    """Best-effort: record this concern as addressed in the work-state ledger.
    Never raises — triage must not break if the ledger is unavailable."""
    pw = Path(script) if script else Path.home() / ".claude/skills/gh-comment-cache/scripts/pr_workstate.py"
    if not pw.exists():
        return
    try:
        subprocess.run(
            [sys.executable, str(pw), "concern", f"{owner}/{repo}", str(num),
             str(comment_id), "--by", "gh-triage-pr"],
            capture_output=True, text=True, timeout=15,
        )
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="Reply to PR review threads as one review")
    parser.add_argument("--owner", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--num", required=True, type=int)
    parser.add_argument("--batch", help="JSON list of {comment_id, body, resolve}")
    parser.add_argument("--comment-id", type=int)
    parser.add_argument("--body", help="Reply body (markdown), with --comment-id")
    parser.add_argument("--resolve", action="store_true", help="Resolve the --comment-id thread")
    parser.add_argument("--review-body", help="Optional top-level text for the review")
    parser.add_argument("--dry-run", action="store_true", help="Print the plan, post nothing")
    args = parser.parse_args()

    replies = load_replies(args)
    if args.dry_run:
        print(json.dumps({"review_body": args.review_body, "replies": replies}, indent=2))
        return

    try:
        url = post_batch(args.owner, args.repo, args.num, replies, args.review_body)
        print(f"Review submitted with {len(replies)} repl{'y' if len(replies) == 1 else 'ies'}: {url}",
              file=sys.stderr)
    except Exception as e:
        print(f"ERROR: nothing posted: {e}", file=sys.stderr)
        sys.exit(1)

    failed = 0
    for r in replies:
        _record_addressed(args.owner, args.repo, args.num, r["comment_id"])
        if not r["resolve"]:
            continue
        try:
            thread_id = lookup_thread_id(args.owner, args.repo, args.num, r["comment_id"])
            if thread_id and resolve_thread(thread_id):
                print(f"Thread {thread_id} resolved.", file=sys.stderr)
            else:
                print(f"WARN: could not resolve thread for comment {r['comment_id']}", file=sys.stderr)
                failed = 1
        except Exception as e:
            print(f"ERROR: resolving comment {r['comment_id']}: {e}", file=sys.stderr)
            failed = 1
    sys.exit(failed)


if __name__ == "__main__":
    main()
