import argparse
import os
import subprocess
import sys

from housing.ingest.cbs import ingest_cbs_kerncijfers, ingest_cbs_prices
from housing.load import load_cbs_kerncijfers, load_cbs_prices
from housing.settings import PROJECT_ROOT, get_settings


def run_dbt(dbt_args: list[str]) -> None:
    """Run dbt CLI inside ./dbt with DATABASE_URL loaded from settings/.env."""
    settings = get_settings()
    env = {**os.environ, "DATABASE_URL": settings.database_url}
    dbt_dir = PROJECT_ROOT / "dbt"
    cmd = [
        sys.executable,
        "-m",
        "dbt.cli.main",
        *dbt_args,
        "--project-dir",
        str(dbt_dir),
        "--profiles-dir",
        str(dbt_dir),
    ]
    result = subprocess.run(cmd, env=env, check=False)
    if result.returncode != 0:
        sys.exit(result.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(description="NL Housing Affordability pipeline CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("ingest", help="Download configured sources to data/raw/")
    subparsers.add_parser("load", help="Load cached data/raw/ files into Postgres raw schema")

    dbt_parser = subparsers.add_parser("dbt", help="Run dbt commands with .env loaded")
    dbt_parser.add_argument("dbt_args", nargs=argparse.REMAINDER, help="Arguments passed to dbt")

    args = parser.parse_args()
    if args.command == "ingest":
        ingest_cbs_prices()
        ingest_cbs_kerncijfers()
    elif args.command == "load":
        load_cbs_prices()
        load_cbs_kerncijfers()
    elif args.command == "dbt":
        if not args.dbt_args:
            raise SystemExit("Provide a dbt subcommand, e.g.: python -m housing.cli dbt debug")
        run_dbt(args.dbt_args)


if __name__ == "__main__":
    main()
