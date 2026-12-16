"""RQ-E3a: zero-shot and few-shot (retrieved examples) small LLMs vs the calibrated ordinal SVM (oUc).

  python scripts/llm_eval.py --data data/bugsrepo_bmo.csv --models Qwen/Qwen2.5-1.5B-Instruct Qwen/Qwen2.5-3B-Instruct \
      --n-test 2000 --n-val 1000 --out results/llm_bugsrepo

Same sample and split as the paper (dedup, temporal 70/10/20). A fixed random sample of test reports (seed 0) and of
validation reports is scored; oUc is trained on the full training split and predicts the same rows. Each LLM setting is
reported raw (argmax) and calibrated (per-class bias tuned on the validation sample). Paired bootstrap vs oUc, Holm.
Writes summary.json and predictions.npz."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ordtriage import data as D, linear as L, metrics as M, ordinal as O
from ext import llm as E


def holm(ps):
    o = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, (m - r) * ps[i])); adj[i] = run
    return adj.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--models", nargs="+", default=["Qwen/Qwen2.5-1.5B-Instruct"])
    ap.add_argument("--n-test", type=int, default=2000); ap.add_argument("--n-val", type=int, default=1000)
    ap.add_argument("--k", type=int, default=4); ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--settings", nargs="+", default=["zero", "few"])
    ap.add_argument("--n-boot", type=int, default=1000); ap.add_argument("--device", default="cuda")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    log = lambda *x: print(*x, flush=True)
    df, rep = D.prepare(D.load_table(a.data))
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    D.assert_no_leakage(tr, va, te, mode="temporal")
    rng = np.random.default_rng(0)
    ti = np.sort(rng.choice(len(te), size=min(a.n_test, len(te)), replace=False))
    vi = np.sort(rng.choice(len(va), size=min(a.n_val, len(va)), replace=False))
    te_s, va_s = te.iloc[ti].reset_index(drop=True), va.iloc[vi].reset_index(drop=True)
    y, yv = te_s["severity"].to_numpy(), va_s["severity"].to_numpy()
    log(f"train {len(tr):,} | validation sample {len(va_s):,} | test sample {len(te_s):,} "
        f"(test mix {np.bincount(y, minlength=3).tolist()})")

    # oUc baseline on the same rows (C tuned on the full validation split, as in the paper)
    vec = L.word_tfidf()
    Xtr = vec.fit_transform(tr["text"])
    preds, info = L.fit_predict_tuned(Xtr, tr["severity"].to_numpy(), vec.transform(va["text"]),
                                      va["severity"].to_numpy(), vec.transform(te_s["text"]))
    P = {"oUc": preds["ordinal-unbal-cal"], "nUr": preds["nominal-unbal-raw"]}
    runtime = {}

    # few-shot examples: retrieved from the training split only
    ex_te = ex_va = None
    if "few" in a.settings:
        ytr, ttr = tr["severity"].to_numpy(), tr["text"].tolist()
        ex_te = E.retrieve_examples(vec, Xtr, ytr, ttr, te_s["text"].tolist(), a.k)
        ex_va = E.retrieve_examples(vec, Xtr, ytr, ttr, va_s["text"].tolist(), a.k)

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    for name in a.models:
        short = name.split("/")[-1]
        log(f"loading {name}")
        tok = AutoTokenizer.from_pretrained(name)
        model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=torch.float16 if a.device == "cuda" else torch.float32)
        model.to(a.device).eval()
        for setting in a.settings:
            t0 = time.time()
            if setting == "zero":
                pt = [E.build_inputs(tok, t) for t in te_s["text"]]
                pv = [E.build_inputs(tok, t) for t in va_s["text"]]
                bs = a.batch
            else:
                pt = [E.build_inputs(tok, t, ex) for t, ex in zip(te_s["text"], ex_te)]
                pv = [E.build_inputs(tok, t, ex) for t, ex in zip(va_s["text"], ex_va)]
                bs = max(1, a.batch // 2)
            log(f"{short} {setting}: scoring {len(pv)} validation and {len(pt)} test prompts")
            lv = E.score(model, tok, pv, bs, device=a.device, log=log)
            lt = E.score(model, tok, pt, bs, device=a.device, log=log)
            P[f"{short}-{setting}-raw"] = lt.argmax(1)
            b = O.tune_class_bias(np.exp(lv), yv)
            P[f"{short}-{setting}-cal"] = O.apply_class_bias(np.exp(lt), b)
            np.save(out / f"logprobs_{short}_{setting}_test.npy", lt); np.save(out / f"logprobs_{short}_{setting}_val.npy", lv)
            runtime[f"{short}-{setting}"] = round(time.time() - t0, 1)
            m = M.fast_metrics(y, P[f"{short}-{setting}-cal"])
            log(f"  {short}-{setting}: raw macro-F1 {M.fast_metrics(y, P[f'{short}-{setting}-raw'])['macro_f1']:.4f}, "
                f"calibrated {m['macro_f1']:.4f}  ({runtime[f'{short}-{setting}']} s)")
        del model; torch.cuda.empty_cache() if a.device == "cuda" else None

    res = {n: M.fast_metrics(y, p) for n, p in P.items()}
    paired, ps = {}, []
    for n in P:
        if n in ("oUc",):
            continue
        d = M.fast_paired_diff(y, P[n], P["oUc"], a.n_boot)
        paired[f"{n} vs oUc"] = d; ps.append(d["macro_f1"]["p"])
    for (k, v), h in zip(paired.items(), holm(ps)):
        v["macro_f1"]["p_holm"] = h
    summary = {"data_report": rep, "n_test_sample": int(len(y)), "n_val_sample": int(len(yv)),
               "test_mix": np.bincount(y, minlength=3).tolist(), "k_examples": a.k, "models": a.models,
               "runtime_seconds": runtime, "metrics": res, "paired_vs_oUc": paired, "oUc_C": info["ordinal-unbal-cal"]["C"]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    np.savez_compressed(out / "predictions.npz", y=y, test_index=ti, **{k.replace("-", "_").replace(".", "_"): v for k, v in P.items()})
    for n, m in res.items():
        log(f"{n:32s} macro-F1 {m['macro_f1']:.4f}  QWK {m['qwk']:.4f}  MAE {m['mae']:.4f}")


if __name__ == "__main__":
    main()
