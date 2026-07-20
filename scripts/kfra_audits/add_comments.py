"""
Add Comments column for all 24 rows.
For each row, compare Response (pivot) vs AI Insights vs KFRA:
- Status alignment
- Topic coverage (what Response says is important, do both AI and KFRA highlight it?)
- Unique points (what's in AI only, what's in KFRA only)
- Recommendations alignment
"""
import openpyxl, sys, re
from openpyxl.styles import Alignment, Font
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

XLSX = r"c:\Users\RLE2016\Desktop\Automation\reports\kfra_audits\kfra_vs_ai_insights_audit.xlsx"


def extract_status(text):
    """Find Red/Yellow/Green status from text."""
    if not text: return None
    tl = text.lower()
    if "🔴" in text or " red " in tl or "**red**" in tl or "red status" in tl or "red - critical" in tl or "ð´" in text:
        return "🔴 Red"
    if "🟡" in text or " yellow " in tl or "**yellow**" in tl or "yellow status" in tl or "ð¡" in text:
        return "🟡 Yellow"
    if "🟢" in text or " green " in tl or "**green**" in tl or "green status" in tl or "ð¢" in text:
        return "🟢 Green"
    return None


def extract_findings_titles(kfra):
    """Pull just the titles from KFRA's numbered findings."""
    if not kfra: return []
    titles = []
    for line in kfra.split("\n"):
        m = re.match(r"^(\d+)\.\s+\[([^\]]+)\]\s+(.+)$", line.strip())
        if m:
            titles.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    return titles


def extract_insights_titles(ai):
    """Pull insight titles from AI Insights."""
    if not ai: return []
    titles = []
    for line in ai.split("\n"):
        m = re.match(r"^━━━ INSIGHT (\d+):\s+\[([^\]]+)\]\s+(.+?)\s+━━━$", line.strip())
        if m:
            titles.append((m.group(1), m.group(2).strip(), m.group(3).strip()))
    return titles


def extract_numbers(text):
    """Find prominent quantitative claims (percentages, large counts)."""
    if not text: return set()
    nums = set()
    # Percentages
    for m in re.finditer(r"(\d+\.?\d*)\s*%", text):
        nums.add(m.group(1) + "%")
    # Large numbers (≥3 digits)
    for m in re.finditer(r"\b(\d{1,3}(?:,\d{3})+|\d{3,})\b", text):
        v = m.group(1).replace(",", "")
        if int(v) >= 50:
            nums.add(v)
    return nums


def jaccard(a_set, b_set):
    if not a_set and not b_set: return 1.0
    if not a_set or not b_set: return 0.0
    return len(a_set & b_set) / len(a_set | b_set)


def overlap_words(text_a, text_b, min_len=5):
    """Words of length >= min_len present in both texts (case-insensitive)."""
    if not text_a or not text_b: return set()
    wa = set(re.findall(rf"\b[a-zA-Z]{{{min_len},}}\b", text_a.lower()))
    wb = set(re.findall(rf"\b[a-zA-Z]{{{min_len},}}\b", text_b.lower()))
    common = wa & wb
    # filter generic stopwords
    stop = {"application","applications","across","sprint","sprints","total","critical","high","medium","low","quality","metrics","number","numbers","status","period","performance","vulnerab","vulnerability","vulnerabilities","analysis","review","approach","despite","reduce","improve","increase","decrease","stable","consistent","consistently","significantly","substantial","detailed","details","execute","implement","prioritize"}
    return {w for w in common if w not in stop}


def build_comment(row, tool, query, response, ai, kfra):
    """Compose a structured comment comparing the three cells."""
    parts = []

    # 1) Status from Response (the pivot)
    resp_status = extract_status(response)
    kfra_status = extract_status(kfra)
    ai_status   = extract_status(ai)

    status_line = f"STATUS: Response={resp_status or '—'}  ·  KFRA={kfra_status or '—'}  ·  AI={ai_status or '—'}"
    parts.append(status_line)

    # Severity alignment commentary
    if resp_status and kfra_status:
        if resp_status == kfra_status:
            parts.append("✓ KFRA status matches Response.")
        else:
            parts.append(f"⚠ KFRA status diverges from Response ({kfra_status} vs {resp_status}).")
    if resp_status and ai_status:
        if resp_status == ai_status:
            parts.append("✓ AI Insights status matches Response.")
        else:
            parts.append(f"⚠ AI Insights status diverges from Response ({ai_status} vs {resp_status}).")
    elif resp_status and not ai_status:
        parts.append("⚠ AI Insights does not state an explicit status — Response says it's " + resp_status + ".")

    # 2) Findings vs Insights — how many of each
    kfra_titles = extract_findings_titles(kfra)
    ai_titles = extract_insights_titles(ai)
    parts.append(f"COUNT: KFRA={len(kfra_titles)} findings · AI={len(ai_titles)} insights")

    # 3) Numeric overlap (does AI / KFRA cite same numbers as Response?)
    r_nums = extract_numbers(response)
    k_nums = extract_numbers(kfra)
    a_nums = extract_numbers(ai)
    if r_nums:
        k_match = r_nums & k_nums
        a_match = r_nums & a_nums
        parts.append(
            f"NUMBERS: Response cites {len(r_nums)} key numbers — "
            f"KFRA echoes {len(k_match)}/{len(r_nums)}, AI echoes {len(a_match)}/{len(r_nums)}."
        )
        if r_nums - (k_nums | a_nums):
            missed = list(r_nums - (k_nums | a_nums))[:5]
            parts.append(f"  Numbers in Response NOT referenced by either: {', '.join(missed)}")

    # 4) Severity tally
    if kfra_titles:
        sev = {}
        for _, s, _ in kfra_titles:
            su = s.upper()
            sev[su] = sev.get(su, 0) + 1
        parts.append(f"KFRA severity mix: {', '.join(f'{k}={v}' for k, v in sev.items())}")
    if ai_titles:
        sev = {}
        for _, s, _ in ai_titles:
            su = s.upper()
            sev[su] = sev.get(su, 0) + 1
        parts.append(f"AI severity mix:   {', '.join(f'{k}={v}' for k, v in sev.items())}")

    # 5) Topic alignment — do KFRA findings and AI insights share themes?
    overlap = overlap_words(kfra, ai, min_len=6)
    if overlap:
        sample = sorted(overlap)[:8]
        parts.append(f"SHARED THEMES (KFRA ∩ AI): {', '.join(sample)}")
    else:
        parts.append("SHARED THEMES (KFRA ∩ AI): none — they appear to address different topics.")

    # 6) Unique points
    # Themes in KFRA not in AI
    k_unique = overlap_words(kfra, response, min_len=6) - overlap_words(ai, response, min_len=6)
    a_unique = overlap_words(ai, response, min_len=6) - overlap_words(kfra, response, min_len=6)
    if k_unique:
        parts.append(f"KFRA-only points (not in AI): {', '.join(sorted(k_unique)[:6])}")
    if a_unique:
        parts.append(f"AI-only points (not in KFRA): {', '.join(sorted(a_unique)[:6])}")

    # 7) Final verdict per row
    verdict_parts = []
    if r_nums:
        k_recall = len(r_nums & k_nums) / len(r_nums)
        a_recall = len(r_nums & a_nums) / len(r_nums)
        if k_recall >= 0.5 and a_recall >= 0.5:
            verdict_parts.append("Both KFRA & AI cover Response's main numbers.")
        elif k_recall >= 0.5 and a_recall < 0.5:
            verdict_parts.append("KFRA aligns with Response; AI drifts off-topic.")
        elif a_recall >= 0.5 and k_recall < 0.5:
            verdict_parts.append("AI aligns with Response; KFRA misses key numbers.")
        else:
            verdict_parts.append("Neither KFRA nor AI fully echoes Response's specific numbers.")
    if not kfra_titles or len(kfra) < 100:
        verdict_parts.append("⚠ KFRA section is missing or too thin.")
    if not ai_titles:
        verdict_parts.append("⚠ AI Insights section is missing or unparseable.")

    # Special case: vulnerability cardType returning enterprise-wide AI
    tool_lc = tool.lower()
    if tool_lc in ("snyk", "vulnerability") and ai and "enterprise" in ai.lower() and "328731" in ai:
        verdict_parts.append("⚠ AI Insights here is ENTERPRISE-WIDE (not project-specific) — known behavior of /cards/v1/insights for cardType=vulnerability.")

    if verdict_parts:
        parts.append("")
        parts.append("VERDICT: " + " ".join(verdict_parts))

    return "\n".join(parts)


def main():
    wb = openpyxl.load_workbook(XLSX)
    ws = wb.active
    align = Alignment(vertical="top", wrap_text=True)

    for row in range(2, ws.max_row + 1):
        tool = ws.cell(row=row, column=2).value or ""
        query = ws.cell(row=row, column=3).value or ""
        resp = ws.cell(row=row, column=4).value or ""
        ai = ws.cell(row=row, column=5).value or ""
        kfra = ws.cell(row=row, column=6).value or ""
        comment = build_comment(row, tool, query, resp, ai, kfra)
        ws.cell(row=row, column=7, value=comment).alignment = align
        ws.row_dimensions[row].height = max(ws.row_dimensions[row].height or 400, 400)
        print(f"Row {row} ({tool}) — comment {len(comment)}c")

    # Widen Comments column
    ws.column_dimensions["G"].width = 70
    wb.save(XLSX)
    print(f"\nSaved {XLSX}")


if __name__ == "__main__":
    main()
