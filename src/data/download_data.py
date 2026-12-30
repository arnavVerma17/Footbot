import requests
from pathlib import Path
import time


# ============================================================
# CONFIGURATION
# ============================================================

LEAGUES = {
    "Premier_League": "E0",
    "La_Liga": "SP1",
    "Serie_A": "I1",
    "Bundesliga": "D1",
    "Ligue_1": "F1"
}


SEASONS = [
    "1516",
    "1617",
    "1718",
    "1819",
    "1920",
    "2021",
    "2122",
    "2223",
    "2324",
    "2425"
]


# ============================================================
# PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DATA_FOLDER = PROJECT_ROOT / "data" / "raw"

RAW_DATA_FOLDER.mkdir(parents=True, exist_ok=True)


# ============================================================
# DOWNLOAD FUNCTION
# ============================================================

def download_file(league_name, league_code, season):
    """
    Download one Football-Data CSV file.
    """

    url = (
        f"https://www.football-data.co.uk/"
        f"mmz4281/{season}/{league_code}.csv"
    )

    output_file = (
        RAW_DATA_FOLDER /
        f"{league_code}_{season}.csv"
    )

    print("-" * 60)
    print(f"League : {league_name}")
    print(f"Season : {season}")
    print(f"URL    : {url}")

    # Skip if file already exists
    if output_file.exists() or (league_code == 'E0' and season == '2425' and (RAW_DATA_FOLDER / 'E0.csv').exists()):
        print("Already exists - skipping.")
        return True

    try:

        response = requests.get(url, timeout=30)

        if response.status_code == 200:

            output_file.write_bytes(response.content)

            print("Download successful!")
            print(f"Saved: {output_file}")

            return True

        else:

            print(
                f"Download failed. "
                f"HTTP Status: {response.status_code}"
            )

            return False

    except requests.RequestException as error:

        print(f"Download error: {error}")

        return False


# ============================================================
# MAIN PROGRAM
# ============================================================

def main():

    total_files = len(LEAGUES) * len(SEASONS)

    successful = 0
    failed = 0

    print("=" * 60)
    print("FOOTBALL DATA DOWNLOADER")
    print("=" * 60)

    print(f"Leagues : {len(LEAGUES)}")
    print(f"Seasons : {len(SEASONS)}")
    print(f"Total files: {total_files}")

    print()

    for league_name, league_code in LEAGUES.items():

        for season in SEASONS:

            success = download_file(
                league_name,
                league_code,
                season
            )

            if success:
                successful += 1
            else:
                failed += 1

            # Small delay between requests
            time.sleep(0.5)

    print()
    print("=" * 60)
    print("DOWNLOAD COMPLETE")
    print("=" * 60)

    print(f"Successful : {successful}")
    print(f"Failed     : {failed}")
    print(f"Total      : {total_files}")


if __name__ == "__main__":
    main()