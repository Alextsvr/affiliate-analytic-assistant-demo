
# adaptive_ingest.py
from __future__ import annotations
import io, re, csv, typing as T
import pandas as pd
import numpy as np

try:
    import chardet  # type: ignore
except Exception:
    chardet = None

SEMANTIC_MAP: T.Dict[str, T.Set[str]] = {
    "date": {"date", "day", "report_date", "dt", "transaction_date"},
    "traffic_source": {"source", "traffic_source", "channel"},
    "geo": {"geo", "country", "location"},
    "campaign": {"campaign", "campaign_id", "ad_campaign"},
    "clicks": {"clicks", "click", "total_clicks"},
    "impressions": {"impressions", "impr", "views"},
    "spend": {"spend", "cost", "ad_cost"},
    "revenue": {"revenue", "rev", "income"},
    "profit": {"profit", "net_profit"},
    "roi": {"roi", "return_on_investment"},
    "conversions": {"conversions", "cv", "leads"},
    "deposits": {"deposits", "first_deposit", "ftd"},
    "withdrawals": {"withdrawals", "cashout"},
    "balance": {"balance", "wallet_balance"},
    "crypto": {"crypto", "token", "coin", "asset"},
    "rate": {"rate", "exchange_rate", "price"},
    "stake": {"stake", "bet_amount", "wager"},
    "win": {"win", "payout", "winning_amount"},
    "loss": {"loss", "lost_amount"},
}
CANONICAL_COLUMNS = list(SEMANTIC_MAP.keys())
ID_NAME_REGEX = re.compile(r"(?:^|_)(id|uuid|guid|user_id|account_id|campaign_id)$", flags=re.I)
POTENTIAL_DELIMITERS = [",", ";", "\t", "|", ":"]

def to_snake_case(name: str) -> str:
    if name is None:
        return ""
    name = re.sub(r"[^\w]+", " ", str(name))
    translit_map = {
        "А":"A","а":"a","Б":"B","б":"b","В":"V","в":"v","Г":"G","г":"g","Д":"D","д":"d",
        "Е":"E","е":"e","Ё":"E","ё":"e","Ж":"Zh","ж":"zh","З":"Z","з":"z","И":"I","и":"i",
        "Й":"Y","й":"y","К":"K","к":"k","Л":"L","л":"l","М":"M","м":"m","Н":"N","н":"n",
        "О":"O","о":"o","П":"P","п":"p","Р":"R","р":"r","С":"S","с":"s","Т":"T","т":"t",
        "У":"U","у":"u","Ф":"F","ф":"f","Х":"Kh","х":"kh","Ц":"Ts","ц":"ts","Ч":"Ch","ч":"ch",
        "Ш":"Sh","ш":"sh","Щ":"Sch","щ":"sch","Ы":"Y","ы":"y","Э":"E","э":"e","Ю":"Yu","ю":"yu",
        "Я":"Ya","я":"ya","Ь":"","ь":"","Ъ":"","ъ":""
    }
    name = "".join(translit_map.get(ch, ch) for ch in name)
    name = name.strip().lower()
    name = re.sub(r"\s+", "_", name)
    return name

def _detect_encoding(data: bytes) -> str:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if chardet is not None:
        g = chardet.detect(data or b"")
        if g and g.get("encoding"):
            return g["encoding"]
    for enc in ("utf-8","utf-8-sig","cp1251","latin1"):
        try:
            data.decode(enc)
            return enc
        except Exception:
            continue
    return "latin1"

def _detect_sep_and_skip(text: str):
    first = text.splitlines()[0] if text else ""
    if first.lower().startswith("sep="):
        sep = first.split("=",1)[1].strip() or ","
        return sep, 1
    snippet = "\n".join(text.splitlines()[:50])
    try:
        dial = csv.Sniffer().sniff(snippet, delimiters=",".join(POTENTIAL_DELIMITERS))
        return dial.delimiter, 0
    except Exception:
        counts = {d: snippet.count(d) for d in POTENTIAL_DELIMITERS}
        sep = max(counts, key=counts.get) if counts else ","
        return sep, 0

def _find_header_row(df: pd.DataFrame, max_scan: int = 10) -> int:
    best_row, best_score = 0, -1.0
    scan = min(max_scan, len(df))
    def labelish(x):
        if pd.isna(x): return False
        s = str(x).strip()
        if not s: return False
        if re.fullmatch(r"[+-]?(\d+([.,]\d+)?)", s): return False
        if re.search(r"\d{1,4}[-/\.]\d{1,2}[-/\.]\d{1,4}", s): return False
        return True
    for r in range(scan):
        row = df.iloc[r].tolist()
        non_empty = [v for v in row if str(v).strip() not in ("","nan","None")]
        label_like = sum(1 for v in row if labelish(v))
        score = 0.7*(len(non_empty)/max(1, df.shape[1])) + 0.3*(label_like/max(1, df.shape[1]))
        if score > best_score:
            best_score, best_row = score, r
    return best_row

def _trim_strings(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.columns:
        if pd.api.types.is_string_dtype(df[c]) or df[c].dtype == object:
            df[c] = df[c].astype("string").str.strip()
    return df

def _empty_to_nan(df: pd.DataFrame) -> pd.DataFrame:
    return df.replace({"": pd.NA, " ": pd.NA, "None": pd.NA, "nan": pd.NA})

def _is_date_series(s: pd.Series, min_ratio: float = 0.6) -> bool:
    parsed = pd.to_datetime(s, errors="coerce", dayfirst=True, infer_datetime_format=True)
    return parsed.notna().mean() >= min_ratio

def _is_numeric_like_series(s: pd.Series, min_ratio: float = 0.8) -> bool:
    if s.dtype.kind in "iuf": return True
    ss = s.astype(str).str.replace(r"[ \u00A0]", "", regex=True).str.replace(",", ".", regex=False)
    coerced = pd.to_numeric(ss, errors="coerce")
    return coerced.notna().mean() >= min_ratio

def _normalize_numeric_column(s: pd.Series) -> pd.Series:
    if s.dtype.kind in "iuf": return s
    ss = s.astype(str).str.replace(r"[ \u00A0]", "", regex=True).str.replace(",", ".", regex=False)
    out = pd.to_numeric(ss, errors="coerce")
    if out.dropna().shape[0] and (out.dropna() % 1 == 0).all():
        try:
            return out.astype("Int64")
        except Exception:
            return out
    return out

def _maybe_category(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
        return s
    n = s.dropna().nunique()
    if 2 <= n <= 50:
        try: return s.astype("category")
        except Exception: return s
    return s

def _semantic_rename(columns):
    mapping = {}
    taken = set()
    for c in columns:
        assigned = False
        for canon, syns in SEMANTIC_MAP.items():
            if c in syns and canon not in taken:
                mapping[c] = canon
                taken.add(canon)
                assigned = True
                break
        if not assigned:
            mapping[c] = c
    return mapping

def _ensure_canonical(df: pd.DataFrame) -> pd.DataFrame:
    for c in CANONICAL_COLUMNS:
        if c not in df.columns:
            df[c] = pd.Series([pd.NA]*len(df))
    return df

class AdaptiveDataLoader:
    def ingest(self, file_or_path) -> tuple[pd.DataFrame, dict]:
        meta = {"source_type": None, "encoding": None, "delimiter": None, "skiprows": 0, "header_row": None, "sheet_name": None, "error": None, "notes": []}
        try:
            if hasattr(file_or_path, "read"):
                raw = file_or_path.read()
            else:
                with open(str(file_or_path), "rb") as f:
                    raw = f.read()
            buf = io.BytesIO(raw)

            sig = buf.getvalue()[:8]
            if sig.startswith(b"PK") or sig.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"):
                meta["source_type"] = "excel"
                xls = pd.ExcelFile(buf)
                # pick sheet with max non-empty cells in first 50 rows
                best, best_score = None, -1
                for s in xls.sheet_names:
                    try:
                        tmp = xls.parse(sheet_name=s, header=None, nrows=50)
                        score = tmp.notna().sum().sum()
                        if score > best_score:
                            best, best_score = s, score
                    except Exception:
                        continue
                meta["sheet_name"] = best or xls.sheet_names[0]
                df_pre = xls.parse(sheet_name=meta["sheet_name"], header=None, nrows=50)
                hdr = _find_header_row(df_pre)
                meta["header_row"] = hdr
                df = xls.parse(sheet_name=meta["sheet_name"], header=hdr)
                meta["encoding"] = "n/a (Excel)"
                meta["delimiter"] = "n/a (Excel)"
            else:
                meta["source_type"] = "csv"
                enc = _detect_encoding(buf.getvalue())
                meta["encoding"] = enc
                text = buf.getvalue().decode(enc, errors="replace")
                sep, skip = _detect_sep_and_skip(text)
                meta["delimiter"] = sep or ","
                meta["skiprows"] = skip
                pre = pd.read_csv(io.StringIO(text), sep=meta["delimiter"], header=None, nrows=50, skiprows=skip or 0, engine="python")
                hdr = _find_header_row(pre)
                meta["header_row"] = hdr
                df = pd.read_csv(io.StringIO(text), sep=meta["delimiter"], header=hdr, skiprows=skip or 0, engine="python")

            # columns -> snake case
            df.columns = [to_snake_case(c) for c in df.columns]

            # trim + empty -> NaN
            df = _trim_strings(df)
            df = _empty_to_nan(df)

            # drop duplicates
            before = len(df)
            df = df.drop_duplicates()
            if len(df) < before:
                meta["notes"].append(f"dropped_duplicates: {before - len(df)}")

            # preserve id-like columns as strings
            for c in df.columns:
                if ID_NAME_REGEX.search(c):
                    df[c] = df[c].astype("string").str.strip()

            # dates
            date_candidates = []
            for c in df.columns:
                if c in SEMANTIC_MAP.get("date", set()) or _is_date_series(df[c]):
                    date_candidates.append(c)
            for c in date_candidates:
                try:
                    df[c] = pd.to_datetime(df[c], errors="coerce", dayfirst=True, infer_datetime_format=True)
                except Exception:
                    pass

            # numeric coercion if >=80% numeric-looking
            for c in df.columns:
                if ID_NAME_REGEX.search(c): 
                    continue
                if pd.api.types.is_datetime64_any_dtype(df[c]):
                    continue
                if _is_numeric_like_series(df[c], 0.8):
                    df[c] = _normalize_numeric_column(df[c])

            # low-cardinality to category
            for c in df.columns:
                df[c] = _maybe_category(df[c])

            # semantic rename + ensure canonical
            df = df.rename(columns=_semantic_rename(list(df.columns)))
            df = _ensure_canonical(df)

            # order: canonical first
            canonical_first = [c for c in CANONICAL_COLUMNS if c in df.columns]
            others = [c for c in df.columns if c not in canonical_first]
            df = df[canonical_first + others]

            return df, meta
        except Exception as e:
            meta["error"] = f"{type(e).__name__}: {e}"
            safe = pd.DataFrame({c: pd.Series(dtype="float") for c in CANONICAL_COLUMNS})
            return safe, meta
