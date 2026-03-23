"""
Train YOLOv8-seg instance segmentation model on annotated satellite imagery.

Usage:
    python train.py --data ../data/dataset.yaml --epochs 50 --imgsz 512
    python train.py --data ../data/dataset.yaml --epochs 100 --batch 8 --device mps
"""

import argparse
from pathlib import Path

from ultralytics import YOLO


def train(data_yaml: str, epochs: int, imgsz: int, batch: int, device: str, project_dir: str):
    """Fine-tune YOLOv8n-seg on custom dataset."""
    model = YOLO("yolov8n-seg.pt")

    results = model.train(
        data=data_yaml,
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        project=project_dir,
        name="sfo_segmentation",
        patience=15,          # early stopping patience
        save=True,
        save_period=10,       # checkpoint every 10 epochs
        plots=True,           # save training curves
        verbose=True,
    )

    print(f"\nTraining complete. Results saved to {project_dir}/sfo_segmentation/")
    print(f"Best weights: {project_dir}/sfo_segmentation/weights/best.pt")
    return results


def main():
    parser = argparse.ArgumentParser(description="Train YOLOv8-seg on SFO satellite data")
    parser.add_argument("--data", required=True, help="Path to dataset.yaml")
    parser.add_argument("--epochs", type=int, default=50, help="Training epochs")
    parser.add_argument("--imgsz", type=int, default=512, help="Image size")
    parser.add_argument("--batch", type=int, default=16, help="Batch size")
    parser.add_argument("--device", default="mps", help="Device: cpu, mps, cuda, 0, etc.")
    parser.add_argument("--project", default="../models", help="Project output directory")
    args = parser.parse_args()

    train(args.data, args.epochs, args.imgsz, args.batch, args.device, args.project)


if __name__ == "__main__":
    main()
