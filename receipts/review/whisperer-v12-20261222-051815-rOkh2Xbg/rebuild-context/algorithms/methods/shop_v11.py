"""WebShop-specific evidence and controls, independent of the frozen v1 planner."""
from dataclasses import dataclass
from decimal import Decimal
import re

from algorithms.methods import whisperer as v1


_SCORE = re.compile(r"Your score \(min 0\.0, max 1\.0\)\s*\[SEP\]\s*"
                    r"([01](?:\.\d+)?)\s*\[SEP\]\s*Reward Details\b", re.I)
_BUTTONS = {"buy now": "buy", "description": "details", "features": "details",
            "reviews": "details", "attributes": "details", "back to search": "page",
            "< prev": "page", "prev": "page", "next": "page", "next >": "page"}


def reward(row):
    """Only the last observation of a terminal historical purchase is an outcome."""
    if row["actions"][-1].strip().casefold() != "click[buy now]":
        return None
    scores = _SCORE.findall(row["observations"][-1])
    if len(scores) != 1 or Decimal(scores[0]) > 1:
        return None
    return float(scores[0])


def label(action):
    return action[6:-1].casefold().strip() if action.casefold().startswith("click[") and action.endswith("]") else ""


def operation(action, before="", menu=()):
    value = label(action)
    if not value:
        return v1.operation(action)
    if value in _BUTTONS:
        return _BUTTONS[value]
    # Product controls take precedence over the shape of an ASIN-like option label.
    if (before.strip().casefold().endswith("buy now")
            or any(x.casefold() == "click[buy now]" for x in menu)):
        return "option"
    if re.fullmatch(r"[a-z0-9]{10}", value) and (
            re.search(r"\d", value) or "total results:" in before.casefold()):
        return "inspect"
    return "option"


_GROUPS = {"size", "size name", "color", "colour", "color name", "style", "style name",
           "flavor", "flavor name", "scent", "scent name", "fit type", "capacity", "pattern name",
           "model", "special size", "number of items", "item package quantity", "material type",
           "special size type", "team name", "digital storage capacity", "length range",
           "configuration", "item shape", "pack", "quantity", "pattern", "material", "offer type"}
_COLORS = set("black white blue green red orange yellow brown pink purple grey gray beige navy "
              "silver gold clear teal maroon violet ivory lavender olive tan cream khaki cyan "
              "magenta auburn copper turquoise burgundy coral lilac peach rose bronze".split())
_SHADES = set("light dark pale deep sky royal bright hot baby soft navy off pastel natural".split())
_SIZES = {"xxs", "xs", "s", "m", "l", "xl", "xxl", "xxxl", "small", "medium", "large",
          "x-large", "x-small", "xx-large", "extra large", "extra small"}


def tokens(text):
    # Keep decimals, units and contractions intact. "I'm" and "women's" are not sizes.
    return re.findall(r"\w+(?:[.'-]\w+)*", text.casefold().replace("’", "'"))


def group(value):
    if value in _COLORS or any(t in _COLORS for t in tokens(value)):
        return "color"
    if value in _SIZES or re.fullmatch(r"\d+(?:\.\d+)?(?:[a-z]+)?", value):
        return "size"
    return value


def product_fields(observation):
    """Discard the echoed instruction, navigation, price, menus and footer as title evidence."""
    parts = [part.strip().casefold() for part in observation.split("[SEP]")]
    if "instruction:" in parts:
        parts = parts[parts.index("instruction:") + 2:]
    if "< prev" in parts:
        parts = parts[parts.index("< prev") + 1:]
    for i, part in enumerate(parts):
        if part.startswith("price:"):
            if not i:
                return "", {}, part
            mapping, heading = {}, ""
            for field in parts[:i-1]:
                if field in _GROUPS:
                    heading = field.removesuffix(" name").replace("colour", "color")
                elif heading:
                    mapping[field] = heading
            return parts[i-1], mapping, part
    # Simple one-line product views. A bare instruction or menu never proves a match.
    if len(parts) == 1:
        title, sep, amount = parts[0].partition("price:")
        if sep and "instruction:" not in title:
            return title.strip(), {}, "price:" + amount
    return "", {}, ""


@dataclass(frozen=True)
class ShopAttempt(v1.Attempt):
    kind: str

    @property
    def op(self):
        return self.kind


class ShopHistory(v1.History):
    """A successful click changes the selected value even on an identical text page."""
    def __init__(self):
        super().__init__()
        self.selected = {}
        self.details = False

    def update(self, history):
        snap = []
        for i, r in enumerate(history):
            action = str(r.get("action") or "").strip()
            prior = history[i-1] if i else {}
            before = r.get("before", prior.get("observation", ""))
            obs = r.get("observation", "")
            failed = not r.get("valid", True) or bool(r.get("error")) or v1.failure(obs)
            op = operation(action, before, prior.get("available_actions", ()))
            snap.append(ShopAttempt(action, obs, failed, before, op))
        flags = set()
        if self.rows != snap[:len(self.rows)]:
            self.__init__()
            flags.add("rewind")
        for row in snap[len(self.rows):]:
            action = row.action.casefold()
            pair = action, row.observation
            # When a caller skips several turns, only the latest attempt can
            # justify a warning about the last action.
            flags.difference_update(("repeat", "loop", "invalid"))
            if row.op != "option":
                if pair in self.pairs:
                    flags.add("loop")
                if action in self.actions:
                    flags.add("repeat")
                self.pairs.add(pair)
                self.actions.add(action)
            if row.failed:
                flags.add("invalid")
                self.failed[row.before or row.observation].add(action)
            elif row.op == "option":
                value = label(action)
                _, mapping, _ = product_fields(row.before or row.observation)
                key = mapping.get(value, group(value))
                if self.selected.get(key) != value:
                    self.selected[key] = value
                    flags.add("option")
                self.failed.get(row.before, set()).discard(action)
            elif row.op == "details":
                self.details = True
            elif row.op == "page" and label(action) in {"< prev", "prev"} and self.details:
                self.details = False
            elif row.op in {"inspect", "page", "search"}:
                self.selected.clear()
                self.details = False
            self.rows.append(row)
        return flags


_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
_LIMIT = re.compile(
    rf"(?<!\w)(?:price\s+)?(?P<op>no more than|not more than|not over|at most|up to|lower than|less than|"
    rf"cheaper than|under|below|within|no higher than|maximum(?: price)?|budget(?: of)?|"
    rf"price(?: of)?|<=|<|=)\s*[:=]?\s*\$?\s*(?P<n>{_AMOUNT})(?!\w|\.\d)"
    rf"(?:\s*(?:dollars?|usd)\b)?", re.I)
_PRICE = re.compile(rf"price:\s*\$?\s*({_AMOUNT})(?:\s*(?:to|[-–])\s*\$?\s*({_AMOUNT}))?"
                    r"(?:\s*(?:dollars?|usd))?")
_NEGATED = re.compile(r"\b(?:not|no|without|avoid|except|excluding|exclude|anything but|don't want)"
                      r"\s+(.+?)(?=[,;!]|\.(?!\d)|\s+but\s+|$)", re.I)
_FILLER = set("a an the i'm i am buy need want looking find give show interested buying some that's "
              "is are for of which have with that me my in on product size sized color colour "
              "option options and or only please would like to".split())


def amount(text):
    return Decimal(text.replace(",", ""))


def contains(text, value):
    """Match contiguous whole tokens so 8, 8.5, 18 and 8oz stay distinct."""
    needle = tokens(value)
    if not needle:
        return False
    for i in range(len(text) - len(needle) + 1):
        if text[i:i+len(needle)] != needle:
            continue
        if i and ((value in _COLORS and text[i-1] in _SHADES) or
                  (value in _SIZES and text[i-1] == "extra")):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", value) and i+1 < len(text) and text[i+1] in {
                "pack", "packs", "pieces", "pcs", "inch", "inches", "ounce", "ounces", "oz", "ml", "cm", "ft"}:
            continue
        return True
    return False


class Request:
    def __init__(self, goal):
        text = goal.casefold()
        self.limits = [(m["op"], amount(m["n"])) for m in _LIMIT.finditer(text)]
        text = _LIMIT.sub(" ", text)
        self.prohibited = {t for clause in _NEGATED.findall(text) for t in tokens(clause)
                           if t not in _FILLER}
        text = _NEGATED.sub(" ", text)
        self.uncertain = bool(re.search(r"\$|\b(?:or|either|between|instead|not|never|unless|"
                                        r"price|budget|dollars?|usd|over|above|more than)\b", text))
        # Even an unsupported price phrase must not turn into a size click.
        text = re.sub(rf"\$\s*{_AMOUNT}|{_AMOUNT}\s*(?:dollars?|usd)\b", " ", text)
        self.positive = tokens(text)
        self.wanted = [t for t in self.positive if t not in _FILLER and t not in self.prohibited]
        self.colors = {t for t in self.positive if t in _COLORS}
        self.sizes = {t for t in self.positive if t in _SIZES}
        self.sizes.update(re.findall(r"\bsize(?:d)?\s*(?:is|of|:)?\s*(\d+(?:\.\d+)?)\b", text))

    def forbidden(self, value):
        return bool(self.prohibited.intersection(tokens(value) + tokens(value.replace("-", " "))))

    def price_ok(self, field):
        if not self.limits:
            return True
        m = _PRICE.fullmatch(field)
        if not m:
            return False
        low, high = amount(m[1]), amount(m[2] or m[1])
        if high < low:
            return False
        for op, limit in self.limits:
            if op in {"under", "below", "cheaper than", "less than", "lower than", "<"}:
                if high >= limit:
                    return False
            elif op in {"=", "price", "price of"}:
                if low != high or low != limit:
                    return False
            elif high > limit:
                return False
        return True

    def target(self, value, key):
        if not value or self.forbidden(value) or not contains(self.positive, value):
            return False
        if key == "color" and self.colors and not self.colors.issubset(tokens(value)):
            return False
        if key == "size" and self.sizes and not self.sizes.issubset(tokens(value)):
            return False
        return True

    def verified(self, title, price, groups, selected, matches):
        # No evidence from the instruction, unselected variants, or another product.
        if (not title or self.uncertain or not self.wanted or not self.price_ok(price)
                or self.forbidden(title) or any(self.forbidden(x) for x in selected.values())):
            return False
        if _NEGATED.search(title) or any(t in title for t in ("non-", "imitation ", "faux ")):
            return False
        if any(v not in groups or groups[v] != k for k, v in selected.items()):
            return False
        required = set(matches)
        if self.colors and "color" in groups.values():
            required.add("color")
        if self.sizes and "size" in groups.values():
            required.add("size")
        if any(k not in matches or selected.get(k) != matches[k] for k in required):
            return False
        if any(k not in matches for k in selected):
            return False
        # Free-form exclusions can require evidence beyond the visible title.
        if self.prohibited or not set(self.wanted).difference(self.colors, self.sizes):
            return False
        evidence = tokens(title) + [t for value in selected.values() for t in tokens(value)]
        if any(t not in evidence for t in self.wanted):
            return False
        for key, choices in (("color", self.colors), ("size", self.sizes)):
            proof = tokens(selected.get(key, title))
            if any(t not in proof for t in choices):
                return False
        if "size" not in selected:
            for t in self.sizes:
                if t[0].isdigit() and not re.search(rf"\bsize\s*[:=]?\s*{re.escape(t)}(?!\w|\.\d)", title):
                    return False
        if self.colors and not selected.get("color"):
            # Do not treat a compound shade in a fixed title as a plain color.
            if self.colors != _COLORS.intersection(tokens(title)):
                return False
            title_tokens = tokens(title)
            for i, t in enumerate(title_tokens):
                if t in self.colors and i and title_tokens[i-1] in _SHADES - set(self.positive):
                    return False
        return True


def shop_plan(state, history):
    request = Request(state.goal)
    actions = {a.casefold(): a for a in state.available_actions}
    failed = history.failed.get(state.observation, ())
    buy = actions.get("click[buy now]")
    selected = history.selected
    results = not buy and any(operation(a, state.observation) == "inspect" or a.startswith("click[next")
                              for a in actions)
    query = v1.compact(" ".join(request.wanted), 72)
    searched = f"search[{query}]" in history.actions
    search_step = "refine the query" if searched or not query else f"search for {query}"
    focus = ""
    if buy:
        title, mapping, price = product_fields(state.observation)
        groups, candidates, commands = {}, {}, {}
        for a, literal in actions.items():
            if operation(a, state.observation, actions) != "option":
                continue
            value = label(a)
            commands[value] = literal
            key = mapping.get(value, group(value))
            groups[value] = key
            if len(literal) <= 90 and request.target(value, key):
                candidates.setdefault(key, []).append(value)
        matches = {}
        for key, values in candidates.items():
            longest = max(values, key=len)
            if all(v == longest or contains(tokens(longest), v) for v in values):
                matches[key] = longest
        options = [commands[v] for k, v in matches.items()
                   if selected.get(k) != v and commands[v].casefold() not in failed]
        stage = "verify this listing"
        tip = "Hold off on purchase. Check unverified attributes and return to results if any requirement is missing."
        if price and not request.price_ok(price):
            stage = "resolve the price mismatch"
            tip = "The displayed price is outside the limit or unclear. Check another listing."
        elif request.forbidden(title):
            stage = "avoid an excluded variant"
            tip = "This listing mentions an excluded attribute. Check another listing."
        elif options:
            focus = max(options, key=len)
            stage = "select the exact requested option"
            tip = f"Choose “{focus}” if still listed. The page may look identical after selection."
        elif ("click[buy now]" not in failed and
              request.verified(title, price, groups, selected, matches)):
            stage, focus = "confirm the final purchase", buy
            tip = f"Recheck every requirement and the selected values. Only if all still match, use “{buy}”."
    elif results:
        stage = "shortlist matching results"
        tip = "Compare the displayed prices and titles, then open a plausible item using its listed control."
    elif (state.history[-1].get("search_available", not actions) if state.history else not actions):
        stage = "search for the product"
        tip = (f"Try search[{query}]. Check the price separately." if query and not searched else
               "Refine the query with the product noun and distinctive positive attributes.")
    else:
        stage = "check the product details"
        tip = "Compare attributes against the request, then return to the product or results."
    verify = "Check exact size, color, quantity, features and price. A title does not select a variant."
    if selected:
        verify += " Current option clicks — " + v1.compact(", ".join(selected.values()), 100) + "."
    if request.prohibited:
        verify += " Exclude " + v1.compact(", ".join(sorted(request.prohibited)), 64) + "."
    phrases = {"search": search_step, "inspect": "open a matching result",
               "details": "inspect specifications", "option": "check the requested variants",
               "page": "compare another listing", "buy": "recheck every requirement"}
    return v1.Plan(stage, tip, verify, "A final purchase ends the task even on a partial match.",
                   phrases, focus, results)
