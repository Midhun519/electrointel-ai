"""Conservative extraction of explicit parameter/value statements from PDF text."""
import re

PARAMETER = re.compile(r"\b(?P<name>drain.to.source voltage|drain current|on.resistance|gate charge|supply voltage|input offset voltage|quiescent current|slew rate|gain bandwidth|clock frequency|input capacitance|propagation delay|operating temperature|VDS|VGS|RDS\(on\)|VDD|VCC|Qg)(?!\w)", re.I)
VALUE = re.compile(r"(?<![\w.])(?P<value>[+−-]?\d+(?:\.\d+)?)\s*(?P<unit>MHz|kHz|Hz|mV|µV|μV|V|mA|µA|μA|A|mΩ|Ω|mW|W|nC|pF|ns|µs|μs|ms|°C|V/µs|V/μs)(?![\w/])", re.I)
LABEL = re.compile(r"\b(min(?:imum)?|typ(?:ical)?|max(?:imum)?)\b", re.I)
CONDITION = re.compile(r"\b(?:at|when|test conditions?:)\s+([^;\n]{2,100})", re.I)

def extract_specifications(pages):
    results = []
    seen = set()
    for page in pages:
        for line in page["text"].splitlines():
            # Multiple assignments usually describe test conditions.
            if line.count("=") > 1:
                continue
            match = PARAMETER.search(line)
            if not match:
                continue
            tail = line[match.end():]
            condition = CONDITION.search(tail)
            value_text = tail[:condition.start()] if condition else tail
            for value in VALUE.finditer(value_text):
                prefix = value_text[:value.start()]
                # Skip unlabeled values following a different parameter or equation.
                label = re.search(r"\b(min(?:imum)?|typ(?:ical)?|max(?:imum)?)\s*[:=]?\s*$", prefix, re.I)
                if not label and not re.fullmatch(r"[\s:=–—-]*", prefix):
                    continue
                kind = label.group(1).lower() if label else ""
                kind = "min" if kind.startswith("min") else "typ" if kind.startswith("typ") else "max" if kind.startswith("max") else "unspecified"
                name = match.group("name")
                key = (page["page_number"], name.lower(), value.group("value"), value.group("unit"), kind)
                if key in seen:
                    continue
                seen.add(key)
                results.append({"parameter": name, "value": value.group("value"), "unit": value.group("unit"),
                                "limit": kind, "conditions": condition.group(1).strip() if condition else None,
                                "page": page["page_number"], "source": line[:500]})
    return results
