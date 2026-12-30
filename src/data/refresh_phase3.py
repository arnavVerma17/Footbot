"""Refresh newer seasons into an isolated dataset; never overwrite Phase 1/2 inputs."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile
import pandas as pd
import requests

from src.data.clean_data import clean_file, KEY, LEAGUES
from src.settings import MASTER, PHASE3_MASTER, ROOT

NEW_RAW = ROOT / "data/raw_phase3"
EXPECTED_COMPLETE = {"E0": 380, "SP1": 380, "I1": 380, "D1": 306, "F1": 306}


def validated_season(path, code, season, complete=False):
    if len(season) != 4 or not season.isdigit() or int(season[2:]) != (int(season[:2])+1) % 100:
        raise ValueError(f"Invalid season code: {season}")
    frame = clean_file(path, code, season)
    start = pd.Timestamp(year=2000+int(season[:2]), month=7, day=1)
    end = start + pd.DateOffset(years=1)
    if frame.empty or not frame.date.between(start, end, inclusive="left").all():
        raise ValueError(f"{path.name}: empty or dates outside {season}")
    if frame.duplicated(KEY).any():
        raise ValueError(f"{path.name}: duplicate matches")
    if len(frame) > EXPECTED_COMPLETE[code] or (complete and len(frame) != EXPECTED_COMPLETE[code]):
        raise ValueError(f"{path.name}: {len(frame)} rows, expected {'exactly' if complete else 'at most'} {EXPECTED_COMPLETE[code]}")
    return frame


def refresh(seasons, local_only=False, raw_dir=NEW_RAW, master=MASTER, output=PHASE3_MASTER, archives=None):
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    frames = [pd.read_csv(master, parse_dates=["date"], dtype={"season": str})]
    # Explicitly supplied seasons, always complete batches across the five leagues.
    seasons = sorted(set(seasons))
    archives = archives or {}
    if not seasons or seasons[0] != "2526" or any(int(b[:2]) != int(a[:2])+1 for a,b in zip(seasons,seasons[1:])):
        raise ValueError("Supply contiguous seasons starting at 2526, so team histories do not skip seasons")
    for season in seasons:
        if season < "2526":
            raise ValueError("Phase 3 refresh accepts 2025/26 and later seasons only")
        complete = season < "2627"
        with TemporaryDirectory(dir=raw_dir) as tmp:
            batch = []
            for code in LEAGUES:
                name = f"{code}_{season}.csv"
                if season in archives:
                    path = Path(tmp) / name
                    with ZipFile(archives[season]) as archive:
                        matches = [item for item in archive.infolist() if Path(item.filename).name.upper() == f"{code}.CSV"]
                        if len(matches) != 1 or matches[0].file_size > 10_000_000:
                            raise ValueError(f"Archive for {season}: missing, duplicate, or oversized {code}.csv")
                        path.write_bytes(archive.read(matches[0]))
                elif local_only:
                    path = raw_dir / name
                else:
                    path = Path(tmp) / name
                    url = f"https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
                    response = requests.get(url, timeout=20)
                    response.raise_for_status()
                    path.write_bytes(response.content)
                batch.append(validated_season(path, code, season, complete))
            if not local_only or season in archives:
                for code in LEAGUES:
                    name = f"{code}_{season}.csv"
                    (Path(tmp) / name).replace(raw_dir / name)
            frames.extend(batch)
            print(f"Validated {season}: {sum(map(len, batch))} matches across five leagues", flush=True)
    combined = pd.concat(frames, ignore_index=True)
    if combined.duplicated(KEY).any():
        raise ValueError("Duplicate match across baseline and new seasons; no output written")
    combined = combined.sort_values(["date", "league", "home_team", "away_team"])
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp_output = output.with_suffix(".tmp")
    combined.to_csv(tmp_output, index=False)
    tmp_output.replace(output)
    print(f"Phase 3 dataset: {len(combined):,} matches through {combined.date.max():%Y-%m-%d}")
    return combined


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", nargs="+", default=["2526", "2627"])
    parser.add_argument("--local-only", action="store_true", help="Read manually downloaded CODE_SEASON.csv files from data/raw_phase3")
    parser.add_argument("--archive", action="append", default=[], metavar="SEASON=ZIP_PATH", help="Import official season ZIP archive instead of downloading individual CSVs")
    args = parser.parse_args()
    try:
        archives = dict(item.split("=", 1) for item in args.archive)
        refresh(args.seasons, args.local_only, archives=archives)
    except (OSError, requests.RequestException, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Refresh failed; existing Phase 3 dataset preserved: {exc}\n")


if __name__ == "__main__":
    main()
