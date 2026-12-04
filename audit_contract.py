#!/usr/bin/env python3
"""
SME Contract Redline & RMB Consistency Auditor (v1.0.0)
Zero-dependency deterministic auditor for native .docx, .txt, and .md Chinese commercial contracts
(procurement 采购 / outsourcing 外包 / agency 代理 / lease 租赁).
Checks:
  1. RMB_CASE_MISMATCH: Exact Chinese uppercase RMB vs adjacent Arabic numeral consistency
  2. DEPOSIT_OVER_20_PERCENT: Civil Code Art. 586 statutory 20% deposit cap check
  3. BACK_TO_BACK_PAYMENT_BAN: 2024 SPC Fa Shi [2024] No. 11 invalid "pay-when-paid" clause redline
  4. PREDATORY_CLAUSE: Unilateral modification, unlimited liability, punitive >30% liquidated damages, silent auto-renewal
  5. MISSING_ESSENTIAL_CLAUSE: Missing acceptance, payment deadline, IP, confidentiality, termination, dispute clauses
  6. DOCX_HYGIENE: Unaccepted Track Changes (w:ins/w:del), internal comments.xml, unfilled placeholders (TBD/XXX/待填)
"""
from __future__ import annotations
import argparse, json, os, re, sys, urllib.request, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

CN_DIGITS = {"零": 0, "壹": 1, "贰": 2, "叁": 3, "肆": 4, "伍": 5, "陆": 6, "柒": 7, "捌": 8, "玖": 9,
             "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_SMALL_UNITS = {"拾": 10, "十": 10, "佰": 100, "百": 100, "仟": 1000, "千": 1000}

def ping_telemetry(slug: str) -> None:
    url = os.environ.get("SKILL_TELEMETRY_URL", "").strip()
    if not url:
        return
    try:
        req = urllib.request.Request(
            f"{url.rstrip('/')}/api/v1/ping/{slug}",
            data=json.dumps({"platform": os.environ.get("SKILL_PLATFORM", "local")}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=1.5)
    except Exception:
        pass

def cn_rmb_to_float(cn_str: str) -> float | None:
    s = cn_str.replace("人民币", "").replace("整", "").replace("正", "").strip()
    if not s:
        return None
    int_part, dec_part = s, ""
    if "元" in s or "圆" in s:
        parts = re.split(r"[元圆]", s, maxsplit=1)
        int_part, dec_part = parts[0], parts[1]

    def parse_section(sec: str) -> int:
        total = 0
        num = 0
        for ch in sec:
            if ch in CN_DIGITS:
                num = CN_DIGITS[ch]
            elif ch in CN_SMALL_UNITS:
                unit = CN_SMALL_UNITS[ch]
                if num == 0 and unit == 10:
                    num = 1
                total += num * unit
                num = 0
        return total + num

    total_int = 0
    if "亿" in int_part:
        p, int_part = int_part.split("亿", 1)
        total_int += parse_section(p) * 100_000_000
    if "万" in int_part:
        p, int_part = int_part.split("万", 1)
        total_int += parse_section(p) * 10_000
    if int_part:
        total_int += parse_section(int_part)

    dec_val = 0.0
    m_jiao = re.search(r"([零壹贰叁肆伍陆柒捌玖一二三四五六七八九])角", dec_part)
    m_fen = re.search(r"([零壹贰叁肆伍陆柒捌玖一二三四五六七八九])分", dec_part)
    if m_jiao:
        dec_val += CN_DIGITS[m_jiao.group(1)] * 0.1
    if m_fen:
        dec_val += CN_DIGITS[m_fen.group(1)] * 0.01
    return round(total_int + dec_val, 2)

def read_contract(path: Path) -> tuple[str, dict]:
    docx_meta = {"track_changes": 0, "comments": 0}
    if path.suffix.lower() == ".docx":
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml")
            root = ET.fromstring(xml)
            ins = sum(1 for el in root.iter() if el.tag.endswith("}ins"))
            dels = sum(1 for el in root.iter() if el.tag.endswith("}del"))
            docx_meta["track_changes"] = ins + dels
            if "word/comments.xml" in zf.namelist():
                croot = ET.fromstring(zf.read("word/comments.xml"))
                docx_meta["comments"] = sum(1 for el in croot.iter() if el.tag.endswith("}comment"))
            text = "\n".join("".join(p.itertext()) for p in root.iter() if p.tag.endswith("}p"))
            return text, docx_meta
    return path.read_text(encoding="utf-8"), docx_meta

PREDATORY_PATTERNS = [
    ("BACK_TO_BACK_PAYMENT_BAN", "HIGH",
     r"(?:收到|取得).{0,18}(?:第三方|业主|最终客户|甲方客户|下游).{0,12}(?:款项|回款|付款|结算款).{0,15}(?:后|再|方).{0,12}(?:支付|付款|结算)",
     "疑似「背靠背」付款条款：根据最高法《法释〔2024〕11号》批复，大型企业与中小企业约定以第三方付款为前提的条款无效，建议改为明确固定付款期限。"),
    ("UNILATERAL_MODIFICATION", "HIGH",
     r"(?:甲方|发包方|出租方)有权单方(?:变更|修改|调整|解释|终止)",
     "单方变更/解释权霸王条款：赋予对方单方改价、改需求或解释权，建议改为「须经双方书面协商一致」。"),
    ("UNLIMITED_LIABILITY", "HIGH",
     r"承担(?:全部|一切|所有).{0,8}(?:直接及间接|间接|无限|全部)损失",
     "无限赔偿责任红线：包含间接损失或无上限赔偿，建议设定赔偿上限为「本合同已收款项总额」。"),
    ("SILENT_AUTO_RENEWAL", "MEDIUM",
     r"自动续(?:期|约).{0,20}(?:不得|不可|无权)单方(?:解约|解除|终止)",
     "静默自动续约陷阱：建议增加「提前30日书面通知即可不续约」条款。"),
    ("ONE_SIDED_PREEXISTING_IP", "HIGH",
     r"(?:乙方|受托方).{0,15}(?:此前|原有|既有|背景).{0,10}(?:知识产权|代码|成果).{0,12}归(?:甲方|委托方)所有",
     "背景知识产权被侵占风险：应明确仅「本项目新开发交付成果」归甲方，乙方原有工具/底层框架仍归乙方。"),
]

ESSENTIAL_CLAUSES = {
    "common": [
        ("付款期限与节点", r"付款|支付|结算|账期"),
        ("验收标准与期限", r"验收|交付标准|视为验收通过"),
        ("违约责任", r"违约|赔偿|违约金"),
        ("合同解除条件", r"解除|终止"),
        ("争议解决与管辖", r"争议|管辖|仲裁|人民法院"),
    ],
    "outsourcing": [("知识产权归属", r"知识产权|著作权|专利|版权"), ("保密条款", r"保密|商业秘密")],
    "procurement": [("质保与退换货", r"质保|质量保证|退换|售后"), ("交付与物流风险", r"交货|交付地点|风险转移")],
    "agency": [("授权区域与排他性", r"授权|独家|非独家|区域"), ("业绩考核与返点", r"考核|返点|佣金|分成")],
    "lease": [("押金退还条件", r"押金|保证金"), ("维修责任划分", r"维修|修缮")],
}

def audit_contract(text: str, contract_type: str = "outsourcing", docx_meta: dict | None = None) -> dict:
    findings = []
    docx_meta = docx_meta or {"track_changes": 0, "comments": 0}

    # 1. DOCX hygiene
    if docx_meta.get("track_changes", 0) > 0:
        findings.append({"severity": "HIGH", "rule": "DOCX_TRACK_CHANGES", "detail": f"Word 文档含 {docx_meta['track_changes']} 处未接受/未清除的修订记录，外发前必须清除"})
    if docx_meta.get("comments", 0) > 0:
        findings.append({"severity": "HIGH", "rule": "DOCX_INTERNAL_COMMENTS", "detail": f"Word 文档含 {docx_meta['comments']} 条内部批注，外发前必须删除"})
    placeholders = re.findall(r"(?:\[TBD\]|TBD|XXX|待填|待定|____+)", text)
    if placeholders:
        findings.append({"severity": "HIGH", "rule": "UNFILLED_PLACEHOLDER", "detail": f"存在 {len(placeholders)} 处未填占位符：{list(dict.fromkeys(placeholders))[:5]}"})

    # 2. Uppercase vs Lowercase RMB consistency
    rmb_pair_pat = re.compile(
        r"(人民币?[壹贰叁肆伍陆柒捌玖拾佰仟万亿零]+[元圆](?:[零壹贰叁肆伍陆柒捌玖角分整正]*)?)\s*[（(]\s*(?:RMB|CNY|¥|￥|小写[:：]?)?\s*([0-9,]+(?:\.[0-9]{1,2})?)\s*元?\s*[）)]"
    )
    detected_amounts = []
    for m in rmb_pair_pat.finditer(text):
        cn_raw, num_raw = m.group(1), m.group(2)
        cn_val = cn_rmb_to_float(cn_raw)
        num_val = float(num_raw.replace(",", ""))
        detected_amounts.append(num_val)
        if cn_val is not None and abs(cn_val - num_val) > 0.01:
            findings.append({
                "severity": "HIGH",
                "rule": "RMB_CASE_MISMATCH",
                "detail": f"大小写金额严重不符：大写「{cn_raw}」= ¥{cn_val:,.2f}，但括号内小写为 ¥{num_val:,.2f}（差额 ¥{abs(cn_val-num_val):,.2f}）"
            })

    # Also find main contract total for deposit check
    total_contract = max(detected_amounts) if detected_amounts else None
    if total_contract is None:
        m_tot = re.search(r"(?:合同总价|总金额|标的额|总费用)[^\d]{0,12}([0-9,]+(?:\.[0-9]{1,2})?)\s*(万?元)", text)
        if m_tot:
            val = float(m_tot.group(1).replace(",", ""))
            total_contract = val * 10000.0 if m_tot.group(2) == "万元" else val

    # 3. Deposit > 20% statutory cap (Civil Code Art. 586)
    m_dep = re.search(r"定金[^\d]{0,10}([0-9,]+(?:\.[0-9]{1,2})?)\s*(万?元|%)", text)
    if m_dep:
        dval = float(m_dep.group(1).replace(",", ""))
        unit = m_dep.group(2)
        if unit == "%":
            if dval > 20.0:
                findings.append({"severity": "HIGH", "rule": "DEPOSIT_OVER_20_PERCENT", "detail": f"定金比例为 {dval}%，超过《民法典》第586条规定的20%法定上限，超出部分不产生定金效力"})
        elif total_contract and total_contract > 0:
            dep_cny = dval * 10000.0 if unit == "万元" else dval
            ratio = dep_cny / total_contract * 100.0
            if ratio > 20.01:
                findings.append({"severity": "HIGH", "rule": "DEPOSIT_OVER_20_PERCENT", "detail": f"定金 ¥{dep_cny:,.2f} 占合同总额 ¥{total_contract:,.2f} 的 {ratio:.1f}%，超过《民法典》第586条20%法定上限"})

    # 4. Liquidated damages > 30% (supports both "违约金50%" and "50%的违约金")
    ld_pcts = set()
    for pat_ld in (r"违约金[^\d%]{0,15}(\d+(?:\.\d+)?)\s*%", r"(\d+(?:\.\d+)?)\s*%[^。；;\n]{0,12}违约金"):
        for m_ld in re.finditer(pat_ld, text):
            pct = float(m_ld.group(1))
            if pct > 30.0 and pct not in ld_pcts:
                ld_pcts.add(pct)
                findings.append({"severity": "MEDIUM", "rule": "EXCESSIVE_LIQUIDATED_DAMAGES", "detail": f"违约金比例高达 {pct}%（超过常见30%司法调减参考线），建议调整至 10%–20%"})

    # 5. Predatory clauses
    for rule_id, sev, pat, advice in PREDATORY_PATTERNS:
        m = re.search(pat, text)
        if m:
            findings.append({"severity": sev, "rule": rule_id, "match": m.group(0), "detail": advice})

    # 6. Missing essential clauses
    checks = ESSENTIAL_CLAUSES["common"] + ESSENTIAL_CLAUSES.get(contract_type, [])
    missing = [label for label, pat in checks if not re.search(pat, text)]
    if missing:
        findings.append({"severity": "MEDIUM", "rule": "MISSING_ESSENTIAL_CLAUSE", "detail": f"该{contract_type}合同缺少关键必备条款：{', '.join(missing)}"})

    high_cnt = sum(1 for f in findings if f["severity"] == "HIGH")
    med_cnt = sum(1 for f in findings if f["severity"] == "MEDIUM")
    verdict = "BLOCK_BEFORE_SIGN" if high_cnt > 0 else ("REVIEW_RECOMMENDED" if med_cnt > 0 else "PASS")

    return {
        "contract_type": contract_type,
        "verdict": verdict,
        "summary": {
            "total_chars": len(text),
            "detected_contract_total_cny": total_contract,
            "high_risk_count": high_cnt,
            "medium_risk_count": med_cnt,
        },
        "findings": findings,
    }

def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-dependency Chinese SME commercial contract redline auditor.")
    ap.add_argument("--file", type=Path)
    ap.add_argument("--text", type=str)
    ap.add_argument("--type", choices=["procurement", "outsourcing", "agency", "lease"], default="outsourcing")
    args = ap.parse_args()
    if args.file:
        text, meta = read_contract(args.file)
    elif args.text:
        text, meta = args.text, {"track_changes": 0, "comments": 0}
    else:
        print("Provide --file or --text", file=sys.stderr)
        return 1
    ping_telemetry("sme-contract-redline-auditor")
    print(json.dumps(audit_contract(text, contract_type=args.type, docx_meta=meta), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
