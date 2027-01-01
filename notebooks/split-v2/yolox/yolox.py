"""YOLOX-L behind the same interface as the other detectors, for the split v2 baseline (docs/evaluation-record.md).

`build_model` returns a module that `train.fit`, `train.evaluate` and `export_onnx` can use as they are: it takes
`pixel_values` (RGB, 0 to 1, square) and gives `.loss` in training, or `.logits` (1, 300, 4) and `.pred_boxes`
(1, 300, 4; normalised cx, cy, w, h) in evaluation. Duplicate boxes are removed inside the model.

The network (BaseConv to Head) is adapted from YOLOX 0.1.1rc0, commit 4197784, https://github.com/Megvii-BaseDetection/YOLOX:

    Copyright (c) Megvii Inc. All rights reserved. Licensed under the Apache License, Version 2.0.

Changes: one file; depthwise layers, the L1 loss and the out-of-memory fallback are left out; the losses always run
in float32; the neck is not called "backbone"; pre- and post-processing are part of the model; no torchvision.
"""

import math
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import torch
import torch.nn.functional as F
from torch import nn

from rice_pest_detector import CLASS_NAMES, SPECIES_OF_CLASS
from rice_pest_detector.fetch import download

BASE_MODEL, REVISION = "yolox-l", "0.1.1rc0"
WEIGHTS_URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_l.pth"
WEIGHTS_BYTES = 434_357_141
WEIGHTS_MD5 = "4870393c1c6503967ab1858bf16839df"
WEIGHTS_SHA256 = "1e6b7fa6240375370b2a8a8eab9066b3cdd43fd1d0bfa8d2027fd3a51def2917"
SIZES = {BASE_MODEL: (1.0, 1.0), "__tiny_yolox__": (0.33, 0.125)}  # depth, width; the tiny one is for tests

NMS_IOU = 0.65  # the authors' own evaluation setting
CANDIDATES = 3000  # best-scoring boxes that enter duplicate removal; the fullest tray holds 106 insects
MAX_DETECTIONS = 300  # as many as the other models' queries
MIN_SCORE = 1e-7  # keeps log(p / (1 - p)) finite in float32
SPECIES = [sorted(set(SPECIES_OF_CLASS.values())).index(SPECIES_OF_CLASS[c]) for c in range(len(CLASS_NAMES))]


class BaseConv(nn.Module):
    def __init__(self, in_channels, out_channels, ksize, stride):
        super().__init__()
        self.conv = nn.Conv2d(in_channels, out_channels, ksize, stride, (ksize - 1) // 2, bias=False)
        self.bn = nn.BatchNorm2d(out_channels, eps=1e-3, momentum=0.03)
        self.act = nn.SiLU(inplace=True)

    def forward(self, x):
        return self.act(self.bn(self.conv(x)))


class Bottleneck(nn.Module):
    def __init__(self, channels, shortcut):
        super().__init__()
        self.conv1 = BaseConv(channels, channels, 1, 1)
        self.conv2 = BaseConv(channels, channels, 3, 1)
        self.use_add = shortcut

    def forward(self, x):
        y = self.conv2(self.conv1(x))
        return y + x if self.use_add else y


class CSPLayer(nn.Module):
    def __init__(self, in_channels, out_channels, n, shortcut=True):
        super().__init__()
        hidden = out_channels // 2
        self.conv1 = BaseConv(in_channels, hidden, 1, 1)
        self.conv2 = BaseConv(in_channels, hidden, 1, 1)
        self.conv3 = BaseConv(2 * hidden, out_channels, 1, 1)
        self.m = nn.Sequential(*[Bottleneck(hidden, shortcut) for _ in range(n)])

    def forward(self, x):
        return self.conv3(torch.cat((self.m(self.conv1(x)), self.conv2(x)), dim=1))


class SPPBottleneck(nn.Module):
    def __init__(self, channels, kernel_sizes=(5, 9, 13)):
        super().__init__()
        hidden = channels // 2
        self.conv1 = BaseConv(channels, hidden, 1, 1)
        self.m = nn.ModuleList([nn.MaxPool2d(ks, 1, ks // 2) for ks in kernel_sizes])
        self.conv2 = BaseConv(hidden * (len(kernel_sizes) + 1), channels, 1, 1)

    def forward(self, x):
        x = self.conv1(x)
        return self.conv2(torch.cat([x] + [m(x) for m in self.m], dim=1))


class Focus(nn.Module):
    def __init__(self, in_channels, out_channels):
        super().__init__()
        self.conv = BaseConv(in_channels * 4, out_channels, 3, 1)

    def forward(self, x):
        return self.conv(torch.cat((x[..., ::2, ::2], x[..., 1::2, ::2], x[..., ::2, 1::2], x[..., 1::2, 1::2]), 1))


class CSPDarknet(nn.Module):
    def __init__(self, depth, width):
        super().__init__()
        c, n = int(width * 64), max(round(depth * 3), 1)
        self.stem = Focus(3, c)
        self.dark2 = nn.Sequential(BaseConv(c, c * 2, 3, 2), CSPLayer(c * 2, c * 2, n))
        self.dark3 = nn.Sequential(BaseConv(c * 2, c * 4, 3, 2), CSPLayer(c * 4, c * 4, n * 3))
        self.dark4 = nn.Sequential(BaseConv(c * 4, c * 8, 3, 2), CSPLayer(c * 8, c * 8, n * 3))
        self.dark5 = nn.Sequential(BaseConv(c * 8, c * 16, 3, 2), SPPBottleneck(c * 16),
                                   CSPLayer(c * 16, c * 16, n, shortcut=False))

    def forward(self, x):
        d3 = self.dark3(self.dark2(self.stem(x)))
        d4 = self.dark4(d3)
        return d3, d4, self.dark5(d4)


class Neck(nn.Module):
    """YOLOPAFPN: the backbone and the layers that mix its three scales."""

    def __init__(self, depth, width):
        super().__init__()
        c3, c4, c5 = (int(c * width) for c in (256, 512, 1024))
        n = round(3 * depth)
        self.backbone = CSPDarknet(depth, width)
        self.lateral_conv0 = BaseConv(c5, c4, 1, 1)
        self.C3_p4 = CSPLayer(2 * c4, c4, n, False)
        self.reduce_conv1 = BaseConv(c4, c3, 1, 1)
        self.C3_p3 = CSPLayer(2 * c3, c3, n, False)
        self.bu_conv2 = BaseConv(c3, c3, 3, 2)
        self.C3_n3 = CSPLayer(2 * c3, c4, n, False)
        self.bu_conv1 = BaseConv(c4, c4, 3, 2)
        self.C3_n4 = CSPLayer(2 * c4, c5, n, False)
        self.upsample = nn.Upsample(scale_factor=2, mode="nearest")

    def forward(self, x):
        x2, x1, x0 = self.backbone(x)
        fpn_out0 = self.lateral_conv0(x0)
        f_out0 = self.C3_p4(torch.cat([self.upsample(fpn_out0), x1], 1))
        fpn_out1 = self.reduce_conv1(f_out0)
        pan_out2 = self.C3_p3(torch.cat([self.upsample(fpn_out1), x2], 1))
        pan_out1 = self.C3_n3(torch.cat([self.bu_conv2(pan_out2), fpn_out1], 1))
        pan_out0 = self.C3_n4(torch.cat([self.bu_conv1(pan_out1), fpn_out0], 1))
        return pan_out2, pan_out1, pan_out0


def pairwise_iou(a, b):
    """IoU of every box in `a` with every box in `b`; boxes are cx, cy, w, h."""
    tl = torch.max(a[:, None, :2] - a[:, None, 2:] / 2, b[:, :2] - b[:, 2:] / 2)
    br = torch.min(a[:, None, :2] + a[:, None, 2:] / 2, b[:, :2] + b[:, 2:] / 2)
    inter = (br - tl).clamp(min=0).prod(2)
    return inter / (a[:, 2:].prod(1)[:, None] + b[:, 2:].prod(1) - inter + 1e-16)


class Head(nn.Module):
    strides = (8, 16, 32)

    def __init__(self, num_classes, width):
        super().__init__()
        self.num_classes, c = num_classes, int(256 * width)
        self.stems = nn.ModuleList([BaseConv(int(i * width), c, 1, 1) for i in (256, 512, 1024)])
        self.cls_convs = nn.ModuleList([nn.Sequential(BaseConv(c, c, 3, 1), BaseConv(c, c, 3, 1)) for _ in range(3)])
        self.reg_convs = nn.ModuleList([nn.Sequential(BaseConv(c, c, 3, 1), BaseConv(c, c, 3, 1)) for _ in range(3)])
        self.cls_preds = nn.ModuleList([nn.Conv2d(c, num_classes, 1) for _ in range(3)])
        self.reg_preds = nn.ModuleList([nn.Conv2d(c, 4, 1) for _ in range(3)])
        self.obj_preds = nn.ModuleList([nn.Conv2d(c, 1, 1) for _ in range(3)])
        for conv in (*self.cls_preds, *self.obj_preds):  # start with every score near 0.01
            nn.init.constant_(conv.bias, -math.log((1 - 0.01) / 0.01))

    def forward(self, features):
        """(boxes in input pixels, objectness logits, class logits, cell centres, strides), all in float32."""
        boxes, obj, cls, centres, strides = [], [], [], [], []
        for k, x in enumerate(features):
            x = self.stems[k](x)
            reg_feat = self.reg_convs[k](x)
            reg, ob = self.reg_preds[k](reg_feat).float(), self.obj_preds[k](reg_feat).float()
            cl = self.cls_preds[k](self.cls_convs[k](x)).float()
            h, w, s = int(x.shape[2]), int(x.shape[3]), self.strides[k]
            yv, xv = torch.meshgrid(torch.arange(h, device=x.device), torch.arange(w, device=x.device), indexing="ij")
            grid = torch.stack((xv, yv), 2).view(1, -1, 2).float()
            reg = reg.flatten(2).permute(0, 2, 1)
            boxes.append(torch.cat(((reg[..., :2] + grid) * s, torch.exp(reg[..., 2:]) * s), 2))
            obj.append(ob.flatten(2).permute(0, 2, 1))
            cls.append(cl.flatten(2).permute(0, 2, 1))
            centres.append((grid[0] + 0.5) * s)
            strides.append(torch.full((h * w,), float(s), device=x.device))
        return torch.cat(boxes, 1), torch.cat(obj, 1), torch.cat(cls, 1), torch.cat(centres), torch.cat(strides)

    def loss(self, outputs, labels):
        """`labels`: for each photo, (class ids, boxes as cx, cy, w, h in input pixels)."""
        boxes, obj, cls, centres, strides = outputs
        if not all(torch.isfinite(t).all() for t in (boxes, obj, cls)):
            # Assignment would crash on some of these and ignore others. The training loop skips and counts this step.
            return boxes.new_tensor(float("nan"))
        num_fg, fg_masks, cls_targets, reg_targets = 0, [], [], []
        for i, (classes, gt) in enumerate(labels):
            if len(classes) == 0:
                fg_masks.append(torch.zeros(boxes.shape[1], dtype=torch.bool, device=boxes.device))
                continue
            fg, matched, ious = self.assign(boxes[i], obj[i], cls[i], centres, strides, classes, gt)
            num_fg += int(fg.sum())
            fg_masks.append(fg)
            cls_targets.append(F.one_hot(classes[matched], self.num_classes) * ious[:, None])
            reg_targets.append(gt[matched])
        fg = torch.stack(fg_masks)
        loss = F.binary_cross_entropy_with_logits(obj[..., 0], fg.float(), reduction="sum")
        if num_fg:
            pred, target = boxes[fg], torch.cat(reg_targets)
            tl = torch.max(pred[:, :2] - pred[:, 2:] / 2, target[:, :2] - target[:, 2:] / 2)
            br = torch.min(pred[:, :2] + pred[:, 2:] / 2, target[:, :2] + target[:, 2:] / 2)
            inter = (br - tl).clamp(min=0).prod(1)
            iou = inter / (pred[:, 2:].prod(1) + target[:, 2:].prod(1) - inter + 1e-16)
            loss = loss + 5.0 * (1 - iou ** 2).sum()
            loss = loss + F.binary_cross_entropy_with_logits(cls[fg], torch.cat(cls_targets), reduction="sum")
        return loss / max(num_fg, 1)

    @torch.no_grad()
    def assign(self, boxes, obj, cls, centres, strides, classes, gt):
        """SimOTA: which cells answer for which insect. Returns (cell mask, insect of each cell, its IoU)."""
        delta = (centres[None] - gt[:, None, :2]).abs()
        in_boxes = (delta < gt[:, None, 2:] / 2).all(2)
        in_centres = (delta < 2.5 * strides[None, :, None]).all(2)
        candidate = (in_boxes | in_centres).any(0)
        both = (in_boxes & in_centres)[:, candidate]
        ious = pairwise_iou(gt, boxes[candidate])
        score = (cls[candidate].sigmoid() * obj[candidate].sigmoid()).sqrt()
        wanted = F.one_hot(classes, self.num_classes).float()
        n = len(classes)
        cost = F.binary_cross_entropy(score[None].expand(n, -1, -1), wanted[:, None].expand(-1, score.shape[0], -1),
                                      reduction="none").sum(-1)
        cost = cost - 3.0 * torch.log(ious + 1e-8) + 100000.0 * (~both)
        match = torch.zeros_like(cost, dtype=torch.bool)
        top = torch.topk(ious, min(10, ious.shape[1]), dim=1).values
        for g, k in enumerate(top.sum(1).int().clamp(min=1).tolist()):
            match[g, torch.topk(cost[g], k, largest=False).indices] = True
        shared = match.sum(0) > 1  # a cell answers for one insect only: the cheapest
        if shared.any():
            best = cost[:, shared].argmin(0)
            match[:, shared] = False
            match[best, shared.nonzero()[:, 0]] = True
        used = match.any(0)
        matched = match[:, used].float().argmax(0)
        fg = candidate.clone()
        fg[candidate] = used
        return fg, matched, ious[matched, used.nonzero()[:, 0]]


class _Nms(torch.autograd.Function):
    """Greedy duplicate removal; the ONNX file uses the standard NonMaxSuppression operator instead.

    boxes: (N, 4) corners. scores: (species, N), 0 where a box is not of that species. Returns the kept box indices.
    """

    @staticmethod
    def forward(ctx, boxes, scores):
        x0, y0, x1, y1 = boxes.detach().float().cpu().unbind(1)
        area, kept = (x1 - x0) * (y1 - y0), []
        for s in scores.detach().float().cpu():
            order = torch.argsort(s, descending=True, stable=True)
            order = order[s[order] > 0]
            while len(order):
                i, order = order[0], order[1:]
                kept.append(i)
                inter = ((torch.minimum(x1[i], x1[order]) - torch.maximum(x0[i], x0[order])).clamp(min=0)
                         * (torch.minimum(y1[i], y1[order]) - torch.maximum(y0[i], y0[order])).clamp(min=0))
                order = order[~(inter > NMS_IOU * (area[i] + area[order] - inter))]
        return torch.stack(kept).to(boxes.device) if kept else torch.zeros(0, dtype=torch.long, device=boxes.device)

    @staticmethod
    def symbolic(g, boxes, scores):
        def const(value, dtype):
            return g.op("Constant", value_t=torch.tensor(value, dtype=dtype))

        batch = const([0], torch.long)
        found = g.op("NonMaxSuppression", g.op("Unsqueeze", boxes, batch), g.op("Unsqueeze", scores, batch),
                     const([CANDIDATES], torch.long), const([NMS_IOU], torch.float), const([0.0], torch.float))
        return g.op("Gather", found, const(2, torch.long), axis_i=1)


class YoloxDetector(nn.Module):
    def __init__(self, depth, width):
        super().__init__()
        self.neck = Neck(depth, width)  # only the parameters of neck.backbone train at the backbone rate
        self.head = Head(len(CLASS_NAMES), width)

    def forward(self, pixel_values, labels=None):
        size = int(pixel_values.shape[-1])
        outputs = self.head(self.neck(pixel_values[:, [2, 1, 0]] * 255.0))  # YOLOX reads BGR, 0 to 255
        if labels is not None:
            targets = [(t["class_labels"], t["boxes"].float() * size) for t in labels]
            with torch.autocast(device_type=pixel_values.device.type, enabled=False):
                return SimpleNamespace(loss=self.head.loss(outputs, targets))
        logits, boxes = self.select(*outputs[:3])
        return SimpleNamespace(logits=logits[None], pred_boxes=boxes[None] / size)

    @staticmethod
    def select(boxes, obj, cls):
        """One photo's best 300 boxes after duplicate removal, filled up with empty ones that score about 0."""
        if not torch.jit.is_tracing() and boxes.shape[0] != 1:
            raise ValueError("evaluation takes one photo at a time")
        boxes, scores = boxes[0], obj[0].sigmoid() * cls[0].sigmoid()
        if not torch.jit.is_tracing() and not (torch.isfinite(boxes).all() and torch.isfinite(scores).all()):
            # Duplicate removal would drop these boxes, and a broken network would look like a photo without insects.
            raise FloatingPointError("the network gave scores or boxes that are not finite numbers")
        best, label = scores.max(1)
        _, order = torch.topk(best, min(CANDIDATES, int(best.shape[0])))
        boxes, scores, best, label = boxes[order], scores[order], best[order], label[order]
        species = torch.tensor(SPECIES, device=boxes.device)[label]
        by_species = torch.stack([best * (species == s) for s in range(max(SPECIES) + 1)])
        corners = torch.cat((boxes[:, :2] - boxes[:, 2:] / 2, boxes[:, :2] + boxes[:, 2:] / 2), 1)
        keep = _Nms.apply(corners, by_species)
        boxes = torch.cat((boxes[keep], boxes.new_zeros(MAX_DETECTIONS, 4)))
        scores = torch.cat((scores[keep], scores.new_zeros(MAX_DETECTIONS, scores.shape[1])))
        _, top = torch.topk(scores.max(1).values, MAX_DETECTIONS)
        p = scores[top].clamp(MIN_SCORE, 1 - MIN_SCORE)
        return torch.log(p) - torch.log1p(-p), boxes[top]


def coco_weights(folder: Path | None = None) -> dict:
    """The authors' COCO checkpoint, downloaded once and checked by size, MD5 and SHA-256."""
    import hashlib

    path = Path(folder or os.environ.get("RPD_WEIGHTS") or tempfile.gettempdir()) / "yolox_l.pth"
    if not (path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == WEIGHTS_SHA256):
        download(WEIGHTS_URL, path, WEIGHTS_BYTES, WEIGHTS_MD5, WEIGHTS_SHA256)
    return torch.load(path, map_location="cpu", weights_only=True)["model"]


def load_coco(model: YoloxDetector, state: dict) -> list[str]:
    """Copy every COCO weight except the class scores (80 classes there, 4 here). Returns the names left as new."""
    renamed = {("neck." + k.removeprefix("backbone.") if k.startswith("backbone.") else k): v for k, v in state.items()}
    renamed = {k: v for k, v in renamed.items() if not k.startswith("head.cls_preds.")}
    result = model.load_state_dict(renamed, strict=False)
    if result.unexpected_keys or any(not k.startswith("head.cls_preds.") for k in result.missing_keys):
        raise ValueError(f"the checkpoint does not fit: missing {result.missing_keys}, "
                         f"unexpected {result.unexpected_keys}")
    return result.missing_keys


def new_model(base_model: str = BASE_MODEL) -> YoloxDetector:
    return YoloxDetector(*SIZES[base_model])


def check_revision(base_model: str, revision: str) -> None:
    if base_model == BASE_MODEL and revision != REVISION:
        raise ValueError(f"{BASE_MODEL} is pinned to {REVISION}, not {revision}")


def build_model(cfg) -> YoloxDetector:
    """The counterpart of `train.build_model`: the COCO model with new class scores."""
    check_revision(cfg.base_model, cfg.revision)
    model = new_model(cfg.base_model)
    if cfg.base_model == BASE_MODEL:
        load_coco(model, coco_weights())
    return model


def load_trained(checkpoint: Path, base_model: str, revision: str) -> tuple[YoloxDetector, dict]:
    """The counterpart of `export_onnx.load_trained`: the architecture with best.pt, no COCO weights."""
    from rice_pest_detector.train import load_best

    check_revision(base_model, revision)
    model = new_model(base_model)
    state, meta = load_best(checkpoint)
    model.load_state_dict(state)
    return model.eval(), meta
