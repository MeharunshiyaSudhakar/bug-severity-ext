"""Synthetic bug-report generator for smoke tests (NOT for any reported result)."""
from __future__ import annotations
import numpy as np
import pandas as pd

_COMP_WORDS = {
    "ui": ["button", "dialog", "menu", "render", "layout", "widget"],
    "core": ["compiler", "runtime", "classpath", "builder", "resolver", "index"],
    "debug": ["breakpoint", "stepping", "variable", "stack", "launch", "attach"],
    "text": ["editor", "cursor", "syntax", "highlight", "format", "indent"],
    "build": ["maven", "ant", "script", "artifact", "workspace", "refresh"],
    "doc": ["javadoc", "tutorial", "readme", "typo", "wording", "help"],
}
_SEV_WORDS = {
    2: ["crash", "exception", "deadlock", "corrupt", "data", "loss", "npe"],
    1: ["wrong", "incorrect", "unexpected", "fails", "regression", "slow"],
    0: ["typo", "cosmetic", "minor", "alignment", "spelling", "tooltip"],
}
_FILLER = ["when", "i", "open", "the", "project", "and", "then", "click", "it", "shows",
           "after", "update", "with", "version", "on", "linux", "windows", "again"]


def make_synthetic(n: int = 3000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    comps = list(_COMP_WORDS)
    projects = ["alpha", "beta", "gamma", "delta"]
    rows = []
    start = pd.Timestamp("2015-01-01")
    for i in range(n):
        comp = rng.choice(comps, p=[.25, .25, .15, .15, .1, .1])
        sev_cls = rng.choice([0, 1, 2], p=[.15, .6, .25])
        words = list(rng.choice(_COMP_WORDS[comp], 3)) + list(rng.choice(_SEV_WORDS[sev_cls], 2))
        if rng.random() < 0.15:  # label noise
            words += list(rng.choice(_SEV_WORDS[int(rng.integers(0, 3))], 2))
        words += list(rng.choice(_FILLER, 12))
        rng.shuffle(words)
        raw = {0: rng.choice(["minor", "trivial"]), 1: "normal",
               2: rng.choice(["major", "critical", "blocker"])}[sev_cls]
        if rng.random() < 0.05:
            raw = "enhancement"
        rows.append({
            "report_id": f"R{i}",
            "title": " ".join(words[:6]),
            "description": " ".join(words[6:]) + f" see https://bugs.example.org/{i} id {rng.integers(10**5, 10**6)}",
            "severity": raw,
            "component": comp,
            "product": rng.choice(projects),
            "created_at": start + pd.Timedelta(days=int(i * 2000 / n)),
        })
    df = pd.DataFrame(rows)
    dup = df.sample(frac=0.05, random_state=seed).copy()      # exact duplicate texts
    dup["report_id"] = dup["report_id"] + "_dup"
    dup["created_at"] = dup["created_at"] + pd.Timedelta(days=400)
    return pd.concat([df, dup], ignore_index=True)
