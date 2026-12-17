"""Make licence keys for Boost It Junior. Run this on YOUR PC only.

One-time setup (creates your private signing key and puts the matching public
key into the app's code):

    python tools/make_licence_key.py init

Then rebuild the app so it ships with that public key. To make a key for a buyer:

    python tools/make_licence_key.py make --name "Ravi Kumar" --email ravi@example.com --plan monthly --days 31
    python tools/make_licence_key.py make --name "Ravi Kumar" --plan yearly --days 366
    python tools/make_licence_key.py make --name "Ravi Kumar" --plan lifetime
    python tools/make_licence_key.py make --name "Ravi Kumar" --expires 2027-12-31

The private key file is the only thing that can make keys. Never commit it,
email it or put it in a shared folder. Keep a backup on a USB stick or in your
password manager: if you lose it you must run init again, and every key you
sold before stops working in the next build.
"""
import argparse
import datetime as dt
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from boost_it.licensing import ed25519  # noqa: E402
from boost_it.licensing.keys import make_key, parse_key  # noqa: E402

DEFAULT_KEY_FILE = os.path.join(os.path.expanduser("~"), ".boost_it_licence", "private_key.txt")
PUBLIC_KEY_PY = os.path.join(ROOT, "boost_it", "licensing", "public_key.py")


def _read_secret(path):
    try:
        with open(path, "r", encoding="ascii") as f:
            secret = bytes.fromhex(f.read().strip())
    except FileNotFoundError:
        sys.exit(f"No private key at {path}. Run:  python tools/make_licence_key.py init")
    if len(secret) != 32:
        sys.exit(f"{path} is not a valid private key file.")
    return secret


def _write_public_key(pub_hex):
    with open(PUBLIC_KEY_PY, "r", encoding="utf-8") as f:
        src = f.read()
    src = re.sub(r'PUBLIC_KEY_HEX = ".*"', f'PUBLIC_KEY_HEX = "{pub_hex}"', src)
    with open(PUBLIC_KEY_PY, "w", encoding="utf-8") as f:
        f.write(src)


def cmd_init(args):
    path = args.key_file
    if os.path.exists(path) and not args.force:
        secret = _read_secret(path)
        print(f"Private key already exists at {path}; keeping it.")
    else:
        if os.path.abspath(path).startswith(ROOT + os.sep):
            sys.exit("Keep the private key outside the app folder so it can never be committed.")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        secret = os.urandom(32)
        with open(path, "w", encoding="ascii") as f:
            f.write(secret.hex() + "\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        print(f"New private key saved to {path}. Back it up somewhere safe and private.")
    pub_hex = ed25519.secret_to_public(secret).hex()
    _write_public_key(pub_hex)
    print(f"Public key written to boost_it/licensing/public_key.py:\n  {pub_hex}")
    print("Commit that file, then rebuild the app.")


def cmd_make(args):
    secret = _read_secret(args.key_file)
    today = dt.date.today()
    expires = None
    if args.expires:
        expires = dt.date.fromisoformat(args.expires)
    elif args.days:
        expires = today + dt.timedelta(days=args.days)
    key = make_key(secret, name=args.name, email=args.email or "", plan=args.plan,
                   expires=expires, issued=today)
    info = parse_key(key, ed25519.secret_to_public(secret))  # self-check
    until = f"until {info.expires:%d %b %Y}" if info.expires else "with no end date"
    print(f"Key for {info.name or info.email} ({info.plan}), valid {until}:\n")
    print(key)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make Boost It Junior licence keys.")
    ap.add_argument("--key-file", default=DEFAULT_KEY_FILE,
                    help=f"private key file (default {DEFAULT_KEY_FILE})")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init", help="create the signing key and set the app's public key")
    p_init.add_argument("--force", action="store_true", help="replace an existing private key")
    p_init.set_defaults(func=cmd_init)
    p_make = sub.add_parser("make", help="make a key for a buyer")
    p_make.add_argument("--name", required=True)
    p_make.add_argument("--email", default="")
    p_make.add_argument("--plan", default="lifetime", help="monthly, yearly, lifetime...")
    g = p_make.add_mutually_exclusive_group()
    g.add_argument("--days", type=int, help="key works for this many days from today")
    g.add_argument("--expires", help="last valid day, YYYY-MM-DD")
    p_make.set_defaults(func=cmd_make)
    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
