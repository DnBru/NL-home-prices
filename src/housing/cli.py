import argparse
import os
import subprocess
import sys

from housing.ingest.cbs import ingest_cbs_kerncijfers, ingest_cbs_prices
from housing.ingest.pdok import ingest_pdok_areas
from housing.load import load_cbs_kerncijfers, load_cbs_prices, load_pdok_areas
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


def run_forecast(horizon: int) -> None:
    """Fit statsmodels ETS forecasts and save to marts.mart_forecast."""
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from analysis.forecast import run_and_save_forecasts

    run_and_save_forecasts(horizon_years=horizon)


def main() -> None:
    parser = argparse.ArgumentParser(description="NL Housing Affordability pipeline CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest_parser = subparsers.add_parser("ingest", help="Download configured sources to data/raw/")
    ingest_parser.add_argument("--only", choices=["all", "cbs", "pdok"], default="all")

    load_parser = subparsers.add_parser("load", help="Load cached data/raw/ files into Postgres")
    load_parser.add_argument("--only", choices=["all", "cbs", "pdok"], default="all")

    dbt_parser = subparsers.add_parser("dbt", help="Run dbt commands with .env loaded")
    dbt_parser.add_argument("dbt_args", nargs=argparse.REMAINDER, help="Arguments passed to dbt")

    fc_parser = subparsers.add_parser(
        "forecast", help="Generate statsmodels ETS forecasts into marts.mart_forecast"
    )
    fc_parser.add_argument("--horizon", type=int, default=3, help="Forecast horizon in years")

    args = parser.parse_args()

    if args.command == "ingest":
        if args.only in ("all", "cbs"):
            ingest_cbs_prices()
            ingest_cbs_kerncijfers()
        if args.only in ("all", "pdok"):
            ingest_pdok_areas()
    elif args.command == "load":
        if args.only in ("all", "cbs"):
            load_cbs_prices()
            load_cbs_kerncijfers()
        if args.only in ("all", "pdok"):
            load_pdok_areas()
    elif args.command == "dbt":
        if not args.dbt_args:
            raise SystemExit("Provide a dbt subcommand, e.g.: python -m housing.cli dbt debug")
        run_dbt(args.dbt_args)
    elif args.command == "forecast":
        run_forecast(args.horizon)


if __name__ == "__main__":
    main()
