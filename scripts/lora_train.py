"""RQ-E3b: fine-tune a small LLM with LoRA as a 3-class severity classifier, same split and statistics.

  python scripts/lora_train.py --data data/bugsrepo_bmo.csv --model Qwen/Qwen2.5-0.5B --out results/lora_bugsrepo \
      --max-train 30000 --epochs 1

Training uses the most recent --max-train reports of the training split (the split's own time order; no test data).
The epoch checkpoint with the best validation macro-F1 is kept; a per-class bias is tuned on validation (as for oUc and
the prompted LLMs). Predicts the FULL test split and the same fixed test sample as scripts/llm_eval.py (seed 0), and
reports paired bootstrap against oUc on both. Writes summary.json, predictions.npz and the adapter weights."""
from __future__ import annotations
import argparse, json, math, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ordtriage import data as D, linear as L, metrics as M, ordinal as O


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen2.5-0.5B"); ap.add_argument("--max-train", type=int, default=30000)
    ap.add_argument("--epochs", type=int, default=2); ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--batch", type=int, default=16); ap.add_argument("--grad-accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-4); ap.add_argument("--r", type=int, default=16)
    ap.add_argument("--n-test", type=int, default=2000); ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--device", default="cuda"); ap.add_argument("--max-minutes", type=float, default=300)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    log = lambda *x: print(*x, flush=True)
    import torch
    from torch.utils.data import DataLoader
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup
    from peft import LoraConfig, get_peft_model
    torch.manual_seed(0)

    df, rep = D.prepare(D.load_table(a.data))
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    D.assert_no_leakage(tr, va, te, mode="temporal")
    trn = tr.sort_values("time", kind="stable").tail(a.max_train)
    rng = np.random.default_rng(0)
    ti = np.sort(rng.choice(len(te), size=min(a.n_test, len(te)), replace=False))   # same sample as llm_eval.py

    tok = AutoTokenizer.from_pretrained(a.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    tok.padding_side = "right"
    dtype = torch.float32
    model = AutoModelForSequenceClassification.from_pretrained(a.model, num_labels=3, torch_dtype=dtype)
    model.config.pad_token_id = tok.pad_token_id
    cfg = LoraConfig(r=a.r, lora_alpha=2 * a.r, lora_dropout=0.05, task_type="SEQ_CLS",
                     target_modules=["q_proj", "k_proj", "v_proj", "o_proj"])
    model = get_peft_model(model, cfg).to(a.device)
    n_tr = sum(p.numel() for p in model.parameters() if p.requires_grad)
    log(f"train {len(trn):,} (of {len(tr):,}) | val {len(va):,} | test {len(te):,}; trainable parameters {n_tr:,}")

    def enc(texts):
        return tok(list(texts), truncation=True, max_length=a.max_len, padding=True, return_tensors="pt")

    def predict(texts, bs=64):
        model.eval(); outp = []
        order = np.argsort([len(t) for t in texts]); texts = np.asarray(texts, dtype=object)
        res = np.zeros((len(texts), 3), dtype=np.float32)
        with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.float16, enabled=a.device == "cuda"):
            for s in range(0, len(texts), bs):
                idx = order[s:s + bs]
                b = enc(texts[idx]).to(a.device)
                res[idx] = torch.softmax(model(**b).logits.float(), -1).cpu().numpy()
        model.train()
        return res

    ytr = trn["severity"].to_numpy()
    cw = torch.tensor(len(ytr) / (3 * np.maximum(np.bincount(ytr, minlength=3), 1)), dtype=torch.float32, device=a.device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=cw)
    texts, labels = trn["text"].tolist(), ytr
    idx = np.arange(len(texts))
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
    steps = a.epochs * math.ceil(len(texts) / (a.batch * a.grad_accum))
    sch = get_linear_schedule_with_warmup(opt, int(0.05 * steps), steps)
    scaler = torch.cuda.amp.GradScaler(enabled=a.device == "cuda")
    best = (-1, None, None); t0 = time.time(); model.train()
    for ep in range(a.epochs):
        rng.shuffle(idx); step = 0
        for s in range(0, len(idx), a.batch):
            bi = idx[s:s + a.batch]
            b = enc([texts[i] for i in bi]).to(a.device)
            with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=a.device == "cuda"):
                loss = loss_fn(model(**b).logits.float(), torch.tensor(labels[bi], device=a.device)) / a.grad_accum
            scaler.scale(loss).backward(); step += 1
            if step % a.grad_accum == 0:
                scaler.step(opt); scaler.update(); opt.zero_grad(); sch.step()
            if step % 200 == 0:
                log(f"epoch {ep} step {step} loss {loss.item() * a.grad_accum:.4f} {time.time() - t0:.0f}s")
            if time.time() - t0 > a.max_minutes * 60:
                log("time budget reached"); break
        pv = predict(va["text"].tolist())
        f = M.fast_metrics(va["severity"].to_numpy(), pv.argmax(1))["macro_f1"]
        log(f"epoch {ep}: validation macro-F1 {f:.4f} ({time.time() - t0:.0f}s)")
        if f > best[0]:
            best = (f, ep, pv)
            model.save_pretrained(out / "adapter")
        if time.time() - t0 > a.max_minutes * 60:
            break
    if best[1] != ep:                                       # reload the best epoch's adapter
        from peft import PeftModel
        base = AutoModelForSequenceClassification.from_pretrained(a.model, num_labels=3, torch_dtype=dtype)
        base.config.pad_token_id = tok.pad_token_id
        model = PeftModel.from_pretrained(base, out / "adapter").to(a.device)
    pv = best[2]
    bias = O.tune_class_bias(pv, va["severity"].to_numpy())
    pt = predict(te["text"].tolist())
    yt = te["severity"].to_numpy()
    P = {"lora-raw": pt.argmax(1), "lora-cal": O.apply_class_bias(pt, bias)}

    vec = L.word_tfidf()
    Xtr = vec.fit_transform(tr["text"])
    preds, info = L.fit_predict_tuned(Xtr, tr["severity"].to_numpy(), vec.transform(va["text"]),
                                      va["severity"].to_numpy(), vec.transform(te["text"]))
    P["oUc"] = preds["ordinal-unbal-cal"]; P["nUr"] = preds["nominal-unbal-raw"]
    full = {n: M.fast_metrics(yt, p) for n, p in P.items()}
    samp = {n: M.fast_metrics(yt[ti], p[ti]) for n, p in P.items()}
    paired = {f"{n} vs oUc": {"full_test": M.fast_paired_diff(yt, P[n], P["oUc"], a.n_boot),
                              "sample": M.fast_paired_diff(yt[ti], P[n][ti], P["oUc"][ti], a.n_boot)}
              for n in ("lora-raw", "lora-cal")}
    summary = {"model": a.model, "lora_r": a.r, "max_train": a.max_train, "epochs_run": ep + 1, "best_epoch": best[1],
               "val_macro_f1_best": best[0], "train_seconds": round(time.time() - t0, 1), "n_test": int(len(yt)),
               "n_test_sample": int(len(ti)), "metrics_full_test": full, "metrics_sample": samp, "paired_vs_oUc": paired,
               "trainable_parameters": int(n_tr), "class_bias": bias.tolist()}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    np.savez_compressed(out / "predictions.npz", y=yt, sample_index=ti, test_probs=pt, **{k.replace("-", "_"): v for k, v in P.items()})
    for n in P:
        log(f"{n:10s} full macro-F1 {full[n]['macro_f1']:.4f} | sample {samp[n]['macro_f1']:.4f}")


if __name__ == "__main__":
    main()
