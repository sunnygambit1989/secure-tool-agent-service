import argparse

from app.auth import mint_token
from app.config import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Mint a local demo JWT")
    parser.add_argument("--user", required=True, help="User identifier")
    parser.add_argument("--role", choices=("user", "admin"), default="user")
    parser.add_argument("--lifetime", type=int, default=3600, help="Lifetime in seconds")
    args = parser.parse_args()
    print(mint_token(Settings.from_env(), args.user, args.role, args.lifetime))


if __name__ == "__main__":
    main()
