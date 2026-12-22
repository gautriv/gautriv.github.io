"""Print aggregate newsletter subscriber counts from the private S3 store."""

import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone


BUCKET = "survival-stack-assets-1779420038"
PREFIX = "private/subscribers/"
RECORD_KEY = re.compile(r"private/subscribers/[0-9a-f]{16}\.json")


def aws(*args):
    return subprocess.check_output(
        [
            "aws", "--region", "us-east-1", "--no-cli-pager", "--no-cli-auto-prompt",
            "--cli-connect-timeout", "8", "--cli-read-timeout", "20", *args,
        ],
        stderr=subprocess.PIPE,
    )


def report():
    keys = json.loads(aws(
        "s3api", "list-objects-v2", "--bucket", BUCKET, "--prefix", PREFIX,
        "--query", "Contents[].Key", "--output", "json",
    ))
    counts = Counter(active=0, unsubscribed_or_bounced=0, complaints=0)
    sources = Counter(dispatch=0, kit_optin=0, other=0)
    for key in keys or []:
        if not RECORD_KEY.fullmatch(key):
            continue
        record = json.loads(aws("s3", "cp", f"s3://{BUCKET}/{key}", "-", "--only-show-errors"))
        if record.get("complaint"):
            counts["complaints"] += 1
        elif record.get("unsubscribed_at"):
            counts["unsubscribed_or_bounced"] += 1
        else:
            counts["active"] += 1
            source = record.get("source")
            sources[source if source in ("dispatch", "kit_optin") else "other"] += 1

    return {
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **counts,
        "active_by_source": sources,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(report(), indent=2))
    except FileNotFoundError:
        sys.exit("Subscriber count unavailable. The AWS CLI was not found.")
    except subprocess.CalledProcessError as error:
        detail = error.stderr.lower()
        if b"aws login" in detail or b"expired" in detail or b"unable to locate credentials" in detail:
            sys.exit("Subscriber count unavailable. Sign in again with aws login.")
        if b"accessdenied" in detail or b"access denied" in detail:
            sys.exit("Subscriber count unavailable. AWS denied access to the subscriber store.")
        if b"could not connect" in detail or b"timed out" in detail:
            sys.exit("Subscriber count unavailable. Could not reach the AWS endpoint.")
        sys.exit("Subscriber count unavailable. An AWS read failed.")
    except (ValueError, TypeError, AttributeError):
        sys.exit("Subscriber count unavailable. S3 returned an invalid subscriber record or listing.")
