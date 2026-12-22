"""Rule-based text analysis for hotel reviews (English and Hinglish).

Every result can be traced to the words that produced it. For each review:

    clean_text()   removes the site's own text and says whether the review is in English
    analyse()      one row per theme (Rooms, Food, ...) with its tone and the words behind it,
                   plus the specific issues (slow service, bathroom smell, ...) the guest raised

A theme is Negative when at least one part of the review criticises it, even if the
rest praises it: the dashboard looks for pain points, so a complaint inside a happy
review still counts.
"""
from __future__ import annotations

import re

# ------------------------------------------------------------------ opinion words
POSITIVE = {
    "good": .5, "great": .7, "nice": .5, "best": .8, "awesome": .8, "amazing": .8, "excellent": .9, "beautiful": .7,
    "beautifully": .7, "lovely": .7, "wonderful": .8, "perfect": .9, "perfectly": .8, "fantastic": .9, "superb": .9,
    "outstanding": .9, "brilliant": .8, "love": .8, "loved": .8, "enjoy": .5, "enjoyed": .6, "enjoyable": .6,
    "clean": .5, "friendly": .6, "helpful": .6, "polite": .6, "courteous": .6, "warm": .4, "delicious": .8, "tasty": .7,
    "yummy": .7, "peaceful": .6, "relaxing": .6, "relaxed": .5, "serene": .6, "calm": .4, "quiet": .4, "comfortable": .5,
    "comfy": .5, "cozy": .5, "cosy": .5, "spacious": .5, "recommend": .6, "recommended": .6, "worth": .5, "pleasant": .5,
    "memorable": .7, "stunning": .8, "gorgeous": .8, "magical": .8, "paradise": .8, "heaven": .8, "happy": .6,
    "satisfied": .5, "well": .2, "decent": .3, "fine": .2, "prompt": .4, "promptly": .4, "attentive": .6,
    "hospitable": .7, "maintained": .4, "romantic": .5, "luxurious": .6, "fabulous": .8, "impressive": .6,
    "impressed": .6, "thanks": .3, "thank": .3, "cute": .5, "wow": .7, "fresh": .4, "exceptional": .9, "special": .4,
    "incredible": .8, "welcoming": .6, "smooth": .5, "seamless": .6, "professional": .5, "delightful": .7, "kind": .5,
    "caring": .6, "spotless": .8, "immaculate": .8, "exceeded": .7, "unforgettable": .8, "superbly": .8, "neat": .4,
    "affordable": .4, "convenient": .4, "top": .3, "notch": .4, "easy": .3, "scenic": .5, "variety": .3,
    "accha": .5, "acha": .5, "achha": .5, "badhiya": .7, "badiya": .7, "mast": .7, "sundar": .7, "zabardast": .8,
    "shandar": .8, "shaandaar": .8, "khoobsurat": .8, "mazedaar": .7,
}
NEGATIVE = {
    "bad": -.6, "poor": -.6, "poorly": -.6, "worst": -.9, "worse": -.7, "terrible": -.9, "horrible": -.9, "awful": -.9,
    "pathetic": -.9, "disgusting": -.9, "disappointing": -.7, "disappointed": -.7, "disappointment": -.7, "dirty": -.7,
    "unclean": -.7, "filthy": -.9, "smelly": -.7, "smell": -.4, "smelled": -.4, "smells": -.4, "stink": -.7,
    "stinky": -.7, "stains": -.5, "stained": -.5, "rude": -.8, "slow": -.5, "delay": -.4, "delayed": -.4, "delays": -.4,
    "noisy": -.6, "loud": -.4, "overpriced": -.7, "expensive": -.4, "costly": -.4, "average": -.35,
    "mediocre": -.5, "tiny": -.4, "dated": -.4, "outdated": -.5, "worn": -.4, "torn": -.6, "broken": -.6, "damaged": -.5,
    "leaking": -.6, "leakage": -.6, "leak": -.5, "mosquito": -.4, "mosquitoes": -.4, "mosquitos": -.4, "insects": -.5,
    "cockroach": -.8, "cockroaches": -.8, "rats": -.8, "bedbugs": -.9, "bugs": -.6, "unhygienic": -.8,
    "unprofessional": -.7, "careless": -.6, "waste": -.7, "avoid": -.6, "problem": -.4, "problems": -.4, "issue": -.4,
    "issues": -.4, "complaint": -.4, "complaints": -.4, "uncomfortable": -.6, "cramped": -.5, "congested": -.5,
    "overrated": -.6, "useless": -.7, "sad": -.5, "sadly": -.4, "unfortunately": -.4, "lacking": -.5, "lacked": -.5,
    "lacks": -.5, "lack": -.5, "crowded": -.4, "scam": -.9, "cheated": -.9, "fraud": -.9, "nightmare": -.9, "hate": -.8,
    "hated": -.8, "unacceptable": -.9, "unpleasant": -.7, "inconvenient": -.6, "inconvenience": -.5, "tasteless": -.8,
    "stale": -.7, "bland": -.5, "undercooked": -.6, "misleading": -.7, "ridiculous": -.7, "chaos": -.7, "chaotic": -.6,
    "ignored": -.6, "refused": -.6, "indifferent": -.6, "unresponsive": -.6, "inattentive": -.6, "untrained": -.5,
    "arrogant": -.8, "annoying": -.5, "annoyed": -.5, "frustrating": -.6, "frustrated": -.6, "unhappy": -.6,
    "suffocating": -.7, "dusty": -.5, "disturbing": -.5, "disturbed": -.5, "disturbance": -.5, "irritating": -.5,
    "regret": -.6, "unsafe": -.7, "shabby": -.6, "neglected": -.5, "inedible": -.9, "messy": -.5, "hassle": -.4,
    "bekar": -.7, "bekaar": -.7, "bakwas": -.9, "bakwaas": -.9, "ghatiya": -.9, "kharab": -.7, "ganda": -.7,
    "mehenga": -.4, "mehnga": -.4, "choti": -.3,
}
LEXICON = {**POSITIVE, **NEGATIVE}
NEGATORS = {"not", "no", "never", "dont", "don't", "didn't", "didnt", "doesn't", "wasn't", "wasnt", "isn't", "isnt",
            "aren't", "weren't", "without", "hardly", "nothing", "neither", "nor", "zero", "can't", "couldn't",
            "far"}                                       # "far from perfect"
POST_NEGATORS = {"nahi", "nahin", "nai", "nhi"}         # "accha nahi": Hindi puts the negation after the word
BOOSTERS = {"very": 1.3, "really": 1.2, "so": 1.2, "extremely": 1.5, "too": 1.2, "super": 1.3, "highly": 1.3,
            "absolutely": 1.4, "bahut": 1.3, "bohot": 1.3, "most": 1.2, "quite": 1.1}

# Phrases whose words mislead: scored as a whole, then taken out before counting words.
PHRASES = [
    (r"\b(no|not a single|without (any|a)|zero|never (had )?an?y?|didn'?t (have|face|find) (any|a)) (\w+ )?"
     r"(issues?|problems?|complaints?|hassles?|noise|delays?|disturbance|inconvenience|mosquito\w*|smell|regrets?)\b", .4),
    (r"\bnoise level[: ]*(is |was )?(zero|low|minimal|extremely silent)\b", .4),
    (r"\b(hassle|trouble|noise|stress|issue)[- ]?free\b", .5),
    (r"\bout of (their|his|her|the|its) way\b", .7),
    (r"\bno compromise\b", .5),
    (r"\b(no|without) (extra|additional) (cost|charges?)\b", .4),
    (r"\bno fault of\b", 0),
    (r"\b(can'?t|cannot|couldn'?t|can not|nothing to) (fault|complain)\w*\b", .6),
    (r"\bnever (disappoints?|let \w+ down|fails?)\b", .6),
    (r"\bnever (experienced|seen|felt)( \w+){0,3} before\b", .5),
    (r"\b(can'?t|couldn'?t|could not) (have )?(ask|asked|be|been|get|gotten) (for )?(any )?(better|more|nicer)\b", .8),
    (r"\b(not|isn'?t|wasn'?t|weren'?t|without being|never) (too |very |so |that |at all )?(loud|noisy|crowded|expensive|costly|far|bad)\b", .4),
    (r"\b(can'?t|cannot|couldn'?t) (recommend|thank|praise)( \w+){0,4} enough\b", .8),
    (r"\b(don'?t|do not|never) (miss|hesitate|want(ed)? to leave)\b", .6),
    (r"\b(wait|looking forward) to (come|go|visit|return|be) (back|again)\b", .6),
    (r"\bissues? (was|were|got|is) (\w+ )?(resolved|solved|fixed|sorted)\b", .3),
    (r"\b(not|isn'?t|wasn'?t|nothing) (up to|upto) (the )?(mark|par|standards?|expectations?)\b", -.7),
    (r"\b(below|under) (the )?(average|par|expectations?|standards?)\b", -.7),
    (r"\b(could|can|should|needs? to|must|has to|have to) (be |have been )?(a (bit|little) )?(much |more )?"
     r"(better|improved?|improvement|cleaner|warmer|faster|quicker|bigger)\b", -.4),
    (r"\bneeds? (some |a (bit|lot) of |urgent |better |more |proper )?(improvement|attention|maintenance|renovation|repairs?|cleaning|upgrade|upgrading|training)\b", -.5),
    (r"\broom for improvement\b", -.4),
    (r"\b(not|n'?t|never|stopped|wasn'?t|isn'?t|doesn'?t) (\w+ )?(work|working|functional|functioning|clean(ed)?|provided|available|replenish(ed)?|refill(ed)?|respond(ed)?|bother(ed)?)\b", -.6),
    (r"\bnon[- ]?(functional|working)\b", -.6),
    (r"\bno (hot |running |drinking )?(water|electricity|power|response|kettle|towels?|soap|toiletries|staff|help|privacy|sound ?proofing|housekeeping|wifi|wi-fi|one (to|came|was))\b", -.6),
    (r"\b(waste of|not worth|isn'?t worth|never worth|wasn'?t worth)( \w+){0,4}\b", -.8),
    (r"\bnot value for money\b", -.8),
    (r"\b(not|never|wouldn'?t|don'?t|won'?t|can'?t) (\w+ )?(recommend\w*|return|come back|book|stay here)\b", -.8),
    (r"\bslow(ed|ing)? down\b|\bless (crowded|noisy)\b", .3),
    (r"\b(limited|few|fewer|very less|no) (\w+ )?(options?|variety|choices?|vegetarian|veg)\b", -.4),
    (r"\bhad to (wait|ask|call|request|remind|chase|follow)\b", -.4),
    (r"\b(waited|waiting) (for )?(over |almost |around |more than |nearly )?(an?|\d+|one|two|three|half) ?(hours?|hrs?|mins?|minutes?|an hour)\b", -.6),
    (r"\b(after|despite) (multiple|several|repeated|many|constant) (\w+ )?(calls?|requests?|reminders?|follow[- ]?ups?|times|complaints?)\b", -.6),
    (r"\b(extra|additional|hidden|unnecessary) (charges?|charged|fees?|cost)\b", -.5),
    (r"\bpower (cuts?|outages?|failures?)\b", -.5),
    (r"\bthin walls?\b|\bwalls (are|were) (\w+ )?(\w+ )?thin\b", -.5),
]
PHRASES = [(re.compile(p, re.I), s) for p, s in PHRASES]

_TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?")
_CLAUSE = re.compile(r"[.!?;\n•]+|\s[-–—]\s|\b(?:but|however|though|although|lekin|except|whereas|yet)\b", re.I)


def _norm(text: str) -> str:
    return text.replace("’", "'").replace("‘", "'").replace("`", "'")


def score(fragment: str) -> tuple[float, int]:
    """Average opinion (-1 to 1) of a piece of text and how many opinion words it has."""
    total, hits, rest = 0.0, 0, fragment
    for rx, s in PHRASES:
        rest, n = rx.subn(" | ", rest)
        total, hits = total + s * n, hits + n
    toks = _TOKEN.findall(rest.lower())
    for i, w in enumerate(toks):
        s = LEXICON.get(w)
        if s is None:
            continue
        if any(t in NEGATORS for t in toks[max(0, i - 3):i]) or any(t in POST_NEGATORS for t in toks[i + 1:i + 3]):
            s = -s * .8
        if i and toks[i - 1] in BOOSTERS:
            s *= BOOSTERS[toks[i - 1]]
        total, hits = total + s, hits + 1
    return (max(-1.0, min(1.0, total / hits)) if hits else 0.0), hits


# "Riva Beach Resort" is a name, not an opinion about the beach; "Booking.com" is a website.
_NAMES = re.compile(r"\b(beach (resorts?|hotels?|house)|beach (&|and) spa|resorts? (&|and) spa|booking\.com|make ?my ?trip)\b", re.I)
# An unhappy guest who just names one of these is complaining; naming the beach or the view often is not.
_NO_DEFAULT = {"Beach & Location", "Views & Ambience", "Pool & Spa", "Family & Kids"}


def clauses(text: str) -> list[str]:
    return [c.strip() for c in _CLAUSE.split(_NAMES.sub("resort", _norm(text))) if c and c.strip()]


# ------------------------------------------------------------------------ themes
THEMES: dict[str, list[str]] = {
    "Rooms & Cottages": ["room", "rooms", "cottage", "cottages", "villa", "villas", "chalet", "chalets", "suite", "suites",
                         "bed", "beds", "mattress", "pillow", "pillows", "bathroom", "bathrooms", "washroom", "washrooms",
                         "toilet", "shower", "balcony", "linen", "towel", "towels", "dorm", "dorms", "dormitory", "blanket"],
    "Food & Dining": ["food", "breakfast", "lunch", "dinner", "buffet", "restaurant", "meal", "meals", "menu", "dish",
                      "dishes", "cuisine", "chef", "seafood", "drinks", "cocktail", "cocktails", "coffee", "tea", "cafe"],
    "Staff & Service": ["staff", "service", "services", "hospitality", "manager", "waiter", "waiters", "reception",
                        "receptionist", "housekeeping", "management", "host", "hosts", "behaviour", "behavior", "front desk"],
    "Beach & Location": ["beach", "sea", "ocean", "location", "located", "sunset", "shore", "beachfront", "seaside",
                         "sea facing", "shack", "shacks", "road", "distance"],
    "Views & Ambience": ["view", "views", "ambience", "ambiance", "vibe", "vibes", "atmosphere", "decor", "greenery",
                         "garden", "interiors", "architecture"],
    "Pool & Spa": ["pool", "pools", "swimming", "spa", "massage", "jacuzzi", "sauna", "gym", "wellness"],
    "Cleanliness": ["clean", "cleaned", "cleaning", "cleanliness", "unclean", "dirty", "filthy", "hygiene", "hygienic",
                    "unhygienic", "smell", "smelly", "smelled", "stink", "mosquito", "mosquitoes", "mosquitos", "insects",
                    "cockroach", "cockroaches", "bugs", "bedbugs", "dust", "dusty", "stains", "stained"],
    "Repairs & Amenities": ["ac", "a/c", "air conditioning", "air conditioner", "hot water", "geyser", "wifi", "wi-fi",
                            "internet", "electricity", "power cut", "power cuts", "lift", "elevator", "tv", "fridge",
                            "kettle", "maintenance", "maintained", "renovation", "leak", "leaking", "leakage", "broken",
                            "tap", "flush", "amenities", "facilities", "plumbing", "not working"],
    "Price & Value": ["price", "prices", "priced", "pricing", "cost", "costly", "expensive", "overpriced", "value", "money",
                      "worth", "tariff", "charges", "charged", "budget", "cheap", "affordable", "bill", "billing"],
    "Family & Kids": ["kids", "kid", "children", "child", "toddler", "baby", "play area", "kids zone"],
    "Noise & Music": ["noise", "noisy", "loud", "music", "dj", "soundproof", "soundproofing", "sound proof"],
    "Check-in & Booking": ["check in", "check-in", "checkin", "checking in", "checkout", "check out", "check-out",
                           "booking process", "booking confirmation", "reservation", "refund",
                           "early check", "parking"],
}


def _any(words):
    return re.compile(r"(?<![a-z])(?:" + "|".join(sorted(map(re.escape, words), key=len, reverse=True)) + r")(?![a-z])", re.I)


_THEME_RX = {t: _any(w) for t, w in THEMES.items()}

# ------------------------------------------------------------------ specific issues
# name -> (theme, pattern that is a complaint on its own, words that count only in a critical sentence)
_N = r"(not|n't|no|never|without)"
ISSUES: dict[str, tuple[str, str | None, str | None]] = {
    "Rooms small or basic": ("Rooms & Cottages", r"rooms? (is|are|was|were) (\w+ )?(small|tiny|cramped|basic|dark|congested)|(small|tiny|cramped|congested|suffocating) rooms?", None),
    "Old or worn rooms": ("Rooms & Cottages", None, r"old|worn|torn|outdated|dated|peel\w*|shabby|furniture|renovat\w*|paint"),
    "Uncomfortable bed or linen": ("Rooms & Cottages", r"(hard|uncomfortable|sagging|thin) (bed|mattress|pillow)s?|(bed|mattress|pillow)s? (is|are|was|were) (\w+ )?(hard|uncomfortable|thin)", r"mattress|pillows?|blankets?|bed ?sheets?|linen"),
    "Bathroom problems": ("Rooms & Cottages", None, r"bathrooms?|washrooms?|toilets?|shower|flush|drain\w*"),
    "Food taste or quality": ("Food & Dining", r"tasteless|bland|undercooked|inedible|stale", r"food|taste|dinner|lunch|dish(es)?|quality of (the )?food"),
    "Breakfast": ("Food & Dining", r"limited (options|variety|choices?|breakfast)|(breakfast|buffet) (\w+ ){0,3}(limited|repetitive|same)", r"breakfast|buffet"),
    "Slow or missing service": ("Staff & Service", r"slow (service|response|staff)|service (\w+ ){0,3}slow|nobody (came|to)|no one (came|to|was|answered|picked)|had to (ask|call|request|remind|follow|chase)( \w+){0,3} (times|again|repeatedly|twice|multiple)|(waited|waiting)( \w+){0,4} (hours?|hrs?|minutes|mins)|took( \w+){0,3} hours?", r"slow|unresponsive|response|understaffed|short ?staffed|delay\w*|follow ?ups?"),
    "Rude or unhelpful staff": ("Staff & Service", r"rude(ly)?|unprofessional|arrogant|unhelpful|(not|n't|nor|least) (\w+ )?(helpful|courteous|friendly|polite|cooperative)|untrained|not trained|indifferent", r"attitude|behaviou?r|courtesy"),
    "Dirty rooms or poor housekeeping": ("Cleanliness", r"dirty|filthy|unclean|unhygienic|(not|n't|never) (\w+ )?(clean|cleaned|hygienic)|(dust|dirt) (everywhere|all over|under|on)", r"housekeeping|cleaning|cleanliness|hygiene|dust\w*|stain\w*"),
    "Bad smell or damp": ("Cleanliness", r"(bad|foul|awful|terrible|damp|musty|weird|sewage|strong) (smell|odou?r)|stink\w*|smelly|smell(s|ed)? (bad|of|like)|mou?ld\w*", r"smell\w*|odou?r|damp\w*"),
    "Insects or pests": ("Cleanliness", r"cockroach\w*|bed ?bugs?|rats?\b|lizards?|full of (mosquito\w*|insects|ants)", r"mosquito\w*|insects?|bugs|ants|flies"),
    "AC, power or hot water": ("Repairs & Amenities", r"no (hot|running) water|power (cuts?|outages?|failures?)|(ac|air ?con\w*|geyser|hot water|heater) (\w+ ){0,3}(not|n't|stopped|broken|leak\w*|noisy)|(not|n't) (cool|cooling)", r"\bac\b|a/c|air ?condition\w*|hot water|geyser|electricity|power|generator"),
    "Things broken or not maintained": ("Repairs & Amenities", r"(poorly|badly|not|n't) (\w+ )?maintained|leak(s|ing|age|ed)|out of order|non[- ]?functional|(tv|lift|lock|tap|fan|light|lights|door|fridge|kettle|pool) (\w+ ){0,2}(not|n't) (\w+ )?work\w*", r"broken|maintenance|repairs?|damaged|not working|maintained"),
    "Wi-Fi": ("Repairs & Amenities", r"(no|slow|poor|weak|bad|patchy) (wi-?fi|internet)|(wi-?fi|internet) (\w+ ){0,3}(not|n't|slow|poor|weak|bad|terrible)", r"wi-?fi|internet"),
    "Overpriced or poor value": ("Price & Value", r"over ?-?priced|not worth|n't worth|not value for money|(too|very|quite|bit|so) (expensive|costly|pricey)|waste of money|(expensive|costly|high|ridiculous) (food|prices?|rates?)", r"price\w*|expensive|costly|money|rates?"),
    "Extra charges or billing": ("Price & Value", r"(?<!no )(extra|additional|hidden) (charges?|charged|fees?|cost)|(overcharged|charged (us|me|extra|twice))|refus\w+ (to )?refund|no refund|billing (issue|error|problem)", r"refund|billing|\bbill\b|deposit|charged"),
    "Noise and loud music": ("Noise & Music", r"(too|very|so|extremely) (loud|noisy)|loud (music|noise|party|parties)|noisy|thin walls?|walls (\w+ ){1,3}thin|(no|poor|lack of) sound ?-?proof\w*|(not|n't) (\w+ )?(sleep|sound ?proof\w*)", r"noise|loud\w*|music|\bdj\b"),
    "Check-in, booking or room mix-ups": ("Check-in & Booking", r"(check ?-?in|checkin) (\w+ ){0,3}(delay\w*|late|slow|chaos|experience was (bad|poor))|different room|(early|late) check ?-?(in|out) (\w+ ){0,2}(denied|refused|not)|over ?booked", r"check ?-?in|check ?-?out|reservation|confirmation"),
    "Parking or access": ("Check-in & Booking", r"(no|limited|difficult) parking|(bad|narrow|dirty|poor|broken) (\w+ )?(road|access)", r"parking|road|access"),
    "Beach or location drawbacks": ("Beach & Location", r"(far|long (way|walk|distance)) from (the )?beach|(dirty|rocky|(?<!less )crowded) beach|no (direct )?beach access", r"beach|location|sea"),
    "Pool, spa or gym": ("Pool & Spa", r"pool (is|was) (\w+ )?(small|tiny|dirty|closed|crowded|cold)|(small|dirty|tiny) (swimming )?pool", r"pool|spa|gym|massage|jacuzzi"),
}
_FLAGS = re.I
ISSUE_THEME = {k: v[0] for k, v in ISSUES.items()}
_ISSUE_RX = {k: (re.compile(rf"(?<![a-z])(?:{a})(?![a-z])", _FLAGS) if a else None,
                 re.compile(rf"(?<![a-z])(?:{c})(?![a-z])", _FLAGS) if c else None) for k, (_, a, c) in ISSUES.items()}

NEG_CUT, POS_CUT = -.1, .1


def _tone(p: float) -> str:
    return "Negative" if p < NEG_CUT else "Positive" if p > POS_CUT else "Neutral"


def analyse(text: str, rating: float) -> tuple[list[dict], list[dict]]:
    """(theme rows, issue rows) of one review. At most one row per theme and per issue."""
    themes: dict[str, dict] = {}
    issues: dict[str, str] = {}
    unhappy = rating <= 2.5
    for clause in clauses(text):
        whole, whole_hits = score(clause)
        for part in [p.strip() for p in re.split(r",(?!\d)", clause) if p.strip()]:
            s, hits = score(part)
            if not hits:                      # "rooms, food and service were excellent": use the whole sentence
                s, hits = whole, whole_hits
            found = {t for t, rx in _THEME_RX.items() if rx.search(part)}
            implied = not hits and unhappy    # an unhappy guest naming something without an opinion word
            critical = s < NEG_CUT
            for name, (alone, needs_neg) in _ISSUE_RX.items():
                own = alone is not None and alone.search(part) and s <= .3
                if own or (critical and needs_neg is not None and needs_neg.search(part)):
                    issues.setdefault(name, part)
                    found.add(ISSUE_THEME[name])
                    themes.setdefault(ISSUE_THEME[name], {"scores": [], "neg": None})
                    if own and not critical:
                        t = themes[ISSUE_THEME[name]]
                        t["neg"] = t["neg"] or part
                        t["scores"].append(-.3)
            for t in found:
                d = themes.setdefault(t, {"scores": [], "neg": None})
                blame = critical or (implied and t not in _NO_DEFAULT)
                d["scores"].append(-.4 if implied and blame else s)
                if blame and d["neg"] is None:
                    d["neg"] = part
    t_rows = []
    for t, d in themes.items():
        pol = min(d["scores"]) if d["neg"] else sum(d["scores"]) / len(d["scores"])
        t_rows.append({"theme": t, "polarity": round(max(-1.0, min(1.0, pol)), 3),
                       "tone": "Negative" if d["neg"] else _tone(pol), "snippet": d["neg"] or ""})
    i_rows = [{"issue": k, "theme": ISSUE_THEME[k], "snippet": s} for k, s in issues.items()]
    return t_rows, i_rows


# ------------------------------------------------------------------ cleaning, labels
_TRANSLATE = re.compile(r"\s*Show translation\s*$")
_HELPFUL = re.compile(r"\n?\d+ (person|people) found this review helpful\.?\s*$")
_NON_LATIN = re.compile(r"[\u0370-\u1cff\u3040-\u9fff\uac00-\ud7af]")


def clean_text(raw) -> tuple[str, bool]:
    """(text without the site's own additions, is it in English/Hinglish). Booking.com marks
    foreign-language reviews with 'Show translation'; other scripts are recognised by their letters."""
    if not isinstance(raw, str):
        return "", True
    foreign = bool(_TRANSLATE.search(raw))
    t = _HELPFUL.sub("", _TRANSLATE.sub("", raw)).strip()
    letters = sum(c.isalpha() for c in t)
    if letters and len(_NON_LATIN.findall(t)) / letters > .3:
        foreign = True
    return t, not foreign


def sentiment(rating: float) -> str:
    """Label of the whole review, from the stars the guest chose."""
    return "Positive" if rating >= 4 else "Negative" if rating <= 2 else "Neutral"
