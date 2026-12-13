import argparse

from housing.ingest.cbs import ingest_cbs_prices
from housing.load import load_cbs_prices


def main() -> None:
    parser = argparse.ArgumentParser(description="NL Housing Affordability pipeline CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("ingest", help="Download configured sources to data/raw/")
    subparsers.add_parser("load", help="Load cached data/raw/ files into Postgres raw schema")

    args = parser.parse_args()
    if args.command == "ingest":
        ingest_cbs_prices()
    elif args.command == "load":
        load_cbs_prices()


if __name__ == "__main__":
    main()
