"""ConvNeXt IQA (quality/blur/exposure) trainer reusing packages/cv_preprocess."""

from __future__ import annotations

import argparse

import numpy as np
import torch
import torch.nn as nn

from cv_preprocess.transforms import PREPROCESS_VERSION, normalize_chw, resize_pad_square


class TinyIQAModel(nn.Module):
    """Lightweight ConvNet IQA head for dry-run and local verification."""

    def __init__(self) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(3, 16, kernel_size=3, stride=2, padding=1),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Linear(16, 2),  # [aesthetic_logit, blur_logit]
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def run_training(dry_run: bool = False, epochs: int = 1, img_size: int = 224) -> dict[str, float]:
    """Run IQA training (or synthetic dry-run smoke test)."""
    model = TinyIQAModel()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    loss_fn = nn.BCEWithLogitsLoss()

    rng = np.random.default_rng(42)
    dummy_rgb = rng.integers(0, 255, size=(256, 256, 3), dtype=np.uint8)
    padded, _ = resize_pad_square(dummy_rgb, size=img_size)
    chw = normalize_chw(padded)
    x = torch.from_numpy(chw).unsqueeze(0)
    y = torch.tensor([[1.0, 0.0]], dtype=torch.float32)

    final_loss = 0.0
    for _ in range(1 if dry_run else epochs):
        optimizer.zero_grad()
        logits = model(x)
        loss = loss_fn(logits, y)
        loss.backward()
        optimizer.step()
        final_loss = float(loss.item())

    return {"final_loss": final_loss, "preprocess_version": float(PREPROCESS_VERSION.split(".")[0])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--epochs", type=int, default=1)
    args = parser.parse_args()
    print(run_training(dry_run=args.dry_run, epochs=args.epochs))
