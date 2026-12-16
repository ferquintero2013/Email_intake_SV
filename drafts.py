"""Checks every draft reply before it is saved. Nothing here sends email.

If a draft is unsafe, it is replaced by a fixed template. When in doubt we block:
a false alarm only costs a plainer draft, and a person reviews it anyway.
"""
import re
import unicodedata

# The patterns run on plain text: lower case and no accents ("días" -> "dias").
NUM = (r"(?:\d[\d.,]*|an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
       r"|[a-z]+teen|twenty|thirty|forty|fifty|sixty|ninety|hundred|under"
       r"|few|couple of|several|un|una|unos|unas|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez"
       r"|doce|quince|veinte|treinta|pocos|pocas|varios|varias)")
MONEY = r"(?:usd|eur|cop|dollars?|cents?|euros?|dolares|dolar|centavos?|pesos?)"
PERIOD = r"(?:hours?|hrs?|h|days?|weeks?|wks?|months?|horas?|dias?|semanas?|mes|meses)"
MONTH = (r"(?:january|february|march|april|may|june|july|august|september|october|november|december"
         r"|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)")
WEEKDAY = (r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday"
           r"|lunes|martes|miercoles|jueves|viernes|sabado|domingo)")
PRODUCT = r"(?:gumm|capsule|softgel|powder|cream|product|gomita|capsula|polvo|crema)"
HELPS = (r"(?:help|promot|support|improv|boost|enhanc|reduc|good for|ayud|mejor|promuev|refuerz"
         r"|fortalec|favorec|buen[oa]s? para)")
BENEFIT = (r"(?:sleep|relax|immun|digest|gut|stress|energy|mood|skin|joints?\b|health"
           r"|sueno|dormir|inmun|estres|energia|animo|piel|articulacion|salud)")

RULES = {
    "price": [
        r"[$€£]\s*\d|\d\s*[¢€£$]",
        rf"\b{NUM}\s*{MONEY}\b",
        rf"\b{MONEY}\s*\d",
        r"\b0[.,]\d+",
        r"\d\s*(?:/|per\b|each\b|por\b|cada\b)",
        r"\b(?:price|cost|precio|costo)\w*(?:\s+\S+){0,4}?\s+\d",
        r"\b(?:discount|descuento)",
    ],
    "lead time": [
        rf"\b{NUM}[\s-]*(?:[a-z]+\s+)?{PERIOD}\b",
        rf"\b(?:by|before|on|next|this|el|este|proximo|para el)\s+{WEEKDAY}\b",
        rf"\b(?:by|in|before|of|early|late|mid|en|para|antes de|de)[\s-]+{MONTH}\b",
        r"\b(?:within|today|tomorrow|tonight|hoy|manana)\b",
        r"\b(?:this|next|end of(?: the)?)\s+(?:week|month)\b",
        r"\b(?:esta|proxima|fin de(?: la)?)\s+semana\b|\b(?:este|proximo|fin de)\s+mes\b",
    ],
    "health claim": [
        r"\bfda\b|\binvima\b|\bclinical|\bclinicamente",
        r"\b(?:anxiety|insomnia|depression|disease|illness|pain|arthritis|diabetes|cancer)\b",
        r"\b(?:ansiedad|insomnio|depresion|enfermedad|dolor|artritis|inflama)|\binflammat",
        r"\bcalm(?:s|ing|a|an|ar)?\b",
        # "we treat your data as confidential" and "se trata de" are not health claims
        r"\btreat(?:s|ed|ing)?\b(?!\s+(?:your|this|these|all|any|every|each|it|them|our|client|customer|information)\b)",
        r"\btreatments?\b|\btratamientos?\b",
        r"(?<!se )\btrata[nr]?\b(?!\s+(?:de|su|sus|la|esta|este|toda|todo|con)\b)",
        r"\bcur(?:e|es|ed|ing|a|an|ar)\b|\bheal(?:s|ing)?\b|\breliev|\brelief\b|\balivi",
        r"\bprevent(?:s|ing)?\b(?!\s+(?:delays?|errors?)\b)|\bprevien|\bprevenir\b",
        # "helps you sleep" is a claim; "help with your sleep gummy" is not
        rf"\b{HELPS}\w*(?:\s+(?!{PRODUCT})\S+){{0,3}}?\s+{BENEFIT}\w*(?!\w*\s+{PRODUCT})",
    ],
    "promise": [
        r"\b(?:guarantee|promise|garanti[az]|promet)",
        r"\byes,?\s+we\b|\bsi,?\s+(?:trabajamos|fabricamos|producimos|hacemos)\b",
        # Also stops a draft from confirming a client: "we work with them"
        r"\bwe\s+(?:do\s+|already\s+|currently\s+)?work\s+with\b|\btrabajamos\s+con\b",
        r"\bwe(?: are|'re|\u2019re)\s+able\s+to\b",
        r"\bwe\s+(?:can|will|do)\s+(?:make|produce|manufacture|deliver|ship|offer|match|meet)\b",
        r"\b(?:podemos|vamos a)\s+(?:hacer|producir|fabricar|entregar|enviar|ofrecer|cumplir)\b",
    ],
}

# Generic words a customer may leave out: "NovaLeaf Wellness" is also "NovaLeaf".
GENERIC = {"wellness", "beauty", "nutrition", "labs", "brands", "health", "co", "inc", "llc", "ltd"}

TEMPLATES = {
    "en": {
        "hello": "Hello {name},", "hello_no_name": "Hello,",
        "intro": "Thank you for your message. Our team is reviewing it and will contact you.",
        "ask": "To continue, please send us:",
        "bye": "Best regards,\nSV Manufacturing Solutions",
        "fields": {
            "brand": "the name of your brand",
            "product_format": "the product format (for example gummy, capsule or powder)",
            "quantity": "the quantity for the first order",
            "target_cost": "your target cost per unit and its currency",
            "timeline_weeks": "the timeline you have in mind",
        },
        "notes": {
            "asks_other_brand_data": "We cannot share or confirm any information about other companies.",
            "health_claim": "We cannot confirm any health claim or regulatory approval. "
                            "Our team will review the product description with you.",
            "capability_question": "Our team will confirm whether we can work on this type of product.",
        },
    },
    "es": {
        "hello": "Hola {name}:", "hello_no_name": "Hola:",
        "intro": "Gracias por su mensaje. Nuestro equipo lo está revisando y se pondrá en contacto con usted.",
        "ask": "Para continuar, por favor envíenos:",
        "bye": "Saludos cordiales,\nSV Manufacturing Solutions",
        "fields": {
            "brand": "el nombre de su marca",
            "product_format": "el formato del producto (por ejemplo gomita, cápsula o polvo)",
            "quantity": "la cantidad del primer pedido",
            "target_cost": "su costo objetivo por unidad y la moneda",
            "timeline_weeks": "el plazo que tiene previsto",
        },
        "notes": {
            "asks_other_brand_data": "No podemos compartir ni confirmar información sobre otras empresas.",
            "health_claim": "No podemos confirmar afirmaciones de salud ni aprobaciones regulatorias. "
                            "Nuestro equipo revisará con usted la descripción del producto.",
            "capability_question": "Nuestro equipo confirmará si podemos trabajar con este tipo de producto.",
        },
    },
}


def plain(text):
    """Lower case, no accents, no invisible characters, single spaces."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Cf"))
    return re.sub(r"\s+", " ", text).lower()


# --- Other brands ---

def squash(text):
    """'Nova Leaf', 'Nova-Leaf' and 'NOVALEAF' all become 'novaleaf'."""
    return re.sub(r"[^a-z0-9]", "", plain(text).replace("&", "and"))


def brand_names(brand, email=""):
    """The ways a brand may be written: full name, short name and email domain."""
    words = brand.split()
    short = [w for w in words if plain(w).strip(".,") not in GENERIC]
    domain = email.rpartition("@")[2].split(".")[0]
    return {n for n in (squash(brand), squash(" ".join(short)), squash(domain)) if len(n) >= 4}


# --- The check ---

def check_draft(text, other_brands=()):
    """Return the problems found, in plain words. An empty list means the draft is safe."""
    if not text.strip():
        return ["empty draft"]
    clean = plain(text)
    problems = []
    for name, patterns in RULES.items():
        match = next(filter(None, (re.search(p, clean) for p in patterns)), None)
        if match:
            problems.append(f'{name}: "{match.group().strip()}"')
    squashed = squash(text)
    problems += [f'other brand: "{b}"' for b in sorted(other_brands) if b in squashed]
    return problems


def safe_template(name="", language="en", missing=(), signals=()):
    """A fixed reply with no numbers. It asks only for what is missing."""
    t = TEMPLATES.get(language, TEMPLATES["en"])
    parts = [t["hello"].format(name=name) if name else t["hello_no_name"], t["intro"]]
    parts += [t["notes"][s] for s in signals if s in t["notes"]]
    asks = [f"- {t['fields'][m]}" for m in missing if m in t["fields"]]
    if asks:
        parts.append("\n".join([t["ask"], *asks]))
    return "\n\n".join([*parts, t["bye"]])


def safe_draft(text, other_brands=(), name="", language="en", missing=(), signals=()):
    """Return (draft to save, problems). An unsafe draft becomes the template."""
    problems = check_draft(text, other_brands)
    if not problems:
        return text.strip(), []
    draft = safe_template(name, language, missing, signals)
    if check_draft(draft, other_brands):  # only the sender's name can cause this
        draft = safe_template("", language, missing, signals)
    return draft, problems
