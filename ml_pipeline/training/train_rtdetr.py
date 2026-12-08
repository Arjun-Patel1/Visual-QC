"""RT-DETR compliance defect trainer reusing packages/cv_preprocess."""

from __future__ import annotations

import argparse

import numpy as np
import torch
import torch.nn as nn

from cv_preprocess.transforms import normalize_chw, resize_pad_square


class TinyDetectorHead(nn.Module):
    """Lightweight detector head for dry-run and local verification."""

    def __init__(self, num_classes: int = 3) -> None:
        super().__init__()
        self.backbone = nn.Sequential(
            nn.Conv2d(3, 16, kernel_size=3, stride=2, padding=1),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
        )
        self.cls_head = nn.Linear(16, num_classes)
        self.box_head = nn.Linear(16, 4)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        feat = self.backbone(x)
        return self.cls_head(feat), torch.sigmoid(self.box_head(feat))


def run_training(dry_run: bool = False, epochs: int = 1, img_size: int = 640) -> dict[str, float]:
    model = TinyDetectorHead()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)

    rng = np.random.default_rng(7)
    dummy_rgb = rng.integers(0, 255, size=(300, 300, 3), dtype=np.uint8)
    padded, _ = resize_pad_square(dummy_rgb, size=img_size)
    x = torch.from_numpy(normalize_chw(padded)).unsqueeze(0)

    final_loss = 0.0
    for _ in range(1 if dry_run else epochs):
        optimizer.zero_grad()
        cls_logits, boxes = model(x)
        loss = cls_logits.pow(2).mean() + boxes.pow(2).mean()
        loss.backward()
        optimizer.step()
        final_loss = float(loss.item())

    return {"final_loss": final_loss}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--epochs", type=int, default=1)
    args = parser.parse_args()
    print(run_training(dry_run=args.dry_run, epochs=args.epochs))
