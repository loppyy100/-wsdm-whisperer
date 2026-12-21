"""WebShop interventions derived from the current visit and the actual click menu."""
from algorithms.methods import shop_v11 as shop, shop_v13 as evidence


def transition(state, initial_menu):
    """Recognize a listing and its details even if Buy Now was absent."""
    row = state.history[-1]
    action = str(row.get("action") or "").strip().casefold()
    previous = evidence._prior(state, len(state.history) - 1, initial_menu)
    if not evidence._valid(row) or action not in previous or not shop.label(action):
        return None
    menu = {a.casefold() for a in state.available_actions}
    if (action in evidence.DETAILS and menu and menu.issubset(evidence.BACK)
            and not row.get("search_available")):
        return "navigation"
    if evidence.BUY in previous or shop.label(action) in shop._BUTTONS:
        return None
    if evidence.BUY in menu or (menu.intersection(evidence.DETAILS)
                                and shop.product_fields(state.observation)[2]):
        return "inspect"
    return None


def returns(menu):
    """Prefer returning to the item. Preserve the exact spelling of a listed command."""
    by_name = {a.casefold(): a for a in menu}
    return [by_name[key] for key in evidence.BACK if key in by_name]


def navigation(state, initial_menu):
    buttons = returns(state.available_actions)
    if not buttons:
        return
    previous = state.history[-2].get("available_actions", ()) if len(state.history) > 1 else initial_menu
    current = {a.casefold() for a in buttons}
    # Only the product menu immediately before this detail page supplies negatives.
    # Give purchase and specification controls priority over long variant lists.
    absent = [a for a in previous if a.casefold() not in current and evidence._CLICK.fullmatch(a)
              and shop.operation(a, menu=previous) != "page"]
    core = [a for a in absent if a.casefold() in (*evidence.DETAILS, evidence.BUY)]
    origin = state.history[-1]["action"].strip().casefold()
    core.sort(key=lambda a: (a.casefold() == "click[reviews]", a.casefold() == origin))
    other = [a for a in absent if a not in core]
    valid = " and ".join(a[6:-1] for a in buttons)
    target = buttons[0]
    for group in ([core + other, core] if other else [core]):
        if not group:
            continue
        names = ", ".join(a[6:-1] for a in group)
        verb = "is" if len(group) == 1 else "are"
        yield (f"STOP. {names} {verb} unavailable here. Only {valid} "
               f"{'is' if len(buttons) == 1 else 'are'} valid. Next use {target}.")
    # Tight budget. Keep the complete next command and as many negatives as fit.
    for n in range(len(core), 0, -1):
        names = ", ".join(a[6:-1] for a in core[:n])
        yield f"STOP. No {names}. Use {target}."
        yield f"No {names}. Use {target}."
    yield f"STOP. Only use {target}."


def checklist(state, history, initial_menu, *, entered):
    """Keep selections distinct from option labels that only appear in the menu."""
    check = evidence.assess(state, history, initial_menu)
    if check.repeated or (not entered and not check.unresolved):
        return
    selected, _, _ = evidence._evidence(state, history, initial_menu)
    chosen = ", ".join(f"{key}={value}" if key != value else value for key, value in selected.items())
    selection = f"Selected options = {chosen}" if chosen else "No options selected"
    request = shop.Request(evidence._normalize(state.goal))
    needs = list(check.attributes)
    if check.options:
        _, mapping, _ = shop.product_fields(state.observation)
        values = [shop.label(a) for a in state.available_actions
                  if shop.operation(a, menu=state.available_actions) == "option"]
        for key in check.options:
            targets = [v for v in values if mapping.get(v, shop.group(v)) == key and request.target(v, key)]
            needs.append(f"{key}={targets[0]}" if len(targets) == 1 else key)
    price = check.price
    if len(request.limits) > 1:
        price += ". Need " + " and ".join(f"{op} {evidence.money(n)}" for op, n in request.limits)
    pending = ", ".join(needs) or ("price" if not check.price_ok else "the match")
    yield f"Before buying, verify {pending}. {selection}. {price}."
    yield f"Check {pending}. Selected {chosen or 'none'}. {price}."
    # Never cut a price, selection, decimal or attribute in half.
    values = ", ".join(selected.values()) or "none"
    yield f"Check {pending}. Selected {values}. {price}."
    if needs:
        yield f"Check {needs[0]} and other requirements. Selected {values}. {price}."
    yield f"Check all attributes and options. {price}."
    yield "Verify attributes, options and price before buying."
