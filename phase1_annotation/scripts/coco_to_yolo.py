"""
Convert COCO JSON annotations to YOLO segmentation format.

YOLO seg format: <class_id> <x1> <y1> <x2> <y2> ... <xn> <yn>
All coordinates are normalized to [0, 1].

Usage:
    python coco_to_yolo.py --coco ../data/annotations/instances.json --output ../data/labels/ --images ../data/tiles/
"""

import argparse
import json
import os
from pathlib import Path


# Class mapping matching our ontology
CLASS_MAP = {
    "aircraft": 0,
    "building": 1,
    "vehicle": 2,
}


def coco_to_yolo_seg(coco_path: str, output_dir: str, images_dir: str):
    """Convert COCO JSON to YOLO segmentation label files."""
    with open(coco_path) as f:
        coco = json.load(f)

    # Build lookup tables
    images = {img["id"]: img for img in coco["images"]}
    categories = {cat["id"]: cat["name"] for cat in coco["categories"]}

    os.makedirs(output_dir, exist_ok=True)

    # Group annotations by image
    annotations_by_image = {}
    for ann in coco["annotations"]:
        img_id = ann["image_id"]
        annotations_by_image.setdefault(img_id, []).append(ann)

    converted = 0
    skipped = 0

    for img_id, img_info in images.items():
        img_w = img_info["width"]
        img_h = img_info["height"]
        filename = Path(img_info["file_name"]).stem + ".txt"

        lines = []
        for ann in annotations_by_image.get(img_id, []):
            cat_name = categories[ann["category_id"]]
            if cat_name not in CLASS_MAP:
                skipped += 1
                continue

            class_id = CLASS_MAP[cat_name]

            # COCO segmentation can be a list of polygons
            for seg in ann.get("segmentation", []):
                if isinstance(seg, dict):
                    # RLE format — skip for now
                    skipped += 1
                    continue

                # Normalize coordinates
                normalized = []
                for i in range(0, len(seg), 2):
                    x = seg[i] / img_w
                    y = seg[i + 1] / img_h
                    normalized.extend([f"{x:.6f}", f"{y:.6f}"])

                if len(normalized) >= 6:  # minimum 3 points
                    lines.append(f"{class_id} " + " ".join(normalized))
                    converted += 1

        label_path = os.path.join(output_dir, filename)
        with open(label_path, "w") as f:
            f.write("\n".join(lines))

    print(f"Converted {converted} annotations, skipped {skipped}")
    print(f"Labels written to {output_dir}")


def main():
    parser = argparse.ArgumentParser(description="Convert COCO JSON to YOLO seg format")
    parser.add_argument("--coco", required=True, help="Path to COCO instances JSON")
    parser.add_argument("--output", default="../data/labels/", help="Output directory for label files")
    parser.add_argument("--images", default="../data/tiles/", help="Images directory (for reference)")
    args = parser.parse_args()

    coco_to_yolo_seg(args.coco, args.output, args.images)


if __name__ == "__main__":
    main()
