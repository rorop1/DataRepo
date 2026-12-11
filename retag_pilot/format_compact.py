import json

with open(r"C:\Data\retag_pilot\pilot50_step1_packets.json", encoding="utf-8") as f:
    pkts = json.load(f)

lines = []
for i, p in enumerate(pkts, 1):
    lines.append(f"=== [{i}] {p['id']} ({p['dataset']}) ===")
    if p["raw_text"]:
        lines.append("RAW: " + p["raw_text"][:500].replace("\n", " "))
    q = p["question"]
    if q.get("stem"):
        lines.append("STEM: " + q["stem"].replace("\n", " "))
    if q.get("stimuli"):
        lines.append("STIMULI: " + json.dumps(q["stimuli"], ensure_ascii=False)[:600])
    if q.get("bogi"):
        lines.append("BOGI: " + json.dumps(q["bogi"], ensure_ascii=False))
    if q.get("choices"):
        lines.append("CHOICES: " + json.dumps(q["choices"], ensure_ascii=False)[:350])
    lines.append("ANS: " + str(p["answer"])[:150])
    lines.append("CONCEPTS: " + ", ".join(p["matched_concepts_top8"]))
    cands = [f"{c['std_id']}({c['score']}{'*' if c['trigger_added'] else ''})" for c in p["top5_candidates"]]
    lines.append("CANDS: " + " | ".join(cands))
    lines.append("")

out_path = r"C:\Data\retag_pilot\pilot50_step1_compact.txt"
with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("LINES:", len(lines))
