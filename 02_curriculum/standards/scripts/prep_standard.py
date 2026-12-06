import json, glob, os, re, sys
from collections import defaultdict, Counter
import pymupdf

SID = sys.argv[1]
OUT_ROOT = sys.argv[2] if len(sys.argv) > 2 else r"C:\Data\work\reference\rubric_json\v1\tmp_s033"
OUT_DIR = os.path.join(OUT_ROOT, SID)
os.makedirs(OUT_DIR, exist_ok=True)

with open(r"C:\Data\work\reference\rubric_json\v1\standards.json", encoding="utf-8") as f:
    std = [x for x in json.load(f) if x["id"] == SID][0]
with open(r"C:\Data\work\reference\rubric_json\v1\domains.json", encoding="utf-8") as f:
    dom = [x for x in json.load(f) if x["id"] == std["parent_id"]][0]

subject = std["subject"]

PARTICLES = (
    "에서는", "으로는", "에게는", "에서도", "으로도", "부터는", "까지는", "이라고", "이라는",
    "에서", "으로", "에게", "까지", "부터", "처럼", "보다", "마저", "조차", "밖에", "이나",
    "이고", "이며", "이면", "이다", "한다", "된다", "하는", "되는", "하고", "하며", "하여",
    "은", "는", "이", "가", "을", "를", "의", "에", "로", "와", "과", "도", "만", "들", "적"
)

def strip_particle(tok: str) -> str:
    for p in sorted(PARTICLES, key=len, reverse=True):
        if tok.endswith(p) and len(tok) - len(p) >= 2:
            return tok[:-len(p)]
    return tok

def extract_ngrams(text: str):
    cleaned = re.sub(r"[^가-힣a-zA-Z0-9\-\s]", " ", text)
    raw_toks = [t for t in cleaned.split() if len(t) >= 2]
    toks = [strip_particle(t) for t in raw_toks]
    toks = [t for t in toks if len(t) >= 2 and not t.isdigit()]
    c = Counter()
    for t in toks:
        c[t] += 1
    for i in range(len(toks) - 1):
        c[f"{toks[i]} {toks[i+1]}"] += 1
    return c

pub_data = {}
pdf_pattern = fr"C:\Data\work\reference\textbookrubric\*{subject}*.pdf"
for p in sorted(glob.glob(pdf_pattern)):
    doc = pymupdf.open(p)
    toc = doc.get_toc()
    pub = re.match(r"\[([^\(]+)", os.path.basename(p)).group(1)
    pub_dir = os.path.join(OUT_DIR, pub)
    os.makedirs(pub_dir, exist_ok=True)

    pages_info = []
    full_text_parts = []
    seen_pages = set()
    for i, (lvl, title, start_pg) in enumerate(toc):
        if f"[{SID}]" in title:
            end_pg = len(doc)
            for j in range(i + 1, len(toc)):
                if toc[j][2] >= start_pg and (toc[j][0] <= lvl or "[aside]" in toc[j][1] or "[10통과" in toc[j][1]):
                    end_pg = max(start_pg, toc[j][2] - 1)
                    break
            for pg in range(start_pg, min(end_pg, len(doc)) + 1):
                if pg in seen_pages:
                    continue
                seen_pages.add(pg)
                page = doc[pg - 1]
                txt = page.get_text("text")
                n_img = len(page.get_images())
                n_draw = len(page.get_drawings())
                has_visual = (n_img > 0 or n_draw > 15)
                img_path = None
                if has_visual:
                    img_path = os.path.join(pub_dir, f"page_{pg:03d}.png")
                    pix = page.get_pixmap(dpi=130)
                    pix.save(img_path)
                pages_info.append({
                    "page": pg,
                    "title": title,
                    "n_images": n_img,
                    "n_drawings": n_draw,
                    "image_path": img_path,
                    "text": txt
                })
                full_text_parts.append(f"=== [p.{pg}] ===\n{txt}")

    raw_text = "\n\n".join(full_text_parts)
    with open(os.path.join(pub_dir, "raw.txt"), "w", encoding="utf-8") as f:
        f.write(raw_text)
    pub_data[pub] = {
        "pages": pages_info,
        "raw_text": raw_text,
        "ngrams": extract_ngrams(raw_text)
    }

curr_corpus = " ".join([
    std.get("standard_text") or "",
    std.get("explanation") or "",
    " ".join((ia.get("text") or "") for ia in (std.get("inquiry_activities") or [])),
    " ".join((v or "") for v in (std.get("achievement_levels") or {}).values())
])
curr_norm = re.sub(r"\s+", "", curr_corpus)

term_pubs = defaultdict(dict)
for pub, info in pub_data.items():
    for term, cnt in info["ngrams"].items():
        term_pubs[term][pub] = cnt

candidates = []
for term, pmap in term_pubs.items():
    df = len(pmap)
    tf = sum(pmap.values())
    if df >= 2:
        norm_t = re.sub(r"\s+", "", term)
        candidates.append({
            "term": term,
            "df": df,
            "tf": tf,
            "in_curriculum": norm_t in curr_norm,
            "publishers": pmap
        })

candidates.sort(key=lambda x: (not x["in_curriculum"], -x["df"], -x["tf"], x["term"]))

manifest = {
    "standard": std,
    "domain_considerations": dom.get("considerations", []),
    "publishers": {
        pub: {
            "page_count": len(info["pages"]),
            "pages": [{"page": p["page"], "image_path": p["image_path"], "n_images": p["n_images"], "n_drawings": p["n_drawings"]} for p in info["pages"]],
            "raw_text_path": os.path.join(OUT_DIR, pub, "raw.txt")
        }
        for pub, info in pub_data.items()
    },
    "df2_candidates_count": len(candidates),
    "df2_candidates": candidates
}

manifest_path = os.path.join(OUT_DIR, "manifest.json")
with open(manifest_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)

print(f"Prepared {SID} -> {manifest_path} (pages={sum(len(v['pages']) for v in pub_data.values())}, df2_cands={len(candidates)})")
