| Meharunshiya S
| Department of Computer Science and Design
| Kongu Engineering College
| Perundurai, Erode 638060, Tamil Nadu, India
| meharunshiyas26@gmail.com

[Date of submission]

| The Editors-in-Chief
| *Information and Software Technology*
| Elsevier

Dear Editors,

We submit the manuscript **"Bug Severity Prediction in Practice: Reporter Labels, Concept Drift, Small Language Models, and a Triage System With Checked Retraining"** for consideration as a research paper in *Information and Software Technology*.

Bug severity predictors are usually evaluated as if no severity were known when a report is filed and as if a trained model never aged. Our study asks what a severity predictor adds to triage in practice, on 210,116 Eclipse and Mozilla reports (MSR 2013) and 71,607 Mozilla reports from 2021 to 2024 (BugsRepo), under a leak-free temporal protocol. The main findings are:

- Where reporters chose a severity, it matched the final level for 95.2% and 97.3% of reports, far ahead of a text model; text prediction pays off on reports filed without a severity, nearly half of recent Mozilla reports.
- Retraining before each quarter on all earlier reports beat a never-retrained model in 18 of 19 and 10 of 10 quarters; threshold recalibration recovered about half of that gain or less, and recent-data windows did not help.
- Prompted Qwen2.5 models (1.5B, 3B) trailed a calibrated linear model by 0.16 to 0.31 Macro-F1; a LoRA-tuned 0.5B model only tied it.
- An open-source triage system with explained predictions, a monthly drift monitor and retraining checked on a time-based hold-out flagged drift in a replay of real history, and its retrained model passed the check.

The paper fits the journal's focus on empirical evidence that improves software development and maintenance practice.

**Related work.** This paper builds on our manuscript "Leak-Free Evaluation of Ordinal Bug Severity Prediction: Random Splits, Uncalibrated Baselines and the Limited Gains of Transformers", which has not yet been submitted to any journal and is cited in the paper as unpublished results. That manuscript proposes the leak-free evaluation protocol and compares linear and transformer models on a single static split. The present manuscript reuses its two datasets, protocol and linear baseline, but asks different questions (reporter-filed severities, model updating under drift, small language models) and adds the triage system; its results are new. Less than 1% of its wording overlaps with the earlier manuscript. We can provide the earlier manuscript to the editors on request.

This manuscript is original, has not been published elsewhere and is not under consideration by any other journal. The work was carried out under the supervision of Dr. P. A. Selvaraj, Associate Professor at Kongu Engineering College, who is a co-author. All authors have approved the manuscript and agree with its submission. The authors declare no competing interests. The use of an AI assistant is declared in the section before the reference list. Figures 1 to 3 were drawn with Graphviz, Figures 5 to 8 with Matplotlib (Python), and Figure 4 is a screenshot of the authors' system.

Thank you for considering our work.

Yours sincerely,

| Meharunshiya S (corresponding author)
| on behalf of Mohamed Abyaz M, Pravin K S and Dr. P. A. Selvaraj (supervisor)
| Kongu Engineering College, Perundurai, Erode 638060, Tamil Nadu, India
