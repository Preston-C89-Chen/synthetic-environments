"""
Prepare YOLO dataset structure with train/val/test split from annotated tiles.

Creates the directory structure and dataset.yaml that Ultralytics expects:
    dataset/
    ├── images/
    │   ├── train/
    │   ├── val/
    │   └── test/
    ├── labels/
    │   ├── train/
    │   ├── val/
    │   └── test/
    └── dataset.yaml

Usage:
    python prepare_dataset.py --images ../data/tiles/ --labels ../data/labels/ --output ../data/dataset/
    python prepare_dataset.py --images ../data/tiles/ --labels ../data/labels/ --output ../data/dataset/ --split 0.7 0.15 0.15
"""

import argparse
import os
import random
import shutil
from pathlib import Path

import yaml


CLASS_NAMES = ["aircraft", "building", "vehicle"]


def prepare_dataset(images_dir: str, labels_dir: str, output_dir: str, split: tuple, seed: int):
    """Create YOLO dataset with train/val/test split."""
    random.seed(seed)

    images_path = Path(images_dir)
    labels_path = Path(labels_dir)
    output_path = Path(output_dir)

    # Find all images that have corresponding labels
    image_extensions = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}
    all_images = [
        f for f in images_path.iterdir()
        if f.suffix.lower() in image_extensions
        and (labels_path / (f.stem + ".txt")).exists()
    ]

    if not all_images:
        print("No images with matching labels found. Check your paths.")
        return

    # Filter out empty label files (images with no annotations)
    annotated_images = []
    for img in all_images:
        label_file = labels_path / (img.stem + ".txt")
        if label_file.stat().st_size > 0:
            annotated_images.append(img)

    print(f"Found {len(all_images)} images with labels, {len(annotated_images)} with annotations")

    # Shuffle and split
    random.shuffle(annotated_images)
    n = len(annotated_images)
    train_end = int(n * split[0])
    val_end = train_end + int(n * split[1])

    splits = {
        "train": annotated_images[:train_end],
        "val": annotated_images[train_end:val_end],
        "test": annotated_images[val_end:],
    }

    # Create directory structure and copy files
    for split_name, split_images in splits.items():
        img_out = output_path / "images" / split_name
        lbl_out = output_path / "labels" / split_name
        img_out.mkdir(parents=True, exist_ok=True)
        lbl_out.mkdir(parents=True, exist_ok=True)

        for img_file in split_images:
            shutil.copy2(img_file, img_out / img_file.name)
            label_file = labels_path / (img_file.stem + ".txt")
            shutil.copy2(label_file, lbl_out / label_file.name)

        print(f"  {split_name}: {len(split_images)} images")

    # Write dataset.yaml
    dataset_yaml = {
        "path": str(output_path.resolve()),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": {i: name for i, name in enumerate(CLASS_NAMES)},
    }

    yaml_path = output_path / "dataset.yaml"
    with open(yaml_path, "w") as f:
        yaml.dump(dataset_yaml, f, default_flow_style=False)

    print(f"\nDataset prepared at {output_path}")
    print(f"Config written to {yaml_path}")


def main():
    parser = argparse.ArgumentParser(description="Prepare YOLO dataset from annotated tiles")
    parser.add_argument("--images", required=True, help="Directory containing image tiles")
    parser.add_argument("--labels", required=True, help="Directory containing YOLO label files")
    parser.add_argument("--output", default="../data/dataset/", help="Output dataset directory")
    parser.add_argument("--split", nargs=3, type=float, default=[0.7, 0.15, 0.15],
                        help="Train/val/test split ratios (default: 0.7 0.15 0.15)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    args = parser.parse_args()

    assert abs(sum(args.split) - 1.0) < 1e-6, "Split ratios must sum to 1.0"
    prepare_dataset(args.images, args.labels, args.output, tuple(args.split), args.seed)


if __name__ == "__main__":
    main()
