"""Small open LLMs as severity predictors, under the same leak-free protocol as the linear models.

Prompting (zero-shot / few-shot): the model reads the report and the three-level definitions and we read the next-token
logits of the three answer words, so every report gets a probability for low, medium and high in one forward pass (no
free-text parsing). Few-shot examples come from the TRAINING split only: the k most similar training reports by TF-IDF
cosine (retrieval), balanced to at least one example per level when possible.
Calibration: like oUc, a per-class bias on the log-probabilities is tuned on validation reports (macro-F1), never on test.
"""
from __future__ import annotations
import numpy as np

LEVELS = ["low", "medium", "high"]
DEFINITIONS = (
    "Severity levels:\n"
    "- high: crash, hang, data loss, security problem, or a major feature broken with no workaround\n"
    "- medium: a feature does not work correctly, but there is a workaround or the impact is limited\n"
    "- low: cosmetic, typo, minor annoyance, or a small usability issue\n")
SYSTEM = "You are a software triage engineer. You read bug reports and assign their severity."


def clip(text: str, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n] + " ..."


def user_prompt(report: str, examples=(), max_chars: int = 1500, ex_chars: int = 400) -> str:
    parts = [DEFINITIONS]
    if examples:
        parts.append("Examples of past reports and the severity triagers gave them:\n")
        for t, y in examples:
            parts.append(f"Report: {clip(t, ex_chars)}\nSeverity: {LEVELS[int(y)]}\n")
    parts.append(f"Now the new report.\nReport: {clip(report, max_chars)}\n"
                 "Answer with exactly one word: low, medium or high.")
    return "\n".join(parts)


def build_inputs(tok, report: str, examples=()) -> str:
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user_prompt(report, examples)}]
    return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True) + "Severity:"


def answer_token_ids(tok) -> list[int]:
    """First token id of ' low', ' medium', ' high' (the answer follows 'Severity:')."""
    ids = []
    for w in LEVELS:
        t = tok.encode(" " + w, add_special_tokens=False)
        ids.append(t[0])
    if len(set(ids)) != 3:
        raise ValueError(f"answer words share a first token: {ids}")
    return ids


def score(model, tok, prompts: list[str], batch_size: int = 8, max_length: int = 3072, device="cuda", log=None):
    """Log-probabilities (renormalised over the three answers) for each prompt: array (n, 3)."""
    import torch
    ids = answer_token_ids(tok)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    out = np.zeros((len(prompts), 3), dtype=np.float32)
    order = np.argsort([len(p) for p in prompts])          # similar lengths together: less padding
    for s in range(0, len(prompts), batch_size):
        idx = order[s:s + batch_size]
        enc = tok([prompts[i] for i in idx], return_tensors="pt", padding=True, truncation=True,
                  max_length=max_length).to(device)
        with torch.no_grad():
            logits = model(**enc).logits[:, -1, :]
        lp = torch.log_softmax(logits[:, ids].float(), dim=-1).cpu().numpy()
        out[idx] = lp
        if log and (s // batch_size) % 50 == 0:
            log(f"  scored {min(s + batch_size, len(prompts))}/{len(prompts)}")
    return out


def retrieve_examples(vec, X_train, y_train, texts_train, queries, k: int = 4):
    """For each query: k most similar training reports (cosine on TF-IDF), at least one per level if available
    among the 50 nearest."""
    Q = vec.transform(queries)
    sims = (Q @ X_train.T).tocsr()
    res = []
    for r in range(Q.shape[0]):
        row = sims.getrow(r)
        if row.nnz == 0:
            res.append([]); continue
        top = row.indices[np.argsort(row.data)[::-1][:50]]
        chosen, seen = [], set()
        for lvl in (2, 1, 0):                                  # one per level first (most similar of each)
            c = [i for i in top if y_train[i] == lvl]
            if c:
                chosen.append(c[0]); seen.add(c[0])
        for i in top:
            if len(chosen) >= k:
                break
            if i not in seen:
                chosen.append(i); seen.add(i)
        chosen = sorted(chosen[:k], key=lambda i: -row[0, i])[::-1]   # most similar last (closest to the query)
        res.append([(texts_train[i], int(y_train[i])) for i in chosen])
    return res
