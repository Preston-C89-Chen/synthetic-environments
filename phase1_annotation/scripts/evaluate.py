"""
Evaluate trained YOLOv8-seg model and generate inference visualizations.

Usage:
    python evaluate.py --weights ../models/sfo_segmentation/weights/best.pt --data ../data/dataset.yaml
    python evaluate.py --weights ../models/sfo_segmentation/weights/best.pt --source ../data/tiles/ --visualize
"""

import argparse
import json
from pathlib import Path

from ultralytics import YOLO


def evaluate(weights: str, data_yaml: str, device: str, project_dir: str):
    """Run validation and save metrics."""
    model = YOLO(weights)

    metrics = model.val(
        data=data_yaml,
        device=device,
        project=project_dir,
        name="evaluation",
        plots=True,
        verbose=True,
    )

    # Extract and save key metrics
    results = {
        "mAP50": float(metrics.seg.map50),
        "mAP50_95": float(metrics.seg.map),
        "per_class_mAP50": {
            name: float(ap)
            for name, ap in zip(metrics.names.values(), metrics.seg.ap50)
        },
    }

    output_path = Path(project_dir) / "evaluation" / "metrics.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n{'='*50}")
    print(f"  mAP@0.5:      {results['mAP50']:.4f}")
    print(f"  mAP@0.5:0.95: {results['mAP50_95']:.4f}")
    print(f"  Per-class mAP@0.5:")
    for cls, ap in results["per_class_mAP50"].items():
        print(f"    {cls}: {ap:.4f}")
    print(f"{'='*50}")
    print(f"Metrics saved to {output_path}")

    return results


def visualize_predictions(weights: str, source: str, device: str, project_dir: str):
    """Run inference on images and save visualizations."""
    model = YOLO(weights)

    results = model.predict(
        source=source,
        device=device,
        project=project_dir,
        name="visualizations",
        save=True,
        save_txt=True,
        conf=0.25,
        iou=0.45,
        show_labels=True,
        show_conf=True,
        line_width=2,
    )

    print(f"\nInference visualizations saved to {project_dir}/visualizations/")
    return results


def main():
    parser = argparse.ArgumentParser(description="Evaluate YOLOv8-seg model")
    parser.add_argument("--weights", required=True, help="Path to model weights (.pt)")
    parser.add_argument("--data", help="Path to dataset.yaml (for validation)")
    parser.add_argument("--source", help="Path to images for inference visualization")
    parser.add_argument("--device", default="mps", help="Device: cpu, mps, cuda")
    parser.add_argument("--project", default="../results", help="Output directory")
    parser.add_argument("--visualize", action="store_true", help="Run inference visualization")
    args = parser.parse_args()

    if args.data:
        evaluate(args.weights, args.data, args.device, args.project)

    if args.visualize and args.source:
        visualize_predictions(args.weights, args.source, args.device, args.project)

    if not args.data and not (args.visualize and args.source):
        parser.error("Provide --data for evaluation and/or --source with --visualize for inference")


if __name__ == "__main__":
    main()
