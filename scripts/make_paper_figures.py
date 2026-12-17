"""Redraw the data figures of the IEEE Access paper from the results files (no network, no training).

  python scripts/make_paper_figures.py [--out paper/ieee_access/figs]

Reads results/labels_*, results/drift_*, results/llm_bugsrepo, results/lora_bugsrepo, results/system_case and
results/paper_ieee/rq1_filed_unfiled.json, and writes:
  fig_rq1_where_text_helps.png  RQ1: reporter's level vs text model, MSR 2013 and BugsRepo filed / not filed
  fig_rq2_drift.png             RQ2: quarterly Macro-F1 of four update strategies, label mix and OOV rate
  fig_rq3_llm.png               RQ3: Macro-F1 difference from oUc for prompted and LoRA-tuned Qwen2.5 models
  fig_rq4_monitor.png           RQ4: drift monitor during the 5,000-report replay
The diagrams (Figs. 1 and 2) are Graphviz files in paper/ieee_access/diagrams; rq1_filed_unfiled.json comes from
results/labels_bugsrepo/test_predictions.npz (see scripts/rq1_filed_unfiled.py)."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
EXT = "png"
plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "xtick.labelsize": 7, "ytick.labelsize": 7,
                     "legend.fontsize": 7, "legend.frameon": False, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "normal", "axes.titlelocation": "left", "xtick.direction": "out",
                     "ytick.direction": "out", "savefig.dpi": 400, "savefig.bbox": "tight", "pdf.fonttype": 42})


def letter(ax, s, dx=-0.17, dy=1.02):
    ax.text(dx, dy, s, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="left")


def fig_rq1(out):
    lm = json.load(open(R / "labels_msr2013/summary.json"))["test_metrics"]
    fu = json.load(open(R / "paper_ieee/rq1_filed_unfiled.json"))
    vals = {"msr": [lm[k]["macro_f1"] for k in ("reporter", "text_oUc", "text+reporter")],
            "filed": [fu["filed"]["metrics"][k]["macro_f1"] for k in ("reporter", "text_oUc", "text_plus_reporter")],
            "unfiled": [fu["unfiled"]["metrics"][k]["macro_f1"] for k in ("reporter", "text_oUc", "text_plus_reporter")]}
    cols = ["#56708a", "#1f5fa8", "#476b48"]
    panels = [("MSR 2013: reporter wins", "msr", "n = 42,023 test reports"),
              ("BugsRepo, filed: reporter wins", "filed", f"n = {fu['filed']['n']:,} test reports"),
              ("BugsRepo, unfiled: text best", "unfiled", f"n = {fu['unfiled']['n']:,}; reporter's level = medium")]
    fig, axes = plt.subplots(1, 3, figsize=(7.1, 2.4), sharey=True)
    for i, (ax, (title, key, note)) in enumerate(zip(axes, panels)):
        ax.bar(range(3), vals[key], color=cols, width=0.62, edgecolor=["none", "#123a66", "none"], linewidth=0.8)
        ax.set_xticks(range(3)); ax.set_xticklabels(["Reporter's\nlevel", "Text\nmodel", "Text +\nreporter"])
        ax.set_ylim(0, 1.13); ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0]); ax.set_title(title)
        ax.text(0.04, 1.0, note, transform=ax.transAxes, ha="left", va="top", fontsize=7, color="#6B6B6B")
        letter(ax, "abc"[i], dx=-0.22 if i == 0 else -0.08)
    axes[0].set_ylabel("Macro-F1 (final severity)")
    fig.tight_layout(w_pad=0.8); fig.savefig(out / f"fig_rq1_where_text_helps.{EXT}"); plt.close(fig)


def fig_rq2(out):
    strat = ["static", "recal", "expanding", "sliding"]
    names = {"static": "Static (never retrained)", "recal": "Recalibrated thresholds", "expanding": "Retrained, all history",
             "sliding": "Retrained, recent window"}
    sc = dict(zip(strat, ["#8a8a8a", "#c08a2e", "#1f5fa8", "#5aa36b"])); mk = dict(zip(strat, ["o", "s", "D", "^"]))
    titles = {"msr2013": "MSR 2013: retraining beats a static model", "bugsrepo": "BugsRepo: retraining beats a static model"}
    fig, axes = plt.subplots(2, 2, figsize=(7.1, 4.3), sharex="col", gridspec_kw=dict(height_ratios=[1.6, 1]))
    for j, ds in enumerate(["msr2013", "bugsrepo"]):
        d = pd.read_csv(R / f"drift_{ds}/windows.csv"); d["start"] = pd.to_datetime(d.start)
        full = pd.date_range(d.start.min(), d.start.max(), freq="QS")
        ax = axes[0, j]
        for s in strat:
            q = d[d.strategy == s].set_index("start").reindex(full)
            ax.plot(q.index + pd.Timedelta(days=45), q.macro_f1, color=sc[s], marker=mk[s], ms=3.5,
                    lw=1.6 if s == "expanding" else 1.1, zorder=3 if s == "expanding" else 2, label=names[s])
        ax.set_title(titles[ds]); letter(ax, "ab"[j])
        q = d[d.strategy == "static"].set_index("start").reindex(full)
        ax2 = axes[1, j]
        ax2.plot(q.index + pd.Timedelta(days=45), q.share_high, color="#7a3e9d", marker="o", ms=3, lw=1.1)
        ax2.plot(q.index + pd.Timedelta(days=45), q.oov, color="#444444", marker="s", ms=3, lw=1.1, ls="--")
        ax2.set_ylim(0, 0.3); letter(ax2, "cd"[j]); ax2.set_title("Label mix and vocabulary shift")
        for g in q.index[q.macro_f1.isna()]:
            for a in (ax, ax2):
                a.axvspan(g, g + pd.Timedelta(days=91), color="#e6e6e6", zorder=0, lw=0)
            ax2.text(g + pd.Timedelta(days=45), 0.28, "skipped:\n<200 reports", ha="center", va="top", fontsize=7, color="#6B6B6B")
        ax2.set_xlim(full[0] - pd.Timedelta(days=40), full[-1] + pd.Timedelta(days=130))
        ax2.xaxis.set_major_locator(mdates.YearLocator()); ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[0, 0].set_ylabel("Macro-F1 per quarter"); axes[1, 0].set_ylabel("Share of test reports")
    axes[0, 0].set_ylim(0.47, 0.60); axes[0, 1].set_ylim(0.57, 0.71)
    axes[0, 0].legend(loc="upper left", handlelength=2.2)
    axes[1, 0].text(0.98, 0.97, "high final severity (solid)\nunknown words, OOV (dashed)", transform=axes[1, 0].transAxes,
                    ha="right", va="top", fontsize=7, color="#444444")
    fig.tight_layout(h_pad=0.6, w_pad=1.0); fig.savefig(out / f"fig_rq2_drift.{EXT}"); plt.close(fig)


def fig_rq3(out):
    llm = json.load(open(R / "llm_bugsrepo/summary.json")); lora = json.load(open(R / "lora_bugsrepo/summary.json"))
    rows = [(k.replace(" vs oUc", ""), v["macro_f1"]["diff"], *v["macro_f1"]["ci95"]) for k, v in llm["paired_vs_oUc"].items()]
    rows += [(k.replace(" vs oUc", ""), v["full_test"]["macro_f1"]["diff"], *v["full_test"]["macro_f1"]["ci95"])
             for k, v in lora["paired_vs_oUc"].items()]

    def short(m):
        if m == "nUr": return "Plain SVM (nUr)"
        if m.startswith("lora"): return "LoRA 0.5B" + (", cal." if m.endswith("cal") else "")
        return f"Qwen {'1.5B' if '1.5B' in m else '3B'} {'zero-shot' if '-zero-' in m else 'few-shot'}" + (", cal." if m.endswith("cal") else "")
    order = ["nUr"] + [r[0] for r in rows if r[0].startswith("Qwen")] + ["lora-raw", "lora-cal"]
    rows = sorted(rows, key=lambda r: order.index(r[0]))
    samp = [r[0] for r in rows if not r[0].startswith("lora")]
    pos = {m: 12.5 - i for i, m in enumerate(samp)}; pos.update({"lora-raw": 1.5, "lora-cal": 0.5})
    fig, ax = plt.subplots(figsize=(3.5, 3.5))
    for m, dlt, lo, hi in rows:
        c = "#1f5fa8" if m.startswith("lora") else ("#7a7a7a" if m == "nUr" else "#b5523b")
        ax.errorbar(dlt, pos[m], xerr=[[dlt - lo], [hi - dlt]], fmt="o", color=c, ms=3.5, capsize=2, lw=1.0)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks([pos[r[0]] for r in rows]); ax.set_yticklabels([short(r[0]) for r in rows])
    ax.set_xlabel("Macro-F1 minus oUc"); ax.set_xlim(-0.36, 0.06); ax.set_ylim(-0.2, 13.9)
    ax.text(-0.355, 13.2, "Prompted, 2,000-report sample", fontsize=7, color="#6B6B6B", va="bottom")
    ax.text(-0.355, 2.2, "Fine-tuned, full test set", fontsize=7, color="#6B6B6B", va="bottom")
    ax.axhline(3.2, color="#cccccc", lw=0.6); ax.set_title("Only fine-tuning matches oUc")
    ax.text(0.02, 0.03, "\u2192 higher = better", transform=ax.transAxes, fontsize=8, color="#6B6B6B")
    fig.tight_layout(); fig.savefig(out / f"fig_rq3_llm.{EXT}"); plt.close(fig)


def fig_rq4(out):
    case = json.load(open(R / "system_case/summary.json"))
    per = pd.DataFrame(case["drift_monitor"]["periods"])
    per["t"] = pd.to_datetime(per["start"]) + pd.Timedelta(days=14)
    per["high"] = per["decided_mix"].str[2]; per["lo"] = per["macro_f1_ci95"].str[0]; per["hi"] = per["macro_f1_ci95"].str[1]
    base = list(case["drift_monitor"]["baselines"].values())[0]
    hold = pd.Timestamp(case["retraining"]["detail"]["holdout_check"]["holdout_start"])
    alarm = "#c62828"
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.1, 3.8), sharex=True, gridspec_kw=dict(height_ratios=[1.55, 1]))
    for a in (a1, a2):
        a.axvspan(hold, pd.Timestamp("2013-01-01"), color="#e8eef7", zorder=0, lw=0)
    a1.errorbar(per.t, per.macro_f1, yerr=[per.macro_f1 - per.lo, per.hi - per.macro_f1], fmt="o-", color="#1f5fa8", ms=3.5,
                lw=1.2, capsize=1.5, elinewidth=0.7, label="Macro-F1 (95% CI)")
    a1.plot(per.t, per.agreement, "s--", color="#7a7a7a", ms=3, lw=1.0, label="Agreement (accuracy)")
    a1.axhline(base["macro_f1"], color="#1f5fa8", lw=0.8, ls=":", label=f"Macro-F1 baseline ({base['macro_f1']:.3f})")
    a1.axhline(base["macro_f1"] - case["drift_monitor"]["alert_drop"], color=alarm, lw=0.8, ls=":", label="Alert line (baseline \u2212 0.05)")
    acc = per[per["flags"].apply(lambda f: "accuracy" in f)]
    a1.scatter(acc.t, acc.macro_f1, marker="x", s=40, color=alarm, zorder=5, label="Accuracy alert")
    a1.set_ylim(0.3, 1.1); a1.set_yticks([0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]); a1.set_ylabel("Score per month")
    a1.legend(loc="upper left", ncol=3, columnspacing=1.2)
    a1.text(hold + pd.Timedelta(days=52), 0.32, "retraining\nhold-out", ha="center", fontsize=7, color="#33507a")
    a1.set_title("Replay of 5,000 MSR 2013 reports: the monitor flags a drifting model"); letter(a1, "a", dx=-0.07)
    a2.plot(per.t, per.high, "o-", color="#7a3e9d", ms=3, lw=1.1)
    a2.plot(per.t, per.oov, "s--", color="#444444", ms=3, lw=1.0)
    a2.axhline(base["decided_mix"][2], color="#7a3e9d", lw=0.7, ls=":"); a2.axhline(base["oov"], color="#444444", lw=0.7, ls=":")
    voc = per[per["flags"].apply(lambda f: "vocabulary" in f)]
    a2.scatter(voc.t, voc.oov, marker="x", s=40, color=alarm, zorder=5)
    a2.text(per.t.iloc[-1] + pd.Timedelta(days=20), per.high.iloc[-1] + 0.012, "high severity", fontsize=7, color="#7a3e9d", va="center")
    a2.text(per.t.iloc[-1] + pd.Timedelta(days=20), per.oov.iloc[-1] - 0.012, "unknown words", fontsize=7, color="#444444", va="center")
    a2.text(pd.Timestamp("2012-03-15"), 0.2, "\u00d7 vocabulary alert", fontsize=7, color=alarm, ha="center")
    a2.set_ylim(0, 0.33); a2.set_ylabel("Share")
    a2.set_title("Decided label mix and vocabulary (dotted: baseline, first 3 months)"); letter(a2, "b", dx=-0.07)
    a2.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 4, 7, 10])); a2.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    a2.set_xlim(pd.Timestamp("2011-01-15"), pd.Timestamp("2013-03-15"))
    fig.tight_layout(h_pad=0.5); fig.savefig(out / f"fig_rq4_monitor.{EXT}"); plt.close(fig)


def main():
    global EXT
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(ROOT / "paper/ieee_access/figs"))
    ap.add_argument("--ext", default="png", choices=["png", "pdf"], help="pdf gives vector figures for the journal")
    a = ap.parse_args(); EXT = a.ext
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for f in (fig_rq1, fig_rq2, fig_rq3, fig_rq4):
        f(out); print("wrote", f.__name__)


if __name__ == "__main__":
    main()
