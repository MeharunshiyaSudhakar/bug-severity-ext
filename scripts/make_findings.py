"""Write results/FINDINGS.md from the summary.json files (no number is typed by hand).

  python scripts/make_findings.py"""
from __future__ import annotations
import json
from pathlib import Path

R = Path(__file__).resolve().parents[1] / "results"
LABELS = {"reporter": "Reporter's filed severity (medium if none)", "reporter_else_text": "Reporter's, else text model",
          "text_oUc": "Text model, calibrated ordinal (oUc)", "text_nUr": "Text model, plain SVM (nUr)",
          "text+reporter": "Text + reporter's severity", "text_oUc_filing": "oUc trained on filed labels"}


def f3(x):
    return f"{x:.3f}"


def label_section(name, s):
    d, out = s["filing_vs_final"], []
    out.append(f"## Filed vs final severity: {name}\n")
    out.append(f"- Sample: {d['n_sample']:,} reports after cleaning and de-duplication; split {s['n'][0]:,} / {s['n'][1]:,} / {s['n'][2]:,}.")
    if "coverage" in s:
        out.append(f"- Test reports with a severity filed by the reporter: {100 * s['coverage']['test_with_filed_severity']:.1f}%.")
    out.append(f"- Filed level equals the final level: {100 * d['level_agreement']:.1f}% of reports with a filed severity; "
               f"{d['level_changed']:,} changed ({d['changed_up']:,} up, {d['changed_down']:,} down); "
               f"median {d['days_to_final_value_changed_median']:.1f} days to the final value; "
               f"{100 * d['changed_within_1_day']:.0f}% within a day, {100 * d['changed_within_30_days']:.0f}% within 30 days.\n")
    out.append("| Filed \\ Final | low | medium | high |\n|---|---|---|---|")
    for r, row in d["transitions_rows_filed_cols_final"].items():
        out.append(f"| {r} | " + " | ".join(f"{row[c]:,}" for c in ("low", "medium", "high")) + " |")
    out.append("\nPredicting the final severity on the same test reports:\n")
    out.append("| Predictor | Macro-F1 | QWK | MAE | Recall low / medium / high |\n|---|---|---|---|---|")
    for k, m in s["test_metrics"].items():
        out.append(f"| {LABELS.get(k, k)} | {f3(m['macro_f1'])} | {f3(m['qwk'])} | {f3(m['mae'])} | "
                   + " / ".join(f3(v) for v in m["recall_low_med_high"]) + " |")
    out.append("\nPaired bootstrap on the test reports (A minus B, Macro-F1):\n")
    for k, v in s["paired_bootstrap"].items():
        b = v["macro_f1"]
        out.append(f"- {k}: {b['diff']:+.3f} [{b['ci95'][0]:+.3f}, {b['ci95'][1]:+.3f}], p = {b['p']:.3f}")
    c = s["change_detector"]
    out.append(f"\nChange detector (will triagers change the filed severity?): base rate {100 * c['test_prevalence']:.1f}%, "
               f"average precision {f3(c['test_AP'])} [{f3(c['test_AP_ci95'][0])}, {f3(c['test_AP_ci95'][1])}]; "
               f"reviewing the top 5% finds {100 * c['review_top']['5%']['recall']:.0f}% of changes at precision "
               f"{100 * c['review_top']['5%']['precision']:.0f}%; at the validation-tuned threshold: precision "
               f"{f3(c['at_val_f1_threshold']['precision'])}, recall {f3(c['at_val_f1_threshold']['recall'])}.\n")
    return "\n".join(out)


def drift_section(name, s):
    out = [f"## Drift and retraining: {name}\n",
           f"- {s['n_windows']} quarterly test windows, {s['n_test']:,} test reports; first window starts "
           f"{s['args']['start'] if 'args' in s else s.get('start')}.\n",
           "| Strategy | pooled Macro-F1 | QWK | MAE |\n|---|---|---|---|"]
    for k, m in s["pooled"].items():
        out.append(f"| {k} | {f3(m['macro_f1'])} | {f3(m['qwk'])} | {f3(m['mae'])} |")
    out.append("\n| Comparison | Macro-F1 diff [95% CI] | windows better / worse | Wilcoxon p (Holm) |\n|---|---|---|---|")
    for k, v in s["paired"].items():
        b = v["bootstrap"]["macro_f1"]
        out.append(f"| {k} | {b['diff']:+.3f} [{b['ci95'][0]:+.3f}, {b['ci95'][1]:+.3f}] | {v['windows_better']} / "
                   f"{v['windows_worse']} | {v['wilcoxon_p_holm']:.4f} |")
    return "\n".join(out) + "\n"


def llm_section(s):
    m, out = s["metrics"], ["## Small LLMs (zero- and few-shot) vs oUc: bugsrepo\n"]
    out.append(f"- Same random test sample (seed 0) of {s['n_test_sample']:,} reports (mix low/medium/high {s['test_mix']}), "
               f"{s['k_examples']} retrieved examples for few-shot; 'cal' = class bias tuned on {s['n_val_sample']:,} validation reports.\n")
    out.append("| Model | Macro-F1 | QWK | MAE | Macro-F1 vs oUc [95% CI] | p (Holm) |\n|---|---|---|---|---|---|")
    for k, v in m.items():
        pv = s["paired_vs_oUc"].get(f"{k} vs oUc", {}).get("macro_f1")
        cmp = f"{pv['diff']:+.3f} [{pv['ci95'][0]:+.3f}, {pv['ci95'][1]:+.3f}] | {pv.get('p_holm', pv['p']):.3f}" if pv else "— | —"
        out.append(f"| {k} | {f3(v['macro_f1'])} | {f3(v['qwk'])} | {f3(v['mae'])} | {cmp} |")
    out.append("\nRun time on 2 x T4 (seconds): " + ", ".join(f"{k} {v:,.0f}" for k, v in s["runtime_seconds"].items()) + ".\n")
    return "\n".join(out)


def lora_section(s):
    out = [f"## LoRA fine-tuned {s['model']} vs oUc: bugsrepo\n",
           f"- LoRA r = {s['lora_r']}, {s['trainable_parameters']:,} trainable parameters, up to {s['max_train']:,} training reports, "
           f"best epoch {s['best_epoch']} of {s['epochs_run']} (validation Macro-F1 {f3(s['val_macro_f1_best'])}); "
           f"training {s['train_seconds']:,.0f} s on 2 x T4.\n",
           f"Full test set ({s['n_test']:,} reports):\n",
           "| Model | Macro-F1 | QWK | MAE | Recall low / medium / high |\n|---|---|---|---|---|"]
    for k, v in s["metrics_full_test"].items():
        out.append(f"| {k} | {f3(v['macro_f1'])} | {f3(v['qwk'])} | {f3(v['mae'])} | " + " / ".join(f3(x) for x in v["recall"]) + " |")
    out.append("\nPaired bootstrap against oUc on the full test set:\n")
    for k, v in s["paired_vs_oUc"].items():
        parts = [f"{mt} {b['diff']:+.3f} [{b['ci95'][0]:+.3f}, {b['ci95'][1]:+.3f}], p = {b['p']:.3f}" for mt, b in v["full_test"].items()]
        out.append(f"- {k}: " + "; ".join(parts))
    return "\n".join(out) + "\n"


def main():
    parts = ["# Findings (generated by scripts/make_findings.py from results/*/summary.json)\n"]
    for p in sorted(R.glob("labels_*/summary.json")):
        parts.append(label_section(p.parent.name.replace("labels_", ""), json.loads(p.read_text())))
    for p in sorted(R.glob("drift_*/summary.json")):
        parts.append(drift_section(p.parent.name.replace("drift_", ""), json.loads(p.read_text())))
    if (R / "llm_bugsrepo" / "summary.json").exists():
        parts.append(llm_section(json.loads((R / "llm_bugsrepo" / "summary.json").read_text())))
    if (R / "lora_bugsrepo" / "summary.json").exists():
        parts.append(lora_section(json.loads((R / "lora_bugsrepo" / "summary.json").read_text())))
    (R / "FINDINGS.md").write_text("\n".join(parts))
    print(R / "FINDINGS.md")


if __name__ == "__main__":
    main()
