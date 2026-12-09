import argparse
import sys

from .site import export_site
from .source import load_league_folder
from .teamdir import load_team_csv


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write site JSON from an FBPB3 HTML Output folder.")
    parser.add_argument("html_folder")
    parser.add_argument("league_key")
    parser.add_argument("out_dir")
    parser.add_argument("state_dir")
    parser.add_argument("--teams-csv")
    parser.add_argument("--season", type=int)
    args = parser.parse_args(argv)
    source = load_league_folder(args.html_folder, args.league_key, args.season)
    teams = {args.league_key: load_team_csv(args.teams_csv, args.league_key)} if args.teams_csv else None
    print(export_site([source], args.out_dir, args.state_dir, teams=teams))
    return 0


if __name__ == "__main__":
    sys.exit(main())
