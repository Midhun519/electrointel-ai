"""Extract candidate specification rows using PDF word positions."""
import re

NUMBER = re.compile(r"^[+−-]?\d+(?:\.\d+)?$")
HEADERS = {"parameter": "parameter", "symbol": "symbol", "conditions": "conditions",
           "min": "min", "minimum": "min", "typ": "typ", "typical": "typ",
           "max": "max", "maximum": "max", "unit": "unit", "units": "unit", "vcc": "supply"}

def word_rows(page):
    rows = []
    for word in sorted(page.get_text("words"), key=lambda w: ((w[1]+w[3])/2, w[0])):
        y = (word[1]+word[3])/2
        if not rows or abs(rows[-1][0]-y) > 3:
            rows.append((y, [word]))
        else:
            rows[-1][1].append(word)
    return [sorted(words, key=lambda w: w[0]) for _, words in rows]

def headers(words):
    columns = []
    for i, word in enumerate(words):
        token = word[4].strip(" .:").lower()
        if token == "test" and i+1 < len(words) and words[i+1][4].lower() == "conditions":
            columns.append((word[0], "conditions"))
        elif token == "conditions" and i and words[i-1][4].lower() == "test":
            continue
        elif token in HEADERS:
            columns.append((word[0], HEADERS[token]))
    return columns

def extract_tables(pdf):
    results = []
    for index, page in enumerate(pdf):
        text = page.get_text().lower()
        categories = [name for phrase, name in (("absolute maximum ratings", "absolute maximum"),
            ("recommended operating conditions", "recommended operating"),
            ("electrical characteristics", "electrical characteristics"),
            ("switching characteristics", "switching characteristics")) if phrase in text]
        category = categories[0] if len(categories) == 1 else "unknown"
        if not (re.search(r"\bmin(?:imum)?\b", text) and re.search(r"\bmax(?:imum)?\b", text) and "unit" in text):
            continue
        rows = word_rows(page)
        for row_index, words in enumerate(rows):
            columns = headers(words)
            labels = [label for _, label in columns]
            if "parameter" not in labels or "unit" not in labels:
                continue
            header_end = row_index
            for next_index in range(row_index+1, min(row_index+4, len(rows))):
                extra = headers(rows[next_index])
                if any(label in ("min", "typ", "max") for _, label in extra):
                    columns.extend(extra)
                    header_end = next_index
                else:
                    break
            if not any(label in ("min", "typ", "max") for _, label in columns):
                continue
            columns.sort()
            limit_columns = [(x, i) for i, (x, label) in enumerate(columns) if label in ("min", "typ", "max")]
            group_headers = {}
            if sum(label == "min" for _, label in columns) > 1:
                starts = [x for x, label in columns if label == "min"]
                for group, start in enumerate(starts):
                    end = starts[group+1] if group+1 < len(starts) else next((x for x,label in columns if label == "unit"), start+100)
                    group_words = [w[4] for w in words if start-5 <= w[0] < end-5]
                    temp = re.search(r"[−-]?\d+(?:\.\d+)?\s*°\s*C(?:\s*(?:to|–|-)\s*[−-]?\d+(?:\.\d+)?\s*°\s*C)?", " ".join(group_words), re.I)
                    if temp:
                        group_headers[start] = temp.group(0)
            for row in rows[header_end+1:header_end+26]:
                fields = [""] * len(columns)
                for word in row:
                    choices = [i for i,(x, label) in enumerate(columns) if x <= word[0]+(12 if label in ("min", "typ", "max") else 4)]
                    if choices:
                        col = choices[-1]
                        fields[col] = (fields[col]+" "+word[4]).strip()
                named = {label: fields[i] for i,(_,label) in enumerate(columns) if label not in ("min","typ","max")}
                if not named.get("parameter") or not re.fullmatch(r"[A-Za-zµμΩ°/%·−-]{1,16}", named.get("unit", "")):
                    continue
                for i, (_, limit) in enumerate(columns):
                    if limit in ("min","typ","max") and NUMBER.fullmatch(fields[i]):
                        group_start = next((x for x,label in reversed(columns[:i+1]) if label == "min"), None)
                        group = group_headers.get(group_start)
                        conditions = "; ".join(v for v in (named.get("conditions"),
                            ("Temperature: " + group) if group else None,
                            ("VCC: " + named["supply"]) if named.get("supply") else None) if v)
                        repeated = sum(label == limit for _, label in columns) > 1
                        results.append({"parameter": named["parameter"], "symbol": named.get("symbol"),
                            "value": fields[i], "unit": named["unit"], "limit": limit,
                            "conditions": conditions or None, "page": index+1,
                            "source": " | ".join(w[4] for w in row), "method": "table",
                            "column_position": i, "rating_category": category,
                            "ambiguous_header": repeated and not group})
    return results
