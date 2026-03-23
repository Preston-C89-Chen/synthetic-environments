"""
Set up Label Studio project and import tiles for annotation.

Prerequisites: Label Studio running at localhost:8080.
On first run, create an account at http://localhost:8080 and get your API token
from Account & Settings > Access Token.

Usage:
    python setup_label_studio.py --token YOUR_API_TOKEN
    python setup_label_studio.py --token YOUR_API_TOKEN --tiles ../data/tiles/annotate/
"""

import argparse
from pathlib import Path

import requests

DEFAULT_URL = "http://localhost:8080"

LABEL_CONFIG = """<View>
  <Image name="image" value="$image"/>
  <PolygonLabels name="label" toName="image" strokeWidth="2" pointSize="small" opacity="0.5">
    <Label value="aircraft" background="#FF6B6B"/>
    <Label value="building" background="#4ECDC4"/>
    <Label value="vehicle" background="#FFE66D"/>
  </PolygonLabels>
</View>"""


def create_project(token: str, ls_url: str) -> int:
    """Create a Label Studio project with our annotation config."""
    headers = {"Authorization": f"Token {token}"}

    resp = requests.post(
        f"{ls_url}/api/projects",
        headers=headers,
        json={
            "title": "SFO Satellite Annotation",
            "description": "Instance segmentation: aircraft, building, vehicle",
            "label_config": LABEL_CONFIG,
            "is_published": True,
        },
    )
    resp.raise_for_status()
    project_id = resp.json()["id"]
    print(f"Created project #{project_id}: SFO Satellite Annotation")
    return project_id


def setup_local_storage(token: str, project_id: int, tiles_dir: str, ls_url: str) -> int:
    """Configure local file storage for tile images."""
    headers = {"Authorization": f"Token {token}"}
    abs_path = str(Path(tiles_dir).resolve())

    resp = requests.post(
        f"{ls_url}/api/storages/localfiles",
        headers=headers,
        json={
            "project": project_id,
            "path": abs_path,
            "regex_filter": ".*\\.png$",
            "use_blob_urls": True,
            "title": "Annotation Tiles",
        },
    )
    resp.raise_for_status()
    storage_id = resp.json()["id"]
    print(f"Created local storage #{storage_id} -> {abs_path}")

    # Sync storage to import tasks
    resp = requests.post(
        f"{ls_url}/api/storages/localfiles/{storage_id}/sync",
        headers=headers,
    )
    resp.raise_for_status()
    print(f"Synced storage — tiles imported as tasks")
    return storage_id


def import_as_urls(token: str, project_id: int, tiles_dir: str, ls_url: str):
    """Alternative: import tiles as URL references (if local storage fails)."""
    headers = {"Authorization": f"Token {token}"}
    abs_path = Path(tiles_dir).resolve()

    tiles = sorted(abs_path.glob("*.png"))
    tasks = []
    for tile in tiles:
        tasks.append({"image": f"/data/local-files/?d={tile}"})

    # Batch import
    resp = requests.post(
        f"{ls_url}/api/projects/{project_id}/import",
        headers=headers,
        json=tasks,
    )
    resp.raise_for_status()
    print(f"Imported {len(tasks)} tasks to project #{project_id}")


def main():
    parser = argparse.ArgumentParser(description="Set up Label Studio project")
    parser.add_argument("--token", required=True, help="Label Studio API token")
    parser.add_argument("--tiles", default="../data/tiles/annotate/", help="Tiles directory")
    parser.add_argument("--url", default=DEFAULT_URL, help="Label Studio URL")
    args = parser.parse_args()

    ls_url = args.url

    project_id = create_project(args.token, ls_url)

    try:
        setup_local_storage(args.token, project_id, args.tiles, ls_url)
    except Exception as e:
        print(f"Local storage failed ({e}), trying URL import...")
        import_as_urls(args.token, project_id, args.tiles, ls_url)

    print(f"\nDone! Open {ls_url}/projects/{project_id} to start annotating.")
    print(f"Target: 50+ polygon annotations across aircraft, building, vehicle")


if __name__ == "__main__":
    main()
