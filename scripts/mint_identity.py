"""Mint an X-User-Token for local testing and gateway integration checks.

The token is what the gateway sends after it authenticates a caller; it is not
a secret to commit. The signing key is derived from APP_AUTH_TOKEN, so the
minting process must run with the same APP_AUTH_TOKEN value as the service.

Usage:
    APP_AUTH_TOKEN=<secret> python scripts/mint_identity.py \
        --user-id user-1 --org-id org-alpha --role member --ttl 3600
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from app.identity import encode_identity


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--org-id", required=True)
    parser.add_argument("--role", choices=("member", "admin"), default="member")
    parser.add_argument("--ttl", type=int, default=3600, help="lifetime in seconds")
    args = parser.parse_args()
    secret = os.environ.get("APP_AUTH_TOKEN")
    if not secret:
        print("APP_AUTH_TOKEN is required to derive the signing key", file=sys.stderr)
        return 2
    token = encode_identity(
        args.user_id,
        args.org_id,
        args.role,
        ttl_seconds=args.ttl,
        auth_token=secret,
    )
    print(token)
    print(f"expires at unix:{int(time.time()) + args.ttl}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
