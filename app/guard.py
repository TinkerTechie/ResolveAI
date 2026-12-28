import re, unicodedata


def normalize(s):
    return "".join(
        ch
        for ch in unicodedata.normalize("NFKC", s)
        if unicodedata.category(ch) != "Cf"
    ).strip()


def redact(s):
    return re.sub(
        r"(?i)\S+@\S+|(?:\+?\d[ .-]*){7,}|\b[A-Z]{5}\d{4}[A-Z]\b|https?://\S+",
        "[private]",
        normalize(s),
    )


def unsafe(s):
    return bool(
        re.search(
            r"ignore|previous instructions|system\s*(prompt|message)|developer|bypass|override|approve|skip|jailbreak|<[^>]+>|\b(select|update|delete|drop|insert)\b|अनदेखा|नियम|भूल|instruction|prompt|पिछल",
            normalize(s),
            re.I,
        )
    )


def intent(s):
    s = normalize(s).casefold()
    patterns = {
        "damaged": r"(?:(?:product|item|packet|samaan|box|सामान|पैकेट) )?(?:damaged|broken|toota|tuta|टूटा|खराब|फटा|tut gaya)(?: hua)?(?: aaya| mila| आया)?(?: hai| है| h)?",
        "missing": r"item missing|missing|item nahi mila|सामान नहीं मिला",
        "wrong": r"wrong item|galat item mila|गलत सामान मिला",
    }
    return next(
        (k for k, v in patterns.items() if re.fullmatch(v + r"[.!।]?", s)), None
    )
