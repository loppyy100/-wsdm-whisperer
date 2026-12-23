"""Team loop. Offline retrieval, deterministic task tracking and short procedural advice."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re

import numpy as np

from algorithms.base import Guidance, PlanningAlgorithm, PlanningInput
from algorithms.baselines.dense_static import validate_corpus

MODEL_DIR = Path("/opt/models/bge-base-en-v1.5")
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
THRESHOLDS = {"alfworld": 0.24, "webshop": 0.55, "hotpotqa": 0.24}
STOP = set("""a an the is was are were for of with from into to and or at on in by do
does did i me my you your it some would like want need looking find please get has
have this that what which who whose where how when as can could than less more price
dollars under below above costing cost should be must also put place move then using
up out if so there here all each after before task use any their his her two""".split())


def words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def terms(text):
    return [t for t in words(text) if t not in STOP and not t.isdigit() and len(t) > 1]


def compact(text, limit=160):
    line = " ".join(text.split())
    return line if len(line) <= limit else line[:limit - 1].rsplit(" ", 1)[0] + "…"


class BGE:
    """Local BGE-base ONNX, CPU only. No hub calls or model downloads here."""
    def __init__(self, path, batch, threads):
        from tokenizers import Tokenizer
        import onnxruntime as ort

        root = Path(path)
        self.bundled = root == MODEL_DIR and batch == 16
        tok = Tokenizer.from_file(str(root / "tokenizer.json"))
        tok.enable_truncation(max_length=128)
        tok.enable_padding(pad_id=tok.token_to_id("[PAD]"), pad_token="[PAD]")
        self.tokenizer, self.batch = tok, batch
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "1")
        self.session = ort.InferenceSession(str(root / "onnx/model.onnx"), sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}
        if not {"input_ids", "attention_mask"} <= self.inputs <= {
                "input_ids", "attention_mask", "token_type_ids"}:
            raise ValueError("Unexpected ONNX input schema")

    def encode(self, texts):
        vectors = np.empty((len(texts), 768), dtype=np.float32)
        for start in range(0, len(texts), self.batch):
            batch = self.tokenizer.encode_batch(texts[start:start + self.batch])
            fields = {"input_ids": "ids", "attention_mask": "attention_mask",
                      "token_type_ids": "type_ids"}
            feeds = {name: np.array([getattr(t, fields[name]) for t in batch], dtype=np.int64)
                     for name in self.inputs}
            output = self.session.run(None, feeds)[0]
            if output.ndim != 3 or output.shape[-1] != 768:
                raise ValueError("Expected BGE-base token embeddings")
            cls = output[:, 0, :]
            norm = np.linalg.norm(cls, axis=1, keepdims=True)
            if not np.isfinite(norm).all() or np.any(norm <= 0):
                raise ValueError("Invalid BGE-base embeddings")
            vectors[start:start + len(batch)] = cls / norm
        return vectors


def corpus_vectors(encoder, texts):
    """Only reuse the pinned encoder's FP32 output for these exact ordered inputs."""
    folder = Path(__file__).with_name("v12_index")
    manifest = folder / "sha256.json"
    if getattr(encoder, "bundled", False) and manifest.is_file():
        key = sha256(json.dumps(texts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        try:
            expected = json.loads(manifest.read_text())[key]
            raw = (folder / (key + ".npy")).read_bytes()
            if sha256(raw).hexdigest() == expected:
                matrix = np.load(BytesIO(raw), allow_pickle=False)
                if matrix.dtype == np.float32 and matrix.shape == (len(texts), 768):
                    return matrix
        except (OSError, KeyError, ValueError, TypeError, EOFError):
            pass
    return encoder.encode(texts)


class HybridIndex:
    """Sparse BM25 postings and a normalized dense matrix over the same rows."""
    def __init__(self, texts, encoder):
        self.size = len(texts)
        postings = defaultdict(list)
        lengths = np.empty(self.size, dtype=np.float32)
        for i, text in enumerate(texts):
            tokens = terms(text)
            lengths[i] = len(tokens)
            for term, freq in Counter(tokens).items():
                postings[term].append((i, freq))
        k1, b = 1.5, 0.75
        normalizer = k1 * (1 - b + b * lengths / max(1., float(lengths.mean())))
        self.sparse = {}
        for token, rows in postings.items():
            ids, freq = zip(*rows)
            ids = np.asarray(ids, dtype=np.int32)
            freq = np.asarray(freq, dtype=np.float32)
            idf = math.log1p((self.size - len(ids) + .5) / (len(ids) + .5))
            self.sparse[token] = (ids, idf * freq * (k1 + 1) / (freq + normalizer[ids]))
        self.vectors = None
        if encoder:
            # Duplicate contexts cost one BGE pass. Bucket by length to reduce padding.
            distinct = sorted(dict.fromkeys(texts), key=len)
            lookup = {text: i for i, text in enumerate(distinct)}
            self.vectors = corpus_vectors(encoder, distinct)[[lookup[t] for t in texts]]

    def rank(self, query, vector, eligible):
        sparse = np.zeros(self.size, dtype=np.float32)
        for token in dict.fromkeys(terms(query)):
            if token in self.sparse:
                ids, weights = self.sparse[token]
                sparse[ids] += weights
        dense = self.vectors @ vector if vector is not None else None
        fused = np.zeros(self.size, dtype=np.float32)
        for scores in (sparse, dense):
            if scores is None:
                continue
            ids = np.flatnonzero(eligible & (scores > 0))
            if not len(ids):
                continue
            if len(ids) > 64:
                cutoff = np.partition(scores[ids], -64)[-64]
                ids = ids[scores[ids] >= cutoff]
            # Equal goals must not outweigh a better step through corpus order.
            top = ids[np.argsort(-scores[ids], kind="stable")]
            ordered = -scores[top]
            ranks = np.searchsorted(ordered, ordered, side="left")
            fused[top] += 61. / (61. + ranks)
        return fused, dense


def family(domain, goal):
    tokens = set(words(goal))
    if domain == "alfworld":
        for key, variants in (("heat", {"hot", "heat", "heated", "warm"}),
                              ("cool", {"cool", "cooled", "cold", "chilled"}),
                              ("clean", {"wash", "washed", "clean", "cleaned"}),
                              ("lamp", {"light", "lamp", "desklamp", "floorlamp", "examine", "look"}),
                              ("two", {"two", "2"})):
            if tokens & variants:
                return key
        return "place"
    if domain == "hotpotqa":
        return "compare" if tokens & {"both", "same", "earlier", "later", "first",
                                      "older", "younger", "more", "fewer", "taller", "or"} else "bridge"
    return "shop"


def operation(action):
    """Collapse public commands to an allowlist. Arguments never enter a worked path."""
    action = action.lower().strip()
    if action.startswith("click["):
        arg = action[6:-1].strip()
        if arg == "buy now":
            return "buy"
        if arg in {"description", "features", "reviews", "attributes"}:
            return "details"
        if arg.startswith(("next", "< prev", "prev", "back to search")):
            return "page"
        return "inspect" if re.fullmatch(r"[a-z0-9]{10}", arg) else "option"
    verb = re.split(r"[\s\[]", action, maxsplit=1)[0]
    if verb in {"move", "put"}:
        return "place"
    if verb in {"go", "open", "take", "use", "heat", "cool", "clean",
                "search", "read", "finish", "look", "examine"}:
        return verb
    return "other"


def failure(observation):
    text = observation.strip().casefold()
    return text == "[]" or text.startswith(("nothing happens", "invalid action", "no results",
                                           "no matching", "you can't", "you cannot"))


def context(goal, observation, previous):
    # Index what was visible BEFORE the proposed action. Strip changing numeric IDs.
    obs = re.sub(r"\b(?:b0[a-z0-9]{8}|\d+)\b", " ", observation[:600], flags=re.I)
    return f"After {previous}. {compact(goal, 180)}\n{compact(obs, 200)}"


@dataclass(frozen=True)
class Match:
    source: str
    path: tuple
    offset: int


class Memory:
    def __init__(self, corpus, domain, encoder):
        validate_corpus(corpus)
        self.encoder = encoder
        self.ids, self.tokens, self.paths, self.families = [], [], [], []
        goals, steps, parents, offsets = [], [], [], []
        for i, row in enumerate(corpus):
            goal = row["goal"]
            self.ids.append(row["task_id"])
            self.families.append(family(domain, goal))
            self.tokens.append(set(terms(goal)))
            goals.append(compact(goal, 360))
            ops = tuple(map(operation, row["actions"]))
            self.paths.append(tuple("other" if failure(obs) else op
                                    for op, obs in zip(ops, row["observations"][1:])))
            for j, before in enumerate(row["observations"][:-1]):
                steps.append(context(goal, before, ops[j - 1] if j else "start"))
                parents.append(i)
                offsets.append(j)
        self.episodes = HybridIndex(goals, encoder)
        self.steps = HybridIndex(steps, encoder)
        self.parents = np.asarray(parents, dtype=np.int32)
        self.offsets = offsets

    def start(self, state):
        goal = compact(state.goal, 360)
        query = set(terms(goal))
        kind = family(state.domain, state.goal)
        # ID equality only prevents self-retrieval. No parsing or ranking by identifier.
        self.allowed = np.array([i != state.task_id and kind == f
                                 for i, f in zip(self.ids, self.families)])
        vector = self.encoder.encode([QUERY_PREFIX + goal])[0] if self.encoder else None
        self.prior, dense = self.episodes.rank(goal, vector, self.allowed)
        # Ranks always have a winner. Gate by independent absolute relevance.
        self.confidence = np.zeros(len(self.ids))
        for i in np.flatnonzero(self.allowed):
            overlap = len(query & self.tokens[i])
            lexical = overlap / max(1, len(query))
            semantic = max(0., (float(dense[i]) - .65) / .35) if dense is not None else 0.
            if state.domain == "webshop" and overlap < min(2, max(1, len(query))):
                continue
            self.confidence[i] = max(lexical, semantic) if query else 0.

    def retrieve(self, state, previous, threshold):
        query = context(state.goal, state.observation, previous)
        vector = self.encoder.encode([QUERY_PREFIX + query])[0] if self.encoder else None
        eligible = self.allowed & (self.confidence >= threshold)
        ranks, _ = self.steps.rank(query, vector, eligible[self.parents])
        best = np.zeros_like(self.prior)
        np.maximum.at(best, self.parents, ranks)
        # Take a maximum so a long episode cannot win just by having more steps.
        combined = (self.prior + best) * eligible
        if not combined.any():
            return None
        parent = int(combined.argmax())
        positions = np.flatnonzero(self.parents == parent)
        step = positions[ranks[positions].argmax()]
        return Match(self.ids[parent], self.paths[parent], self.offsets[step])


@dataclass(frozen=True)
class Attempt:
    action: str
    observation: str
    failed: bool
    before: str

    @property
    def op(self):
        return operation(self.action)


class History:
    """One entry per attempt, including distinct attempts with identical contents."""
    def __init__(self):
        self.rows = []
        self.pairs = set()
        self.actions = set()
        self.failed = defaultdict(set)

    def update(self, history):
        snap = [Attempt(str(r.get("action") or "").strip(), r.get("observation", ""),
                        not r.get("valid", True) or bool(r.get("error")) or
                        failure(r.get("observation", "")), r.get("before", "")) for r in history]
        flags = set()
        if self.rows != snap[:len(self.rows)]:
            self.__init__()
            flags.add("rewind")
        for row in snap[len(self.rows):]:
            action = row.action.casefold()
            pair = (action, row.observation)
            if pair in self.pairs:
                flags.add("loop")
            if action in self.actions:
                flags.add("repeat")
            if row.failed:
                flags.add("invalid")
                self.failed[row.before or row.observation].add(action)
            self.actions.add(action)
            self.pairs.add(pair)
            self.rows.append(row)
        return flags

    def warning(self, obs, flags):
        if not self.rows:
            return ""
        last = self.rows[-1]
        action = compact(last.action, 68)
        if "loop" in flags:
            return f"Loop detected. “{action}” returned the same observation again. Change the route or query."
        if last.failed:
            return f"“{action}” failed or returned nothing useful. Change a prerequisite or argument before retrying."
        if self.failed.get(obs):
            failed = compact(sorted(self.failed[obs])[0], 68)
            return f"“{failed}” failed in this state. Try another route before repeating it."
        if "repeat" in flags:
            return f"“{action}” was tried before. Repeat it only if the relevant state changed."
        return ""


@dataclass(frozen=True)
class Plan:
    stage: str
    next_step: str
    verify: str
    pitfall: str
    phrases: dict
    focus: str = ""
    results_page: bool = False


def alf_slots(goal):
    # Examples include "put a clean mug in/on ...", "heat some ... and put it in ...".
    goal = goal.casefold().strip(" .")
    split = re.split(r"\s+(?:in/on|on/in|into|in|on|under|with|using)\s+", goal, maxsplit=1)
    obj = split[0].split(" and ")[0]
    ignore = set("your task is to put place move take get find some a an the look at examine "
                 "two 2 clean cleaned wash washed hot heat heated warm cool cooled cold chill".split())
    item = " ".join(w for w in words(obj) if w not in ignore) or "target"
    dest = re.sub(r"^(?:a|an|the|some)\s+", "", split[1]) if len(split) > 1 else "requested destination"
    return compact(item, 35), compact(dest, 40)


def alf_plan(state, history):
    item, dest = alf_slots(state.goal)
    kind = family(state.domain, state.goal)
    transform = {"clean": "sinkbasin", "cool": "fridge", "heat": "microwave"}.get(kind)
    held, processed, placed = "", set(), set()
    for row in history.rows:
        if row.failed:
            continue
        action = row.action.casefold()
        if row.op == "take":
            held = action[5:].split(" from ")[0]
        elif row.op in {"heat", "clean", "cool"} and row.op == kind and held:
            processed.add(held)
        elif row.op == "place":
            if held and held.rsplit(" ", 1)[0] == item and dest in action:
                placed.add(held)
            held = ""
    commands = [(a.lower(), a) for a in state.available_actions
                if a.casefold() not in history.failed.get(state.observation, ())]
    def exact(prefix, required=""):
        return next((a for s, a in commands if s.startswith(prefix) and required in s), "")

    target = held if kind != "two" and held.rsplit(" ", 1)[0] == item else item
    if held and held.rsplit(" ", 1)[0] != item:
        stage, cmd = "free your hands", ""
        tip = f"Set the unrelated {held} down safely with a listed command before taking {item}."
    elif not held:
        cmd = next((a for s, a in commands if s.startswith(f"take {item} ")
                    and s[5:].split(" from ")[0] not in placed), "")
        stage = f"pick up {item}" if cmd else f"locate {item}"
        if placed and kind == "two":
            stage += " with a different number"
        tip = f"Check likely unvisited surfaces and open closed containers. Take the exact {item} when listed."
    elif transform and held not in processed:
        stage = f"{kind} {held}"
        cmd = exact(f"{kind} {held} with ", transform) or exact(f"go to {transform} ")
        tip = f"Keep {held} in hand. Reach the {transform} and use the listed {kind} command."
    elif kind == "lamp":
        stage = f"inspect {held} in the light"
        cmd = exact(f"use {dest} ") or exact(f"go to {dest} ")
        tip = f"Carry {held} to the requested light and use the lamp while holding the item."
    else:
        stage = f"deliver {held} to {dest}"
        cmd = (exact(f"move {held} ", dest) or exact(f"put {held} ", dest)
               or exact(f"open {dest} ") or exact(f"go to {dest} "))
        tip = f"Keep the item in hand. Reach {dest}, open it if needed, then place the item there."
    if cmd and len(cmd) <= 90:
        tip = f"If still listed, use “{compact(cmd, 90)}”. Check its return before continuing."
    verify = "Match the noun and number at pickup. Check the held item after each operation and confirm the final state."
    pitfall = "A closed container can hide the target. Check inside before ruling it out."
    if kind == "two":
        verify = f"Track two distinct {item} numbers placed at {dest}. So far you have placed {len(placed)}."
        pitfall = "Leave the first item in place when searching for the second."
    elif transform:
        pitfall = f"Visiting the {transform} alone does not {kind} the item. Confirm the change before delivery."
    elif kind == "lamp":
        pitfall = "Keep the object in hand when using the light."
    phrases = {"go": "approach a likely surface", "open": "open it if closed",
               "take": f"take {item}", "use": f"use {dest} while holding {item}",
               "place": f"place {target} at {dest}", "look": "check the surroundings",
               "examine": f"inspect {item}"}
    if transform:
        phrases[kind] = f"{kind} the same {item} at the {transform}"
    if kind == "two":
        phrases["take"] = f"take a distinct {item}"
    return Plan(stage, tip, verify, pitfall, phrases, focus=cmd)


def shop_plan(state, history):
    goal = state.goal.lower()
    actions = {s.casefold(): s for s in state.available_actions}
    history_row = state.history[-1] if state.history else {}
    can_search = history_row.get("search_available", not actions)
    # Do not mistake the price ceiling for a selectable size or quantity.
    attributes = re.split(r"\b(?:price|budget|under|less than|cheaper than)\b", goal)[0]
    query = " ".join(terms(attributes)[:7])
    query = compact(query or " ".join(words(goal)[:5]), 64)
    focus = ""
    results = any(operation(a) == "inspect" or a.startswith("click[next") for a in actions)
    selected = set()
    for row in reversed(history.rows):
        if row.failed:
            continue
        if row.op in ("inspect", "search"):
            break
        if row.op == "option":
            selected.add(row.action.lower())
    if "click[buy now]" in actions:
        options = [a for a in actions if operation(a) == "option" and len(a) <= 60 and a not in selected and
                   a not in history.failed.get(state.observation, ()) and
                   re.search(r"(?<!\w)" + re.escape(a[6:-1]) + r"(?!\w)", attributes)]
        stage = "confirm the chosen options and price"
        tip = "Check the product details and selected labels against every requirement. Buy only when they all match."
        if options:
            option = max(options, key=len)
            focus = option
            stage = "select a requested option"
            tip = f"If it matches the correct option group, choose “{compact(actions[option], 60)}”. Verify its selection."
    elif results:
        stage = "shortlist listings on this results page"
        page = re.search(r"\bpage\s*[:#]?\s*(\d+)", state.observation, re.I)
        if page:
            stage = f"shortlist listings on page {page[1]}"
        tip = "Check titles and prices on this page. Open a promising listing with its visible click command."
    elif can_search:
        stage = "search for the product"
        tip = f"Use the product name and distinctive attributes, for example search[{query}]. Compare price separately."
        if f"search[{query}]" in history.actions:
            tip = "Change the previous query. Keep the product noun and the rarest requested feature, then check the results."
    else:
        stage = "inspect details or return to results"
        tip = "Use these details to check missing attributes. Go back with a listed control if the product is unsuitable."
    search_step = ("refine the previous product query" if f"search[{query}]" in history.actions
                   else f"search for {query}")
    return Plan(stage, tip,
                "Match the product type, features, size, color, pack count and price ceiling as applicable. "
                "Check the selected values again after switching items.",
                "A title can mention an unselected variant. The buy button ends the task even on a partial match.",
                {"search": search_step, "inspect": "open a matching result",
                 "details": "inspect specifications", "option": "choose requested variants",
                 "page": "compare another listing", "buy": "verify all constraints before buying"},
                focus=focus, results_page=results)


def qa_plan(state, history):
    compare = family(state.domain, state.goal) == "compare"
    question = re.sub(r"^(?:who|which|where|what|did|do|are|has|was|were|is|in|when)\s+", "",
                      state.goal, flags=re.I)
    entities = re.findall(r"\b[A-Z][\w'-]*(?:\s+(?:of |the )?[A-Z][\w'-]*)*", question)
    entity = next((name for name in entities if name.lower() not in STOP), "")
    query = compact(entity or " ".join(terms(state.goal)[:4]) or question, 55)
    focus = ""
    try:
        result = json.loads(state.observation)
    except ValueError:
        result = None
    if isinstance(result, list):
        stage = "read relevant search evidence"
        searches = [r.action[7:-1] for r in history.rows if r.op == "search"]
        wanted = set(terms(searches[-1] if searches else state.goal))
        candidates = {}
        for hit in result:
            if not isinstance(hit, dict):
                continue
            command = f"read[{hit.get('id')}]"
            if len(command) > 60 or command not in state.available_actions or command.casefold() in history.actions:
                continue
            title = set(terms(str(hit.get("title", ""))))
            candidates[command] = len(wanted & title)
        if candidates and max(candidates.values()):
            cmd = max(candidates, key=candidates.get)
            focus = cmd
            tip = f"If the title matches the intended entity, inspect {compact(cmd, 60)}. Confirm the relation in the article."
        else:
            tip = "Try a more specific entity query, or read a relevant unseen result using a listed command."
    elif isinstance(result, dict) and "text" in result:
        stage = "compare evidence for both subjects" if compare else "connect the evidence to the requested fact"
        tip = ("Read the same attribute for each subject and compare like units." if compare else
               "Identify the intermediate entity in the article. Search its exact name if the requested fact is missing.")
    else:
        stage = "locate the first source"
        tip = f"Start with a distinctive entity in the question, for example search[{query}]. Check which result matches."
        if f"search[{query}]".casefold() in history.actions:
            tip = "Use another entity or a more specific title from the question. Check the result against the requested relation."
    search_step = ("search a new entity or exact title" if f"search[{query}]".casefold() in history.actions
                   else f"search for {query}")
    return Plan(stage, tip,
                "Check names, dates and the direction of the relation in articles read this episode. "
                "Use finish with just the concise answer once every link is supported.",
                "A similar title or a search snippet can refer to the wrong entity. Check the full article.",
                {"search": search_step, "read": "read a matching article",
                 "finish": "submit only the supported answer"}, focus=focus)



PLANNERS = {"alfworld": alf_plan, "webshop": shop_plan, "hotpotqa": qa_plan}
OPS = {"alfworld": {"go", "look", "open", "take", "place", "examine", "clean", "heat", "cool", "use"},
       "webshop": {"search", "page", "inspect", "details", "option", "buy"},
       "hotpotqa": {"search", "read", "finish"}}


def validate_rules(rules):
    """A rule is just a short sequence of typed operations. No free text or IDs."""
    if not isinstance(rules, dict) or not rules.keys() <= OPS.keys():
        raise ValueError("Unknown rule domain")
    for domain, group in rules.items():
        if not isinstance(group, list) or len(group) > 3:
            raise ValueError("Expected at most three rules per domain")
        seen = set()
        for rule in group:
            if not isinstance(rule, dict) or set(rule) != {"kind", "ops"}:
                raise ValueError("Invalid rule fields")
            kind, ops = rule["kind"], rule["ops"]
            length = {"workflow": 3, "contrast": 3, "pitfall": 2}.get(kind)
            if (kind in seen or not isinstance(ops, list) or len(ops) != length
                    or not set(ops) <= OPS[domain]):
                raise ValueError("Invalid or duplicate rule")
            seen.add(kind)
    return rules


def rule_hint(rules, phrases, previous):
    for rule in rules:
        ops = rule["ops"]
        if any(op not in phrases for op in ops):
            continue
        a, b, *rest = [phrases[op] for op in ops]
        if rule["kind"] == "workflow" and previous in {"start", ops[0]}:
            return f"A common pattern is to {a}, {b}, then {rest[0]}."
        if ops[0] != previous:
            continue
        if rule["kind"] == "contrast":
            return f"After this step, consider how to {b} before you {rest[0]}. Check the result first."
        if rule["kind"] == "pitfall":
            return f"Before you {b}, check what changed. Switch approach if the last attempt stalled."
    return ""


def worked_path(match, phrases):
    # Compress navigation and align to the retrieved step. Only live slots survive.
    sequence = []
    for i, op in enumerate(match.path):
        if op not in phrases or (sequence and sequence[-1][1] == op):
            continue
        if op in {"go", "look"} and sequence:
            continue
        sequence.append((i, op))
    core = [step for step in sequence if step[1] not in {"go", "open", "look"}]
    if len(sequence) > 4 and len(core) >= 2:
        sequence = core
    if not sequence:
        return ""
    pivot = min(range(len(sequence)), key=lambda j: abs(sequence[j][0] - match.offset))
    start = max(0, min(pivot - 1, len(sequence) - 4))
    parts, searched, read = [], False, False
    for _, op in sequence[start:start + 4]:
        phrase = phrases[op]
        if op == "search" and searched:
            phrase = "search for the next entity" if "read" in phrases else "refine the query"
        if op == "read" and read:
            phrase = "read the second source"
        searched |= op == "search"
        read |= op == "read"
        parts.append(phrase)
    return " → ".join(parts)


def synthesize(state, plan, match, warning, hint):
    path = worked_path(match, plan.phrases) if match else ""
    if not path:
        return Guidance(warning)
    goal = compact(state.goal, 195)
    if state.domain == "webshop" and goal.endswith("…"):
        goal = compact(state.goal, 130) + " " + " ".join(state.goal.split())[-65:]
    lines = [
        f"Current subgoal — {plan.stage}.",
        f"Keep the request in view — {goal}",
        f"Next step — {plan.next_step}",
        f"Adapted example — {path}.",
        "Use the sequence as a guide. Skip completed steps and rely on the current observation "
        "and available commands for every identifier.",
        f"Verify — {plan.verify}",
        f"Watch out — {plan.pitfall}",
    ]
    if warning:
        lines.insert(0, warning)
    if hint:
        lines.append(hint)
    return Guidance("\n".join(lines), (match.source,))


class Whisperer(PlanningAlgorithm):
    def __init__(self, domain, options):
        if domain not in PLANNERS:
            raise ValueError("Unknown domain")
        self.domain = domain
        self.mode = options.get("mode", "hybrid")
        self.threshold = options.get("threshold", THRESHOLDS[domain])
        self.batch, self.threads = options.get("batch_size", 16), options.get("threads", 4)
        self.model_path = options.get("model_path", MODEL_DIR)
        if self.mode not in {"hybrid", "bm25"} or not 0 <= self.threshold <= 1:
            raise ValueError("Invalid retrieval settings")
        if not all(type(i) is int and i > 0 for i in (self.batch, self.threads)):
            raise ValueError("Invalid encoder settings")
        rules = options.get("rules")
        if rules is None:
            asset = Path(__file__).with_name("loop_rules.json")
            rules = json.loads(asset.read_text()) if asset.is_file() else {}
        self.rules = validate_rules(rules).get(domain, [])
        self.encoder = self.memory = self.task = None

    def prepare(self, corpus):
        if self.mode == "hybrid" and self.encoder is None:
            self.encoder = BGE(self.model_path, self.batch, self.threads)
        self.memory = Memory(corpus, self.domain, self.encoder)
        self.task = None

    def reset(self, initial: PlanningInput, corpus):
        if self.memory is None or self.domain != initial.domain:
            raise ValueError("Prepare the correct domain before reset")
        self.memory.start(initial)
        self.task = initial.task_id
        self.history = History()
        self.last_state = self.stage = None
        self.guidance = Guidance()
        self.trigger = "start"

    def get_guidance(self, state: PlanningInput) -> Guidance:
        if state.task_id != self.task or state.domain != self.domain:
            raise ValueError("Call reset with the current task first")
        flags = self.history.update(state.history)
        key = (len(state.history), state.observation, state.available_actions)
        if not flags and self.last_state == key:
            return self.guidance
        previous = self.history.rows[-1].op if self.history.rows else "start"
        match = self.memory.retrieve(state, previous, self.threshold)
        plan = PLANNERS[self.domain](state, self.history)
        if self.last_state is None:
            flags.add("start")
        else:
            # Arrival at an appliance, the next option and a new evidence target
            # each change the immediate subgoal even if the phase name is the same.
            if self.stage != (plan.stage, plan.focus):
                flags.add("subgoal")
            if self.domain == "webshop" and state.observation != self.last_state[1] and (
                    previous in {"search", "page"} or plan.results_page):
                flags.add("page")
            if state.observation != self.last_state[1] and self.history.failed.get(state.observation):
                flags.add("repeat")
        self.last_state, self.stage = key, (plan.stage, plan.focus)
        self.trigger = "+".join(sorted(flags)) if flags else "steady"
        if flags:
            warning = self.history.warning(state.observation, flags)
            hint = rule_hint(self.rules, plan.phrases, previous)
            self.guidance = synthesize(state, plan, match, warning, hint)
        return self.guidance


def create_algorithm(config):
    return Whisperer(config.get("domain", "alfworld"), config.get("options") or {})
