"""上市要素整理（V2 原生实现）：任意排版文本 → 固定模版。

Pipeline: normalize → token features → anchor-based assembly → cross validation → render.
"""

from __future__ import annotations

import re
import unicodedata

from .common import defaults_from_sections, field, output_text

# ---------------------------------------------------------------------------
# feature patterns
# ---------------------------------------------------------------------------
_ZERO_WIDTH = {ord(ch): None for ch in "\u200b\u200c\u200d\u2060\ufeff\u00ad"}
_ANCHOR = re.compile(r"(出给|卖给|转给|售予|→|->|=>)")
_LABEL_VALUE = re.compile(r"(券面|面值|票面|利率|净价|价格|代码|名称|简称)\s*(\d)")
_FULL_DATE = re.compile(r"20\d{2}\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?")
_SHORT_DATE = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)")
_PUNCT = re.compile(r"[，,、;；|/\\。!！?？\n\r\t]+")
_LONE_DOT = re.compile(r"(?<!\d)\.(?!\d)")
_SPACES = re.compile(r"\s+")

CODE_WITH_SUFFIX = re.compile(r"^(?P<num>\d{6,9})\.(?P<suffix>[A-Za-z]{2})$")
CODE_BARE = re.compile(r"^\d{6,9}$")
ALLOWED_SUFFIXES = ("IB", "SH", "SZ", "BJ")
DATE_TOKEN = re.compile(r"^(?P<month>\d{2})(?P<day>\d{2})(?:\+(?P<offset>\d{1,2}))?$")
DATE_CN = re.compile(r"^(?P<month>\d{1,2})月(?P<day>\d{1,2})日(?:\+(?P<offset>\d{1,2}))?$")
OFFSET_TOKEN = re.compile(r"^(?:\+|T\+|t\+)(?P<offset>\d{1,2})$")
COUPON_PCT = re.compile(r"^(?P<value>\d+(?:\.\d+)?)%$")
COUPON_BP = re.compile(r"^(?P<value>\d+(?:\.\d+)?)\s*(?:bp|BP|Bp|个bp)$")
CONTACT_NUMBER = re.compile(r"^\d{10,12}$")
CHANNELS = ("QT", "QQ", "WX", "微信", "电话", "手机", "钉钉", "飞书", "邮件", "邮箱")
INSTITUTION_SUFFIXES = (
    "农商银行", "村镇银行", "农商行", "城商行", "信用社", "农信社", "银行", "证券", "基金",
    "信托", "保险资管", "保险", "资管", "资产管理", "投资", "资本", "理财", "期货", "财务", "金控", "集团",
)
_BOND_HINT = re.compile(r"(MTN|SCP|CP|PPN|ABN|ABS|PRN|债|永续|次级|中票|短融|超短融)", re.IGNORECASE)
LABELS = {"上市要素", "代码", "债券代码", "名称", "简称", "券面", "面值", "票面", "利率", "净价", "价格", "出给", "卖给", "转给", "售予", "请求"}
ANCHORS = ("出给", "卖给", "转给", "售予", "→", "->", "=>")
NOISE = {"帮忙", "帮忙整理下", "看下", "看下这个", "看看", "谢谢", "这个", "那个", "整理", "上市", "要素",
         "上市要素如下", "转发", "转发一下", "麻烦", "一下", "请", "的", "了", "和", "与"}
_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
_NAME_BOUNDARY = {"label", "institution", "coupon", "date", "number", "channel", "offset", "anchor"}


def is_institution(token: str) -> bool:
    if len(token) < 3 or _BOND_HINT.search(token):
        return False
    return any(token.endswith(suffix) for suffix in INSTITUTION_SUFFIXES)


def is_bond_name(token: str) -> bool:
    return len(token) >= 3 and bool(_BOND_HINT.search(token))


def is_person(token: str) -> bool:
    if not re.fullmatch(r"[\u4e00-\u9fa5]{2,4}", token):
        return False
    if token in LABELS or token in NOISE or is_institution(token) or is_bond_name(token):
        return False
    return True


def is_valid_date(month: str, day: str) -> bool:
    try:
        m, d = int(month), int(day)
    except (TypeError, ValueError):
        return False
    return 1 <= m <= 12 and 1 <= d <= 31


def code_has_suffix(code: str) -> bool:
    return bool(CODE_WITH_SUFFIX.match(code or ""))


def normalize(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).replace("\u3000", " ")
    text = _FULL_DATE.sub(lambda m: f"{int(m.group(1)):02d}{int(m.group(2)):02d}", text)
    text = _SHORT_DATE.sub(lambda m: f"{int(m.group(1)):02d}{int(m.group(2)):02d}", text)
    text = text.replace("：", " ").replace(":", " ")
    text = _PUNCT.sub(" ", text)
    text = _LONE_DOT.sub(" ", text)
    text = _ANCHOR.sub(r" \1 ", text)
    text = _LABEL_VALUE.sub(r"\1 \2", text)
    return _SPACES.sub(" ", text).strip()


# ---------------------------------------------------------------------------
# classification
# ---------------------------------------------------------------------------
def _classify_token(token: str) -> str:
    if token in ANCHORS:
        return "anchor"
    if token in LABELS:
        return "label"
    if token.upper() in CHANNELS:
        return "channel"
    if CODE_WITH_SUFFIX.match(token):
        return "code"
    if COUPON_PCT.match(token) or COUPON_BP.match(token):
        return "coupon"
    m = DATE_TOKEN.match(token)
    if m and is_valid_date(m.group("month"), m.group("day")):
        return "date"
    if DATE_CN.match(token):
        return "date"
    if OFFSET_TOKEN.match(token):
        return "offset"
    if CONTACT_NUMBER.match(token):
        return "number"
    if is_institution(token):
        return "institution"
    if is_bond_name(token):
        return "bondname"
    return "unknown"


def _classify(tokens: list[str]) -> list[str]:
    kinds = [_classify_token(t) for t in tokens]
    for i, token in enumerate(tokens):
        if kinds[i] == "unknown" and CODE_BARE.match(token):
            near_channel = any(kinds[j] == "channel" for j in range(max(0, i - 4), i))
            kinds[i] = "number" if near_channel else "code"
    return kinds


def _fill_date(tokens, kinds, fields, warnings):
    for i, kind in enumerate(kinds):
        if kind != "date":
            continue
        m = DATE_TOKEN.match(tokens[i]) or DATE_CN.match(tokens[i])
        if not m:
            continue
        month, day = int(m.group("month")), int(m.group("day"))
        fields["date"] = f"{month:02d}{day:02d}"
        offset = m.group("offset")
        if offset is None:
            for j in (i + 1, i - 1):
                if 0 <= j < len(tokens) and kinds[j] == "offset":
                    offset = OFFSET_TOKEN.match(tokens[j]).group("offset")
                    break
        fields["offset"] = f"+{int(offset)}" if offset is not None else ""
        return
    fields["date"] = ""
    fields["offset"] = ""
    warnings.append("未识别到日期（形如 1029 或 10月29日）")


def _fill_code(tokens, kinds, fields, warnings):
    codes = [tokens[i] for i, k in enumerate(kinds) if k == "code"]
    with_suffix = [c for c in codes if code_has_suffix(c)]
    fields["code"] = (with_suffix or codes or [""])[0]
    if fields["code"] and not code_has_suffix(fields["code"]):
        warnings.append("债券代码没有市场后缀，建议补 .IB / .SH / .SZ")
    elif not fields["code"]:
        warnings.append("未识别到债券代码")


def _looks_like_name_part(token: str) -> bool:
    if not token or token in NOISE or token in LABELS:
        return False
    if is_institution(token):
        return False
    if re.search(r"(请求|出给|卖给|转给|售予|上市要素)", token):
        return False
    return bool(re.fullmatch(r"[0-9A-Za-z\u4e00-\u9fa5]+", token)) and len(token) <= 20


def _extract_name(tokens, kinds, code_idx):
    if code_idx is not None:
        parts: list[str] = []
        for i in range(code_idx + 1, len(tokens)):
            kind = kinds[i]
            if kind == "bondname":
                parts.append(tokens[i])
                break
            if kind in _NAME_BOUNDARY or not _looks_like_name_part(tokens[i]):
                break
            parts.append(tokens[i])
        joined = "".join(parts)
        if is_bond_name(joined):
            return joined
    names = [t for t, k in zip(tokens, kinds) if k == "bondname"]
    return names[0] if names else ""


def _fill_coupon(tokens, kinds, fields, warnings):
    for i, kind in enumerate(kinds):
        if kind == "coupon":
            token = tokens[i]
            pct = COUPON_PCT.match(token)
            bp = COUPON_BP.match(token)
            if pct:
                fields["coupon"] = f"{pct.group('value')}%"
            else:
                fields["coupon"] = f"{float(bp.group('value')) / 100:.2f}%"
            return
    for i, token in enumerate(tokens):
        if token in ("票面", "利率"):
            for j in range(i + 1, min(len(tokens), i + 3)):
                if _NUMBER.match(tokens[j]):
                    fields["coupon"] = f"{tokens[j]}%"
                    return
    fields["coupon"] = ""
    warnings.append("未识别到票面利率")


def _fill_price(tokens, kinds, fields, key, labels, default):
    for i, token in enumerate(tokens):
        if token not in labels:
            continue
        for j in range(i + 1, min(len(tokens), i + 3)):
            if _NUMBER.match(tokens[j]):
                fields[key] = tokens[j]
                return
    fields[key] = default


def _nearest(tokens, kinds, index, step, wanted):
    limit = 10
    i = index + step
    while 0 <= i < len(tokens) and limit > 0:
        if kinds[i] == wanted:
            return tokens[i]
        i += step
        limit -= 1
    return ""


def _extract_parties(tokens, kinds):
    for i, token in enumerate(tokens):
        if token not in ANCHORS:
            continue
        seller = _nearest(tokens, kinds, i, -1, "institution")
        buyer = _nearest(tokens, kinds, i, +1, "institution")
        if seller and buyer:
            return seller, buyer
    institutions: list[str] = []
    for token, kind in zip(tokens, kinds):
        if kind == "institution" and token not in institutions:
            institutions.append(token)
    if len(institutions) >= 2:
        return institutions[0], institutions[1]
    return (institutions[0] if institutions else ""), ""


def _extract_contacts(tokens, kinds):
    contacts: list[dict] = []
    for j, kind in enumerate(kinds):
        if kind != "number":
            continue
        channel = ""
        channel_idx = None
        for i in range(j - 1, max(-1, j - 7), -1):
            if kinds[i] == "channel":
                channel = tokens[i]
                channel_idx = i
                break
        inst = ""
        inst_idx = None
        lower = channel_idx if channel_idx is not None else j
        for i in range(lower - 1, max(-1, j - 10), -1):
            if kinds[i] == "institution":
                inst = tokens[i]
                inst_idx = i
                break
        person = ""
        start = inst_idx if inst_idx is not None else max(-1, j - 5)
        for i in range(j - 1, start, -1):
            if kinds[i] == "unknown" and is_person(tokens[i]):
                person = tokens[i]
                break
        contacts.append({"inst": inst, "person": person, "channel": channel, "number": tokens[j]})
    return contacts


def _match_contact(contacts, inst):
    if not inst:
        return None
    for contact in contacts:
        if contact.get("inst") == inst:
            return contact
    return None


def _empty_contact():
    return {"inst": "", "person": "", "channel": "", "number": ""}


def _request_target(norm: str) -> str:
    for pattern in (r"发\s*([^\s]{2,20}?)\s*请求", r"向\s*([^\s]{2,20}?)\s*发(?:起)?请求"):
        match = re.search(pattern, norm)
        if match:
            target = match.group(1)
            if is_institution(target) or len(target) <= 8:
                return target
    return ""


def render(fields: dict) -> str:
    date = fields.get("date", "") or ""
    offset = fields.get("offset", "") or ""
    code = fields.get("code", "") or ""
    name = fields.get("name", "") or ""
    face = fields.get("face", "") or "100"
    coupon = fields.get("coupon", "") or ""
    net = fields.get("net", "") or "100"
    seller = fields.get("seller", "") or ""
    buyer = fields.get("buyer", "") or ""
    head = f"{date}{offset} 上市要素：".strip()
    body = "  ".join([
        code, name, f"券面 {face}", f"票面 {coupon}".rstrip(), f"净价 {net}",
        f"{seller}出给{buyer}", f"发{seller}请求" if seller else "",
    ]).strip()
    lines = [head, body]

    def _contact_line(contact: dict, fallback_inst: str) -> str:
        inst = fallback_inst or contact.get("inst") or ""
        parts = [inst, contact.get("person", "") or "", contact.get("channel", "") or "", contact.get("number", "") or ""]
        return " ".join(p for p in parts if p)

    lines.append(_contact_line(fields.get("seller_contact") or {}, seller))
    lines.append(_contact_line(fields.get("buyer_contact") or {}, buyer))
    return "\n".join(lines)


def parse(text: str) -> dict:
    norm = normalize(text)
    tokens = norm.split()
    kinds = _classify(tokens)
    fields: dict = {}
    warnings: list[str] = []
    _fill_date(tokens, kinds, fields, warnings)
    _fill_code(tokens, kinds, fields, warnings)
    code_idx = next((i for i, token in enumerate(tokens) if token == fields["code"]), None)
    fields["name"] = _extract_name(tokens, kinds, code_idx)
    _fill_coupon(tokens, kinds, fields, warnings)
    _fill_price(tokens, kinds, fields, "face", ("券面", "面值"), "100")
    _fill_price(tokens, kinds, fields, "net", ("净价", "价格"), "100")
    seller, buyer = _extract_parties(tokens, kinds)
    contacts = _extract_contacts(tokens, kinds)
    if not seller and contacts:
        seller = contacts[0]["inst"]
    if not buyer and len(contacts) > 1:
        buyer = contacts[1]["inst"]
    seller_contact = _match_contact(contacts, seller)
    buyer_contact = _match_contact(contacts, buyer)
    if seller_contact is None and contacts:
        seller_contact = contacts[0]
    if buyer_contact is None:
        remaining = [c for c in contacts if c is not seller_contact]
        if remaining:
            buyer_contact = remaining[0]
    fields["seller"] = seller or ""
    fields["buyer"] = buyer or ""
    fields["seller_contact"] = seller_contact or _empty_contact()
    fields["buyer_contact"] = buyer_contact or _empty_contact()

    if not fields.get("name"):
        warnings.append("未识别到债券简称")
    if not fields.get("seller") or not fields.get("buyer"):
        warnings.append("未识别到「谁出给谁」")
    if not (fields.get("seller_contact") or {}).get("number"):
        warnings.append("未识别到卖方联系方式")
    if not (fields.get("buyer_contact") or {}).get("number"):
        warnings.append("未识别到买方联系方式")
    target = _request_target(norm)
    if target:
        fields["request_target"] = target
        if fields.get("seller") and target != fields["seller"]:
            warnings.append(f"「发{target}请求」与卖方「{fields['seller']}」不一致，请确认")
    else:
        fields["request_target"] = fields.get("seller", "")
    return {"fields": fields, "warnings": warnings, "tokens": tokens, "kinds": kinds}


SAMPLE_TEXT = "1029+0 上市要素：102683905.IB 26上饶产投MTN001 券面 100 票面 2.05% 净价 100 江城银行出给龙头证券 发江城银行请求 江城银行 刘如烟 QT 2555555555 龙头证券 陈默 QT 2555555556"

SPEC = {
    "id": "listing",
    "name": "上市要素整理",
    "en": "LISTING",
    "desc": "任意排版的要素文本 → 固定模版",
    "group": "一级发行",
    "priority": "medium",
    "icon": "list",
    "intro": "把聊天记录/公告里任意排版的上市要素文本粘贴进来，按特征与锚点识别字段，输出固定模版。",
    "submitLabel": "整理上市要素",
    "sections": [
        {"title": "原始文本", "desc": "一次处理一只债；顺序、标点、全角半角都不影响识别。", "fields": [
            field("text", "原始文本", "textarea", rows=10, required=True,
                  placeholder="把聊天记录、公告或零散的要素粘到这里……"),
        ]},
    ],
    "notes": ["字段顺序乱了也能识别：先归一化，再按特征给 token 分类，最后用「出给/卖给/→」锚点与交叉校验组装。", "缺失字段会留空并给出提示；卖方联系方式与买方联系方式按买卖顺序排列。"],
}


def defaults() -> dict:
    return defaults_from_sections(SPEC["sections"])


def sample() -> dict:
    return {"text": SAMPLE_TEXT}


def run(payload: dict) -> dict:
    text = str(payload.get("text") or "")
    if not text.strip():
        raise ValueError("请先粘贴上市要素文本")
    result = parse(text)
    fields = result["fields"]

    def _digits(pct: str) -> str:
        return (pct or "").replace("%", "").strip() or "—"

    seller_contact = fields.get("seller_contact") or {}
    buyer_contact = fields.get("buyer_contact") or {}
    rows = [
        {"item": "日期", "value": f"{fields.get('date', '')}{fields.get('offset', '')}".strip() or "—"},
        {"item": "代码", "value": fields.get("code") or "—"},
        {"item": "名称", "value": fields.get("name") or "—"},
        {"item": "券面", "value": fields.get("face") or "—"},
        {"item": "票面", "value": fields.get("coupon") or "—"},
        {"item": "净价", "value": fields.get("net") or "—"},
        {"item": "卖方", "value": fields.get("seller") or "—"},
        {"item": "买方", "value": fields.get("buyer") or "—"},
        {"item": "卖方联系人", "value": " ".join(x for x in [seller_contact.get("person", ""), seller_contact.get("channel", ""), seller_contact.get("number", "")] if x) or "—"},
        {"item": "买方联系人", "value": " ".join(x for x in [buyer_contact.get("person", ""), buyer_contact.get("channel", ""), buyer_contact.get("number", "")] if x) or "—"},
    ]
    output = render(fields)
    tables = [{"title": "识别到的字段", "columns": [{"key": "item", "label": "字段"}, {"key": "value", "label": "值"}], "rows": rows}]
    return {
        "text": output,
        "textBlocks": [{"title": "整理结果", "text": output, "copy": True}],
        "tables": tables,
        "warnings": result["warnings"],
        "outputs": [output_text("上市要素.txt", output)],
    }
