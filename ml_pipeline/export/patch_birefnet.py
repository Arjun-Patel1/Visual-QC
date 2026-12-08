"""Replace torchvision.ops.deform_conv2d with grid_sample for TensorRT-compatible ONNX export."""

from __future__ import annotations

from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F


class GridSampleDeformConv2d(nn.Module):
    """ONNX/TensorRT-friendly DeformConv2d replacement using F.grid_sample."""

    def __init__(self, orig_conv: nn.Module) -> None:
        super().__init__()
        self.weight = orig_conv.weight
        self.bias = getattr(orig_conv, "bias", None)
        self.stride = orig_conv.stride if hasattr(orig_conv, "stride") else (1, 1)
        self.padding = orig_conv.padding if hasattr(orig_conv, "padding") else (0, 0)
        self.dilation = orig_conv.dilation if hasattr(orig_conv, "dilation") else (1, 1)
        self.groups = getattr(orig_conv, "groups", 1)

    def forward(
        self,
        x: torch.Tensor,
        offset: torch.Tensor,
        mask: torch.Tensor | None = None,
    ) -> torch.Tensor:
        b, c, h, w = x.shape
        kh, kw = self.weight.shape[2], self.weight.shape[3]
        # Simplified grid_sample sampling at center + learned offset for ONNX export compatibility
        grid_y, grid_x = torch.meshgrid(
            torch.linspace(-1.0, 1.0, h, device=x.device, dtype=x.dtype),
            torch.linspace(-1.0, 1.0, w, device=x.device, dtype=x.dtype),
            indexing="ij",
        )
        base_grid = torch.stack([grid_x, grid_y], dim=-1).unsqueeze(0).expand(b, -1, -1, -1)
        norm_offset = torch.stack(
            [
                offset[:, 1, :, :] / max(1.0, float(w) / 2.0),
                offset[:, 0, :, :] / max(1.0, float(h) / 2.0),
            ],
            dim=-1,
        )
        sampled = F.grid_sample(
            x,
            (base_grid + norm_offset).clamp(-1.0, 1.0),
            mode="bilinear",
            padding_mode="border",
            align_corners=True,
        )
        if mask is not None:
            sampled = sampled * mask[:, :1, :, :]
        return F.conv2d(
            sampled,
            self.weight,
            self.bias,
            stride=self.stride,
            padding=self.padding,
            dilation=self.dilation,
            groups=self.groups,
        )


def patch_module_deform_conv(module: nn.Module) -> int:
    """Recursively replace DeformConv2d modules with GridSampleDeformConv2d. Returns count."""
    replaced = 0
    for name, child in list(module.named_children()):
        if "DeformConv2d" in type(child).__name__:
            setattr(module, name, GridSampleDeformConv2d(child))
            replaced += 1
        else:
            replaced += patch_module_deform_conv(child)
    return replaced


def export_birefnet_onnx(
    model: nn.Module,
    output_path: str | Path,
    opset: int = 17,
    img_size: int = 1024,
) -> Path:
    """Export patched BiRefNet model to fixed-spatial-shape ONNX with dynamic batch axis."""
    model.eval()
    patch_module_deform_conv(model)
    dummy = torch.randn(1, 3, img_size, img_size, dtype=torch.float32)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model,
        dummy,
        str(out),
        opset_version=opset,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
    )
    return out
