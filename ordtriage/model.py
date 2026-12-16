"""Module 2b: shared-encoder, two-head model (torch).
  severity head : CORN ordinal (K-1 logits)  or plain softmax (--no-ordinal ablation)
  component head: softmax over the train-fitted component vocabulary
  task weighting: homoscedastic uncertainty (Kendall et al. 2018) or fixed
NOTE: torch is imported lazily so the rest of the package works without it."""
from __future__ import annotations


def _torch():
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    return torch, nn, F


def corn_loss(logits, y, num_classes: int, sample_w=None):
    torch, _, F = _torch()
    ks = torch.arange(num_classes - 1, device=logits.device)
    mask = (y[:, None] >= ks[None, :]).float()
    target = (y[:, None] > ks[None, :]).float()
    bce = F.binary_cross_entropy_with_logits(logits, target, reduction="none")
    if sample_w is not None:
        bce = bce * sample_w[:, None]
    per_task = (bce * mask).sum(0) / mask.sum(0).clamp(min=1.0)
    return per_task.mean()


def corn_decode_torch(logits):
    torch, _, _ = _torch()
    return (torch.cumprod(torch.sigmoid(logits), dim=1) > 0.5).sum(1)


def build_model(encoder_name: str | None, num_comp: int, num_sev: int = 3, ordinal: bool = True,
                tasks=("severity", "component"), dropout: float = 0.1, encoder=None, hidden: int | None = None,
                uncertainty_weighting: bool = True):
    torch, nn, _ = _torch()

    class MultiTaskTriage(nn.Module):
        def __init__(self):
            super().__init__()
            if encoder is not None:
                self.encoder, h = encoder, hidden
            else:
                from transformers import AutoModel
                self.encoder = AutoModel.from_pretrained(encoder_name)
                h = self.encoder.config.hidden_size
            self.tasks, self.ordinal, self.num_sev = tuple(tasks), ordinal, num_sev
            self.drop = nn.Dropout(dropout)
            if "severity" in self.tasks:
                self.sev_head = nn.Linear(h, num_sev - 1 if ordinal else num_sev)
            if "component" in self.tasks:
                self.comp_head = nn.Linear(h, num_comp)
            self.log_vars = nn.Parameter(torch.zeros(len(self.tasks)), requires_grad=uncertainty_weighting)

        def forward(self, input_ids, attention_mask):
            out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
            hs = out[0] if not hasattr(out, "last_hidden_state") else out.last_hidden_state
            m = attention_mask.unsqueeze(-1).float()
            pooled = self.drop((hs * m).sum(1) / m.sum(1).clamp(min=1.0))      # masked mean pooling
            res = {}
            if "severity" in self.tasks:
                res["severity"] = self.sev_head(pooled)
            if "component" in self.tasks:
                res["component"] = self.comp_head(pooled)
            return res

        def combine(self, losses: dict):
            total = 0.0
            for i, t in enumerate(self.tasks):
                s = self.log_vars[i]
                total = total + torch.exp(-s) * losses[t] + s    # Kendall et al.; s frozen at 0 => plain sum
            return total

    return MultiTaskTriage()
