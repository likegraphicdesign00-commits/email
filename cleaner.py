import re
from dataclasses import dataclass, field
from typing import List, Tuple

# Correcciones comunes de dominios completos
DOMAIN_TYPOS = {
    "gmial.com": "gmail.com",
    "gamil.com": "gmail.com",
    "gnail.com": "gmail.com",
    "gmaill.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gmai.com": "gmail.com",
    "gmeil.com": "gmail.com",
    "gmail.con": "gmail.com",
    "gmail.cmo": "gmail.com",
    "gmail.ocm": "gmail.com",
    "gmail.vom": "gmail.com",
    "gmail.xom": "gmail.com",
    "gmail.cm": "gmail.com",
    "gmail.om": "gmail.com",
    "gmail.co": "gmail.com",
    "gmial.es": "gmail.es",
    "hotmial.com": "hotmail.com",
    "hotmal.com": "hotmail.com",
    "hotmaill.com": "hotmail.com",
    "hotamil.com": "hotmail.com",
    "hotmai.com": "hotmail.com",
    "hormail.com": "hotmail.com",
    "hotmail.con": "hotmail.com",
    "hotmail.cmo": "hotmail.com",
    "hotmail.cm": "hotmail.com",
    "hotmial.es": "hotmail.es",
    "hotmail.con.mx": "hotmail.com.mx",
    "outlok.com": "outlook.com",
    "outllok.com": "outlook.com",
    "outloo.com": "outlook.com",
    "oulook.com": "outlook.com",
    "outlook.con": "outlook.com",
    "outlook.cm": "outlook.com",
    "outlok.es": "outlook.es",
    "yaho.com": "yahoo.com",
    "yahooo.com": "yahoo.com",
    "yhoo.com": "yahoo.com",
    "yahoo.con": "yahoo.com",
    "yahoo.cm": "yahoo.com",
    "yaho.es": "yahoo.es",
    "iclod.com": "icloud.com",
    "icoud.com": "icloud.com",
    "icloud.con": "icloud.com",
    "livee.com": "live.com",
    "live.con": "live.com",
    "protonmial.com": "protonmail.com",
}

# Correcciones de extensiones (TLD) mal escritas al final del dominio
TLD_TYPOS = {
    "con": "com",
    "cmo": "com",
    "ocm": "com",
    "vom": "com",
    "xom": "com",
    "comm": "com",
    "coom": "com",
    "copm": "com",
    "cim": "com",
    "nett": "net",
    "ent": "net",
    "orgg": "org",
    "ogr": "org",
    "edd": "edu",
}

# Correcciones de sub-extensiones regionales (.con.mx -> .com.mx, etc.)
REGIONAL_COM_TYPOS = (
    (".con.mx", ".com.mx"),
    (".con.pe", ".com.pe"),
    (".con.co", ".com.co"),
    (".con.ar", ".com.ar"),
    (".con.ec", ".com.ec"),
    (".con.es", ".com.es"),
    (".cmo.mx", ".com.mx"),
    (".cmo.pe", ".com.pe"),
)

EMAIL_REGEX = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")


@dataclass
class CleanResult:
    total_raw: int = 0
    valid_unique: int = 0
    duplicates_removed: int = 0
    corrected_count: int = 0
    invalid_count: int = 0
    emails: List[str] = field(default_factory=list)
    corrected_items: List[Tuple[str, str]] = field(default_factory=list)
    invalid_items: List[str] = field(default_factory=list)


def _fix_domain(domain: str) -> str:
    domain = domain.strip(".").lower()
    for bad_ext, good_ext in REGIONAL_COM_TYPOS:
        if domain.endswith(bad_ext):
            domain = domain[: -len(bad_ext)] + good_ext
            break

    if domain in DOMAIN_TYPOS:
        return DOMAIN_TYPOS[domain]

    parts = domain.split(".")
    if len(parts) >= 2:
        tld = parts[-1]
        if tld in TLD_TYPOS:
            parts[-1] = TLD_TYPOS[tld]
            candidate = ".".join(parts)
            return DOMAIN_TYPOS.get(candidate, candidate)
    return domain


def _is_valid_email(email: str) -> bool:
    if not EMAIL_REGEX.match(email):
        return False
    local, domain = email.split("@", 1)
    if ".." in local or ".." in domain:
        return False
    if local.startswith(".") or local.endswith("."):
        return False
    if domain.startswith("-") or domain.endswith("-"):
        return False
    return True


def clean_email_list(raw_text: str) -> CleanResult:
    result = CleanResult()
    if not raw_text or not raw_text.strip():
        return result

    # Eliminar caracteres invisibles comunes al copiar desde Excel/web
    sanitized = (
        raw_text.replace("\ufeff", "")
        .replace("\u200b", "")
        .replace("\xa0", " ")
        .strip()
    )

    tokens = re.split(r"[\s,;\"'<>()\[\]]+", sanitized)
    seen = set()
    cleaned_emails: List[str] = []

    for token in tokens:
        token = token.strip()
        if not token:
            continue
        if token.lower().startswith("mailto:"):
            token = token[7:]
        if "@" not in token:
            continue

        result.total_raw += 1
        original = token.strip(".,;:!?\"'").lower()

        if original.count("@") != 1:
            result.invalid_count += 1
            result.invalid_items.append(original)
            continue

        local, domain = original.split("@", 1)
        fixed_domain = _fix_domain(domain)
        candidate = f"{local}@{fixed_domain}"

        if not _is_valid_email(candidate):
            result.invalid_count += 1
            result.invalid_items.append(original)
            continue

        if candidate != original:
            result.corrected_count += 1
            result.corrected_items.append((original, candidate))

        if candidate in seen:
            result.duplicates_removed += 1
            continue

        seen.add(candidate)
        cleaned_emails.append(candidate)

    cleaned_emails.sort()
    result.emails = cleaned_emails
    result.valid_unique = len(cleaned_emails)
    return result
