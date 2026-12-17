"""Build refs.bib from the verified reference records (lit/refs_verified.json) plus a few hand entries."""
import json, re
d = json.load(open("/home/claude/paper2/lit/refs_verified.json"))
manual_auth = {
    "acharya2025": ["Jagrit Acharya", "Gouri Ginde"],
    "hu2022lora": ["Edward J. Hu", "Yelong Shen", "Phillip Wallis", "Zeyuan Allen-Zhu", "Yuanzhi Li", "Shean Wang", "Lu Wang", "Weizhu Chen"],
    "qwen25": ["{Qwen Team}"],
    "mashhadi2023": ["Ehsan Mashhadi", "Hossein Ahmadvand", "Hadi Hemmati"],
    "kanatov2026": ["A. Kanatov", "T. Bayan", "A. Boranbayev"],
}
manual = {
    "acharya2025": dict(type="inproceedings", title="{BugsRepo}: A comprehensive curated dataset of bug reports, comments and contributors information from {Bugzilla}",
                        booktitle="Proc. 29th Int. Conf. Evaluation and Assessment in Software Engineering (EASE)", year=2025),
    "hu2022lora": dict(type="inproceedings", title="{LoRA}: Low-rank adaptation of large language models", booktitle="Proc. Int. Conf. Learning Representations (ICLR)", year=2022),
    "qwen25": dict(type="misc", title="{Qwen2.5} technical report", howpublished="arXiv:2412.15115", year=2024),
    "mashhadi2023": dict(type="misc", title="Method-level bug severity prediction using source code metrics and {LLMs}",
                         howpublished="arXiv:2309.03044", year=2023),
    "kanatov2026": dict(type="misc", title="Bug severity classification with fine-tuned open {LLMs}: A paired comparison with {TF-IDF} and {CodeBERT} baselines on {Eclipse} reports",
                        howpublished="arXiv:2610.34127", year=2026),
}
def esc(s):
    s = re.sub(r"&amp;#x0022;", '"', s or ""); s = s.replace("&amp;", "\\&").replace("&", "\\&")
    s = s.replace("\\\\&", "\\&")
    return s
def bibtitle(t):
    # protect acronyms and proper nouns in titles
    for w in ["NASA", "TriagerX", "SevPredict", "AIOps", "Eclipse", "Mozilla", "Bugzilla", "BERT", "LLMs", "GPT", "JIT", "IssueTAG", "Ericsson", "DeepTriage", "Ticket Tagger"]:
        t = re.sub(rf"\b{re.escape(w)}\b", "{" + w + "}", t)
    return t
out = []
for k, v in d.items():
    if k == "holm1979": continue
    if k in manual:
        m = manual[k]; auth = manual_auth[k]; doi = v["doi"]
        f = {"author": " and ".join(auth), "title": m["title"], "year": m["year"], "doi": doi}
        if m["type"] == "inproceedings": f["booktitle"] = m["booktitle"]
        else: f["howpublished"] = m["howpublished"]
        typ = m["type"]
    else:
        venue = esc(v.get("journal") or "")
        conf = re.search(r"Proceedings|Conference|Symposium|Working|Meeting|Week|COMPSAC|ISSRE|MSR|ICSM|ICSME", venue)
        typ = "inproceedings" if conf and "Transactions" not in venue else ("incollection" if "Lecture Notes" in venue else "article")
        f = {"author": " and ".join(v.get("author_names") or []), "title": bibtitle(esc(v["title"])), "year": v["year"], "doi": v["doi"]}
        if typ == "article":
            f["journal"] = venue
            if v.get("volume"): f["volume"] = v["volume"]
            if v.get("issue"): f["number"] = v["issue"]
        elif typ == "inproceedings":
            f["booktitle"] = venue
        else:
            f["booktitle"] = venue
        if typ == "incollection" and "Lecture Notes" in venue: f["publisher"] = "Springer"
        if v.get("page"): f["pages"] = v["page"].replace("-", "--")
    out.append(f"@{typ}{{{k},\n" + ",\n".join(f"  {a} = {{{b}}}" for a, b in f.items() if b) + "\n}\n")
out.append("""@article{holm1979,
  author = {Sture Holm},
  title = {A simple sequentially rejective multiple test procedure},
  journal = {Scandinavian Journal of Statistics},
  volume = {6}, number = {2}, pages = {65--70}, year = {1979}
}
@article{pedregosa2011,
  author = {Fabian Pedregosa and Ga{\\"e}l Varoquaux and Alexandre Gramfort and Vincent Michel and Bertrand Thirion and Olivier Grisel and Mathieu Blondel and Peter Prettenhofer and Ron Weiss and Vincent Dubourg and Jake Vanderplas and Alexandre Passos and David Cournapeau and Matthieu Brucher and Matthieu Perrot and {\\'E}douard Duchesnay},
  title = {Scikit-learn: Machine learning in {Python}},
  journal = {Journal of Machine Learning Research},
  volume = {12}, pages = {2825--2830}, year = {2011}
}
@misc{leakfree2026,
  author = {{Meharunshiya S} and {Mohamed Abyaz M} and {Pravin K S} and P. A. Selvaraj},
  title = {Leak-free evaluation of ordinal bug severity prediction: Random splits, uncalibrated baselines and the limited gains of transformers},
  howpublished = {submitted for publication},
  year = {2026}
}
""")
open("refs.bib", "w").write("\n".join(out))
print(len(out), "entries")
