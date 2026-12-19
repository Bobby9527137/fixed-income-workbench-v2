"""Read-only data-provider adapters for V2.

Adapters are thin, explicit, and credential-driven by environment variables.
Nothing here runs at import time or sends network requests unless an adapter method
is called from the local API / MCP tool. Live verification requires the user's own
terminal / API credentials; unit tests inject fake transports / SDKs.

Supported actions per provider (``query_provider(provider, action, params)``):
  manual / mcp_bridge / public_web / internal_http : not queryable
  tushare      : bond_info(code), raw(api_name, params, fields)         [TUSHARE_TOKEN]
  ifind_http   : raw(function, body), snapshot(codes)                   [ifind_api_refresh_token]
  wind_sdk     : bond_info(code), snapshot(codes), history(code,start,end)   [WindPy, terminal]
  choice_api   : bond_info(code), snapshot(codes)                       [EmQuantAPI]
  akshare      : yield_curve(start,end), raw(function, params)          [pip/conda akshare]
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .protocols import BondInfo, ProviderResult


class ProviderError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _http_json(url: str, payload: dict | None = None, headers: dict | None = None, timeout: float = 25.0) -> Any:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    hdrs = {"Accept": "application/json", "User-Agent": "fiw2-native/0.2"}
    if payload is not None:
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, method="POST" if payload is not None else "GET", headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:300]
        raise ProviderError(f"HTTP {exc.code}：{body}") from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"网络不可达：{exc.reason}") from None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError(f"上游返回不是合法 JSON：{raw[:120]!r}") from exc


def _first(row: Any) -> dict:
    if isinstance(row, dict):
        return row
    if isinstance(row, (list, tuple)) and row and isinstance(row[0], dict):
        return row[0]
    return {}


def _pick(row: dict, *keys: str, default: str = "") -> Any:
    lowered = {str(k).lower(): v for k, v in row.items()}
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
        lk = key.lower()
        if lk in lowered and lowered[lk] not in (None, ""):
            return lowered[lk]
    return default


def _date_text(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        try:
            return value.strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            pass
    text = str(value).strip()
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text[:10]


# ---------------------------------------------------------------------------
# Tushare Pro (HTTP)
# ---------------------------------------------------------------------------
class TushareAdapter:
    id = "tushare"
    actions = ("bond_info", "raw")
    API = "http://api.tushare.pro"

    def __init__(self, token: str | None = None, transport=None):
        self.token = token if token is not None else _env("TUSHARE_TOKEN")
        self._transport = transport or (lambda url, payload: _http_json(url, payload))

    def _call(self, api_name: str, params: dict, fields: str = "") -> list[dict]:
        if not self.token:
            raise ProviderError("未配置 TUSHARE_TOKEN")
        data = self._transport(self.API, {"api_name": api_name, "token": self.token, "params": params, "fields": fields})
        if not isinstance(data, dict):
            raise ProviderError("Tushare 返回格式异常")
        if data.get("code") not in (0, None):
            raise ProviderError(f"Tushare 错误（code={data.get('code')}）：{data.get('msg')}")
        payload = data.get("data") or {}
        cols = payload.get("fields") or []
        items = payload.get("items") or []
        return [dict(zip(cols, row)) for row in items if isinstance(row, (list, tuple))]

    def query(self, action: str, params: dict) -> ProviderResult:
        params = params or {}
        if action == "bond_info":
            code = str(params.get("code") or "").strip()
            if not code:
                raise ProviderError("缺少 code")
            rows = self._call("bond_basic", {"ts_code": code}, "")
            if not rows:
                raise ProviderError(f"Tushare bond_basic 未返回 {code} 的数据（检查代码后缀，如 019742.SH / 102683905.IB）")
            row = rows[0]
            info = BondInfo(
                code=str(_pick(row, "ts_code", "bond_code", default=code)),
                name=str(_pick(row, "bond_short_name", "bond_full_name", "name")),
                kind=str(_pick(row, "bond_type", "type")),
                issuer=str(_pick(row, "issuer", "bond_full_name")),
                issue_date=_date_text(_pick(row, "issue_date", "list_date")),
                maturity_date=_date_text(_pick(row, "maturity_date", "delist_date", "end_date")),
                coupon=_as_float(_pick(row, "coupon_rate", "par_value", default=None)),
                rating=str(_pick(row, "rating", "issue_rating")),
                source="tushare",
            )
            return ProviderResult(ok=True, data=info, meta={"api": "bond_basic", "raw": row})
        if action == "raw":
            api_name = str(params.get("api_name") or "").strip()
            if not api_name:
                raise ProviderError("raw 需要 api_name")
            rows = self._call(api_name, params.get("params") or {}, str(params.get("fields") or ""))
            return ProviderResult(ok=True, data=rows, meta={"api": api_name})
        raise ProviderError(f"Tushare 适配器不支持操作：{action}（可用：{'、'.join(self.actions)}）")


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# iFinD HTTP API (official, refresh token)
# ---------------------------------------------------------------------------
class IFindHTTPAdapter:
    id = "ifind_http"
    actions = ("raw", "snapshot")
    BASE = "https://quantapi.51ifind.com"

    def __init__(self, refresh_token: str | None = None, transport=None, base: str | None = None):
        self.refresh_token = refresh_token if refresh_token is not None else _env(
            "ifind_api_refresh_token", "IFIND_API_REFRESH_TOKEN", "IFIND_REFRESH_TOKEN"
        )
        self._transport = transport or (lambda url, payload, headers=None: _http_json(url, payload, headers))
        self.base = (base or _env("IFIND_HTTP_BASE") or self.BASE).rstrip("/")
        self._token: str | None = None

    @staticmethod
    def _check(data: Any) -> Any:
        if not isinstance(data, dict):
            raise ProviderError("iFinD 返回格式异常")
        code = data.get("errorcode", data.get("code"))
        if code not in (0, "0", None):
            raise ProviderError(f"iFinD 错误（code={code}）：{data.get('errmsg') or data.get('msg') or ''}")
        return data

    def access_token(self, force: bool = False) -> str:
        if self._token and not force:
            return self._token
        if not self.refresh_token:
            raise ProviderError("未配置 ifind_api_refresh_token")
        data = self._check(self._transport(f"{self.base}/api/v1/get_access_token", {"refresh_token": self.refresh_token}))
        payload = data.get("data") if isinstance(data.get("data"), dict) else data
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not token:
            raise ProviderError("iFinD 没有返回 access_token")
        self._token = str(token)
        return self._token

    def call(self, function: str, body: dict) -> Any:
        token = self.access_token()
        headers = {"access_token": token}
        data = self._check(self._transport(f"{self.base}/api/v1/{function}", body or {}, headers))
        return data

    def query(self, action: str, params: dict) -> ProviderResult:
        params = params or {}
        if action == "raw":
            fn = str(params.get("function") or "").strip()
            if not fn:
                raise ProviderError("raw 需要 function（官方 HTTP 手册中的函数名）")
            body = params.get("body") if isinstance(params.get("body"), dict) else {}
            data = self.call(fn, body)
            return ProviderResult(ok=True, data=data.get("tables", data.get("data", data)), meta={"function": fn})
        if action == "snapshot":
            codes = params.get("codes")
            if not codes:
                raise ProviderError("snapshot 需要 codes")
            if isinstance(codes, (list, tuple)):
                codes = ",".join(str(c) for c in codes)
            indicators = str(params.get("indicators") or "latest")
            data = self.call("real_time_quotation", {"codes": str(codes), "indicators": indicators})
            return ProviderResult(ok=True, data=data.get("tables", data.get("data", data)), meta={"function": "real_time_quotation"})
        raise ProviderError(f"iFinD HTTP 适配器不支持操作：{action}（可用：{'、'.join(self.actions)}）")


# ---------------------------------------------------------------------------
# Wind local SDK (WindPy)
# ---------------------------------------------------------------------------
class WindAdapter:
    id = "wind_sdk"
    actions = ("bond_info", "snapshot", "history")

    def __init__(self, sdk=None):
        self._sdk = sdk

    def _ensure(self):
        if self._sdk is not None:
            return self._sdk
        try:
            import WindPy as w  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"未安装 WindPy（需 Windows + Wind 终端）：{exc}") from None
        start = getattr(w, "start", None)
        if callable(start):
            res = start()
            if getattr(res, "ErrorCode", 0) != 0:
                raise ProviderError(f"Wind 启动失败：{getattr(res, 'Data', '')}")
        self._sdk = w
        return w

    def query(self, action: str, params: dict) -> ProviderResult:
        w = self._ensure()
        params = params or {}
        if action == "bond_info":
            code = str(params.get("code") or "").strip()
            if not code:
                raise ProviderError("缺少 code")
            fields = "sec_name,issuer,issue_date,maturity_date,couponrate,latestrating,bond_type"
            res = w.wss(code, fields)
            if getattr(res, "ErrorCode", 0) != 0:
                raise ProviderError(f"Wind wss 失败（ErrorCode={getattr(res, 'ErrorCode', '?')}）")
            data = getattr(res, "Data", []) or []
            vals = [col[0] if isinstance(col, (list, tuple)) and col else col for col in data]
            row = dict(zip(fields.split(","), vals))
            info = BondInfo(
                code=code, name=str(row.get("sec_name") or ""), kind=str(row.get("bond_type") or ""),
                issuer=str(row.get("issuer") or ""), issue_date=_date_text(row.get("issue_date")),
                maturity_date=_date_text(row.get("maturity_date")), coupon=_as_float(row.get("couponrate")),
                rating=str(row.get("latestrating") or ""), source="wind",
            )
            return ProviderResult(ok=True, data=info, meta={"sdk": "WindPy"})
        if action == "snapshot":
            codes = params.get("codes")
            if not codes:
                raise ProviderError("snapshot 需要 codes")
            if isinstance(codes, (list, tuple)):
                codes = ",".join(str(c) for c in codes)
            fields = "sec_name,close,ytm"
            res = w.wss(str(codes), fields)
            if getattr(res, "ErrorCode", 0) != 0:
                raise ProviderError(f"Wind wss 失败（ErrorCode={getattr(res, 'ErrorCode', '?')}）")
            data = getattr(res, "Data", []) or []
            rows = []
            count = len(codes.split(","))
            for i in range(count):
                rows.append({
                    "code": codes.split(",")[i],
                    "name": (data[0][i] if len(data) > 0 and i < len(data[0]) else ""),
                    "price": _as_float(data[1][i] if len(data) > 1 and i < len(data[1]) else None),
                    "yield_pct": _as_float(data[2][i] if len(data) > 2 and i < len(data[2]) else None),
                })
            return ProviderResult(ok=True, data=rows)
        if action == "history":
            code = str(params.get("code") or "").strip()
            start = str(params.get("start") or "").strip()
            end = str(params.get("end") or "").strip()
            if not (code and start and end):
                raise ProviderError("history 需要 code、start、end")
            res = w.wsd(code, "close", start, end, "")
            if getattr(res, "ErrorCode", 0) != 0:
                raise ProviderError(f"Wind wsd 失败（ErrorCode={getattr(res, 'ErrorCode', '?')}）")
            times = getattr(res, "Times", []) or []
            data = getattr(res, "Data", []) or []
            values = data[0] if data else []
            rows = [{"date": _date_text(t), "close": _as_float(values[i] if i < len(values) else None)} for i, t in enumerate(times)]
            return ProviderResult(ok=True, data=rows)
        raise ProviderError(f"Wind 适配器不支持操作：{action}（可用：{'、'.join(self.actions)}）")


# ---------------------------------------------------------------------------
# Eastmoney Choice (EmQuantAPI)
# ---------------------------------------------------------------------------
class ChoiceAdapter:
    id = "choice_api"
    actions = ("bond_info", "snapshot")

    def __init__(self, sdk=None):
        self._sdk = sdk

    def _ensure(self):
        if self._sdk is not None:
            return self._sdk
        try:
            import EmQuantAPI as c  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"未安装 EmQuantAPI（Choice 终端配套）：{exc}") from None
        start = getattr(c, "start", None)
        if callable(start):
            try:
                start()
            except Exception as exc:  # noqa: BLE001
                raise ProviderError(f"Choice 启动失败：{exc}") from None
        self._sdk = c
        return c

    @staticmethod
    def _rows(res) -> list[dict]:
        if getattr(res, "ErrorCode", 0) not in (0, None):
            raise ProviderError(f"Choice 失败（ErrorCode={getattr(res, 'ErrorCode', '?')}）：{getattr(res, 'ErrorMsg', '')}")
        data = getattr(res, "Data", res)
        rows: list[dict] = []
        if isinstance(data, dict):
            for value in data.values():
                if isinstance(value, dict):
                    rows.append(value)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            rows.append(item)
        elif isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    rows.append(item)
        return rows

    def query(self, action: str, params: dict) -> ProviderResult:
        c = self._ensure()
        params = params or {}
        if action == "bond_info":
            code = str(params.get("code") or "").strip()
            if not code:
                raise ProviderError("缺少 code")
            res = c.css(code, "SECURITYNAME,ISSUER,ISSUEDATE,MATURITYDATE,COUPONRATE,LATESTRATING,BONDTYPE", "")
            rows = self._rows(res)
            if not rows:
                raise ProviderError(f"Choice 未返回 {code} 的数据")
            row = rows[0]
            info = BondInfo(
                code=code, name=str(_pick(row, "SECURITYNAME")), kind=str(_pick(row, "BONDTYPE")),
                issuer=str(_pick(row, "ISSUER")), issue_date=_date_text(_pick(row, "ISSUEDATE")),
                maturity_date=_date_text(_pick(row, "MATURITYDATE")), coupon=_as_float(_pick(row, "COUPONRATE")),
                rating=str(_pick(row, "LATESTRATING")), source="choice",
            )
            return ProviderResult(ok=True, data=info, meta={"sdk": "EmQuantAPI"})
        if action == "snapshot":
            codes = params.get("codes")
            if not codes:
                raise ProviderError("snapshot 需要 codes")
            if isinstance(codes, (list, tuple)):
                codes = ",".join(str(c) for c in codes)
            res = c.css(str(codes), "SECURITYNAME,CLOSE,YTM", "")
            return ProviderResult(ok=True, data=self._rows(res))
        raise ProviderError(f"Choice 适配器不支持操作：{action}（可用：{'、'.join(self.actions)}）")


# ---------------------------------------------------------------------------
# AKShare (optional open-source library)
# ---------------------------------------------------------------------------
class AkShareAdapter:
    id = "akshare"
    actions = ("yield_curve", "raw")

    def __init__(self, sdk=None):
        self._sdk = sdk

    def _ensure(self):
        if self._sdk is not None:
            return self._sdk
        try:
            import akshare as ak  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"未安装 akshare：{exc}") from None
        self._sdk = ak
        return ak

    @staticmethod
    def _to_rows(data: Any) -> list[dict]:
        if data is None:
            return []
        if isinstance(data, list):
            return [r for r in data if isinstance(r, dict)]
        to_dict = getattr(data, "to_dict", None)
        if callable(to_dict):
            try:
                return [dict((str(k), v) for k, v in r.items()) for r in to_dict("records")]
            except Exception:  # noqa: BLE001
                return []
        return []

    def query(self, action: str, params: dict) -> ProviderResult:
        ak = self._ensure()
        params = params or {}
        if action == "yield_curve":
            fn = getattr(ak, "bond_china_yield", None)
            if not callable(fn):
                raise ProviderError("当前 akshare 版本没有 bond_china_yield")
            rows = self._to_rows(fn(start_date=str(params.get("start") or "20240101"), end_date=str(params.get("end") or "20241231")))
            if len(rows) > 2000:
                rows = rows[:2000]
            return ProviderResult(ok=True, data=rows, meta={"api": "bond_china_yield"})
        if action == "raw":
            fn_name = str(params.get("function") or "").strip()
            fn = getattr(ak, fn_name, None)
            if not callable(fn):
                raise ProviderError(f"akshare 没有函数 {fn_name}")
            kwargs = params.get("params") if isinstance(params.get("params"), dict) else {}
            return ProviderResult(ok=True, data=self._to_rows(fn(**kwargs)), meta={"api": fn_name})
        raise ProviderError(f"AKShare 适配器不支持操作：{action}（可用：{'、'.join(self.actions)}）")


# ---------------------------------------------------------------------------
# registry / dispatcher
# ---------------------------------------------------------------------------
_ADAPTERS = {
    "tushare": TushareAdapter,
    "ifind_http": IFindHTTPAdapter,
    "wind_sdk": WindAdapter,
    "choice_api": ChoiceAdapter,
    "akshare": AkShareAdapter,
}


def create_adapter(provider_id: str):
    cls = _ADAPTERS.get(provider_id)
    if cls is None:
        raise ProviderError(f"数据源 {provider_id} 没有可调用的适配器（本地手工/公开网页/内部 API 等暂不提供查询）")
    return cls()


def query_provider(provider_id: str, action: str, params: dict | None = None) -> ProviderResult:
    try:
        adapter = create_adapter(provider_id)
        result = adapter.query(str(action or ""), params if isinstance(params, dict) else {})
        if isinstance(result, ProviderResult):
            return result
        return ProviderResult(ok=True, data=result)
    except ProviderError as exc:
        return ProviderResult(ok=False, error=str(exc))
    except Exception as exc:  # noqa: BLE001
        return ProviderResult(ok=False, error=f"{type(exc).__name__}: {exc}")
