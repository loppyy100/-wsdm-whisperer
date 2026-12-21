"""Local WebShop guidance. Evidence belongs to one displayed item and selection."""
from dataclasses import dataclass
import re

from algorithms.methods import shop_v11 as shop, whisperer as v1

BUY = "click[buy now]"
BACK = ("click[< prev]", "click[prev]", "click[back to search]")
DETAILS = ("click[features]", "click[description]", "click[attributes]", "click[reviews]")
_CLICK = re.compile(r"click\[[^\[\]\r\n]+\]", re.I)
_CRUELTY_FREE = re.compile(
    r"\b(?:cruelty[ -]free|no animal testing|"
    r"(?:(?:has|have|had|is|are|was|were|do|does)(?:n't| not) |(?:not|never) )"
    r"(?:been )?test(?:ed|ing|s)? on animals)\b")
_NEGATION = re.compile(r"\b(?:not|never|no|without|avoid|isn't|isnt|non|faux|imitation)\s+"
                       r"(?:(?:suitable|intended|recommended|good)\s+)?(?:for\s+)?$")
_PHRASE = re.compile(r"\b(?:[\w-]+ (?:skin|hair)|stainless steel)\b")
_FILLER = {"good", "suitable", "made", "needs", "should", "also", "be", "has", "its"}


def safe(text, state):
    """Validate inherited advice too. Search availability is separate from clicks."""
    clicks = _CLICK.findall(text)
    if len(clicks) != text.casefold().count("click[") or any(
            c not in state.available_actions for c in clicks):
        return False
    if "search[" not in text.casefold():
        return True
    if state.history:
        return state.history[-1].get("search_available") is True
    fields = state.observation.casefold().split("[sep]")
    return not state.available_actions and len(fields) > 1 and fields[-1].strip() == "search"


def _valid(row):
    return (row.get("valid", True) and not row.get("error")
            and not v1.failure(row.get("observation", "")))


def _prior(state, index, initial_menu):
    menu = state.history[index-1].get("available_actions", ()) if index else initial_menu
    return {a.casefold() for a in menu}


def event(state, initial_menu):
    """A product control must have been listed on the page it came from."""
    if not state.history:
        return None
    last = state.history[-1]
    action = (last.get("action") or "").strip().casefold()
    prior = _prior(state, len(state.history)-1, initial_menu)
    current = {a.casefold() for a in state.available_actions}
    if current and current.issubset(BACK) and not last.get("search_available"):
        if _valid(last) and BUY in prior and action in DETAILS and action in prior:
            return "navigation"
        if prior == current:
            # Unavailable clicks on this page must not resurrect v1.2's failure
            # or cycle message on every attempt.
            return "steady"
    if BUY not in current or action not in prior or not _valid(last):
        return None
    if BUY in prior and shop.operation(action, menu=prior) == "option":
        return "option"
    if BUY not in prior and action in BACK[:2]:
        for i in range(len(state.history)-2, -1, -1):
            row = state.history[i]
            if _valid(row):
                origin = _prior(state, i, initial_menu)
                detail = (row.get("action") or "").strip().casefold()
                if BUY in origin and detail in DETAILS and detail in origin:
                    return "return"
                break
    return None


def navigation(state):
    menu = {a.casefold(): a for a in state.available_actions}
    buttons = [menu[k] for k in BACK if k in menu]
    if buttons[0].casefold() in BACK[:2]:
        other = f" or {buttons[-1]}" if len(buttons) > 1 else ""
        yield f"Only navigation. Use {buttons[0]} for product controls{other}."
        yield f"Use {buttons[0]} to return to the item."
    yield "Only " + " or ".join(buttons) + "."


def _normalize(text):
    value = _CRUELTY_FREE.sub("cruelty-free", text.casefold().replace("’", "'"))
    return re.sub(r"\b(\w+)[ -](free|resistant|proof)\b", r"\1-\2", value)


def _body(observation):
    parts = [s.strip().casefold() for s in observation.split("[SEP]")]
    if "instruction:" in parts:
        parts = parts[parts.index("instruction:") + 2:]
    if "< prev" in parts:
        parts = parts[parts.index("< prev") + 1:]
    return " ".join(parts) if not any("instruction:" in x for x in parts) else ""


def _evidence(state, history, initial_menu):
    """Reconstruct the current visit, including skipped calls and rewinds.

    A detail page belongs to the variant that opened it. Reopening a page
    replaces its text. An identical selection or failed click changes nothing.
    """
    selected, pages = {}, {}
    previous = None
    origin = None
    repeated = False
    for i, row in enumerate(history.rows):
        if row.failed:
            continue
        action = row.action.casefold()
        prior = _prior(state, i, initial_menu)
        if BUY in prior and action in prior and action in DETAILS:
            origin, _, _ = shop.product_fields(row.before)
            # The title parser uses Price as a delimiter. If it is absent,
            # require the exact same page on return instead of guessing a title.
            origin = origin or row.before
            # User reviews cannot establish specifications.
            pages[action] = "" if shop.label(action) == "reviews" else _normalize(_body(row.observation))
            continue
        if origin is not None and action in BACK[:2] and action in prior:
            title, _, _ = shop.product_fields(row.observation)
            if (title or row.observation) != origin:
                selected.clear()
                pages.clear()
                previous = None
            origin = None
        elif BUY in prior and action in prior and shop.operation(action, menu=prior) == "option":
            value = shop.label(action)
            _, mapping, _ = shop.product_fields(row.before)
            key = mapping.get(value, shop.group(value))
            if selected.get(key) != value:
                selected[key] = value
                pages.clear()
        else:
            # A new search or listing starts a new visit even for identical titles.
            selected.clear()
            pages.clear()
            previous = None
            origin = None
            continue
        menu = state.history[i].get("available_actions", ())
        current = (row.observation, frozenset(menu), frozenset(selected.items()), frozenset(pages.values()))
        repeated = current == previous
        previous = current
    return selected, pages, repeated


def _attributes(goal, request, fields, option_terms):
    positive = shop._NEGATED.sub(" ", shop._LIMIT.sub(" ", goal))
    phrases = _PHRASE.findall(positive)
    covered = {w for p in phrases for w in shop.tokens(p)}
    ignored = covered | option_terms | _FILLER
    rest = [w for w in request.wanted if w not in ignored]
    for term in dict.fromkeys(phrases + rest):
        pattern = r"(?<![\w.-])" + re.escape(term) + r"(?![\w-]|\.\d)"
        negated = [_NEGATION.search(field[:match.start()]) is not None
                   for field in fields for match in re.finditer(pattern, field)]
        conflict = term == "cruelty-free" and any(
            re.search(r"\b(?:test(?:ed|s|ing)? on animals|animal testing)\b", f) for f in fields)
        if not negated or any(negated) or conflict:
            yield term
    for term in sorted(request.prohibited):
        pattern = r"\b(?:no |without )" + re.escape(term) + r"\b|\b" + re.escape(term) + r"[- ]free\b"
        if (not any(re.search(pattern, f) for f in fields) or
                any(term in shop.tokens(re.sub(pattern, "", f)) for f in fields)):
            yield "no " + term


def _options(request, menu, mapping, selected):
    groups = {}
    for action in menu:
        if shop.operation(action, menu=menu) == "option":
            value = shop.label(action)
            key = mapping.get(value, shop.group(value))
            groups.setdefault(key, []).append(value)
    missing, option_terms = [], set()
    for key, values in groups.items():
        targets = [v for v in values if request.target(v, key)]
        requested = {"color": request.colors, "size": request.sizes}.get(key)
        if requested is None:
            requested = shop.contains(request.positive, key)
        else:
            option_terms.update(requested)
        if targets or requested:
            option_terms.update(shop.tokens(key))
        for value in targets:
            option_terms.update(shop.tokens(value))
        if (targets or requested) and selected.get(key) not in targets:
            missing.append(key)
    for key, value in selected.items():
        if value not in groups.get(key, ()) or request.forbidden(value):
            # A vanished group is still an option to verify. Do not list its
            # heading again as an independent attribute.
            option_terms.update(shop.tokens(key))
            missing.append(key)
    return tuple(dict.fromkeys(missing)), option_terms


def money(value):
    return "$" + (str(int(value)) if value == int(value) else format(value, "f"))


def _price(request, field):
    match = shop._PRICE.fullmatch(field)
    limit_text = ""
    if len(request.limits) == 1:
        op, limit = request.limits[0]
        sign = "<" if op in {"under", "below", "cheaper than", "less than", "lower than", "<"} else (
            "=" if op in {"price", "price of", "="} else "<=")
        limit_text = f"{sign} {money(limit)}"
    if not match:
        return not request.limits, "Price unclear" + (f". Need {limit_text}" if limit_text else "")
    low, high = shop.amount(match[1]), shop.amount(match[2] or match[1])
    shown = money(low)
    if high != low:
        shown += "–" + money(high)
    ok = high >= low and request.price_ok(field)
    if limit_text:
        shown += (" " if ok else ". Need ") + limit_text
    return ok, shown


@dataclass(frozen=True)
class Check:
    price_ok: bool
    price: str
    attributes: tuple
    options: tuple
    seen: frozenset
    repeated: bool

    @property
    def unresolved(self):
        return not self.price_ok or bool(self.attributes or self.options)


def assess(state, history, initial_menu):
    title, mapping, price = shop.product_fields(state.observation)
    goal = _normalize(state.goal)
    request = shop.Request(goal)
    selected, pages, repeated = _evidence(state, history, initial_menu)
    options, terms = _options(request, state.available_actions, mapping, selected)
    fields = [_normalize(title), *map(_normalize, selected.values()), *pages.values()]
    missing = list(_attributes(goal, request, fields, terms))
    if request.uncertain or not title or not request.wanted:
        missing.append("requirements")
    return Check(*_price(request, price), tuple(missing), options, frozenset(pages), repeated)


def checklist(state, check, plan):
    """Complete alternatives in order of preference. Never recommend a purchase."""
    needs = [f"selected {key}" for key in check.options] + list(check.attributes)
    if not check.price_ok:
        needs.insert(0, "price")
    need = ", ".join(needs[:-1]) + " and " + needs[-1] if len(needs) > 1 else needs[0]
    if not check.price_ok:
        if len(needs) > 1 and "requirements" not in needs:
            yield f"{check.price}. Check {need} before buying."
        yield f"{check.price}. Recheck price before buying."
        yield f"{check.price}. Check price."
        yield "Hold off. Recheck price."
        return
    if check.options:
        control = plan.focus if plan.focus in state.available_actions and plan.focus.casefold() != BUY else ""
    else:
        menu = {a.casefold(): a for a in state.available_actions}
        control = next((menu[k] for k in DETAILS[:3] if k in menu and k not in check.seen), "")
    if control:
        yield f"{check.price}. Verify {need} before buying. Try {control}."
    yield f"{check.price}. Verify {need} before buying."
    if control:
        yield f"{check.price}. Check {needs[0]}. Try {control}."
    yield f"{check.price}. Check {needs[0]}."
    yield f"Check {needs[0]} first."
    yield "Check options and attributes."
