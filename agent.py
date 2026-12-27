"""Family Day Agent engine.

Deterministic planning core over mock data (works with no cloud at all).
Gemini via Vertex AI Agent Platform is used, when configured, only to
write a friendlier explanation of the plan the engine already computed —
numbers always come from the engine, never from the model.
"""
import math
import os
import re

from data import PLACES, HOME, FARE_BASE, FARE_PER_KM, SPEED_KMH

BY_ID = {p["id"]: p for p in PLACES}
WALK_RANK = {"low": 0, "medium": 1, "high": 2}


def fmt_time(minutes):
    h, m = divmod(int(minutes), 60)
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {suffix}"


def travel(a, b):
    """Mock travel time (minutes) and fare (PKR) between two points."""
    km = math.hypot(a["x"] - b["x"], a["y"] - b["y"]) * 1.3  # road factor
    minutes = max(8, round(km / SPEED_KMH * 60))
    fare = round((FARE_BASE + km * FARE_PER_KM) / 10) * 10
    return minutes, fare, round(km, 1)


def apply_offer(place, family, start_min, gross):
    """Check an offer's real conditions. Returns (discount, note or None)."""
    offer = place.get("offer")
    if not offer:
        return 0, None
    adults = family["adults"]
    children = family["children"]
    people = adults + children
    hour = start_min / 60
    kind = offer["kind"]
    ok, discount = False, 0
    if kind == "kids_free":
        ok = children > 0 and adults >= offer.get("min_adults", 1)
        discount = place["cost_pp"] * children if ok else 0
    elif kind == "percent_off":
        ok = True
        if "before_hour" in offer and hour >= offer["before_hour"]:
            ok = False
        if "from_hour" in offer and hour < offer["from_hour"]:
            ok = False
        if "min_people" in offer and people < offer["min_people"]:
            ok = False
        if offer.get("kids_only") and children == 0:
            ok = False
        discount = round(gross * offer["pct"] / 100) if ok else 0
    elif kind == "free_extra":
        ok = gross >= offer.get("min_spend", 0) and people >= offer.get("min_people", 0)
        discount = offer["value"] if ok else 0
    elif kind == "voucher":
        ok = gross >= offer["min_spend"]
        discount = offer["value"] if ok else 0
    elif kind == "bogo_kids":
        ok = children >= 1 and people >= 3
        discount = place["cost_pp"] if ok else 0
    elif kind == "second_child_half":
        ok = children >= 2
        discount = round(place["cost_pp"] * 0.5) if ok else 0
    elif kind == "family_pack":
        ok = people >= 4 and hour < offer["before_hour"]
        discount = place["cost_pp"] if ok else 0
    elif kind == "grandparent_free":
        ok = family.get("grandparent", False)
        discount = place["cost_pp"] if ok else 0
    if ok and discount > 0:
        return discount, f"Offer applied: {offer['text']} (−Rs {discount:,})"
    return 0, f"Offer checked, conditions not met: {offer['text']}"


def stop_cost(place, family, start_min):
    people = family["adults"] + family["children"]
    gross = place["cost_pp"] * people
    discount, note = apply_offer(place, family, start_min, gross)
    return gross - discount, gross, discount, note


def score_place(place, family, interests, style):
    s = place["rating"] * 10
    s += 6 * len(set(place["tags"]) & set(interests))
    if family["children"] and place["kid"]:
        s += 5
    if family.get("grandparent"):
        s -= WALK_RANK[place["walking"]] * 7
        if place["category"] == "tea":
            s += 4
    if style == "value":
        s -= place["cost_pp"] / 60
    else:  # rich experience
        s += place["rating"] * 4
    return s


def eligible(place, family, slot_start, slot_end, rain=False, closed_ids=()):
    if place["id"] in closed_ids:
        return False, "venue closed early"
    if slot_start < place["open"] * 60 or slot_end > place["close"] * 60:
        return False, f"outside opening hours ({place['open']}:00–{place['close']}:00)"
    if family["children"] and not place["kid"]:
        return False, "not suitable for young children"
    if family.get("grandparent") and WALK_RANK[place["walking"]] > 1:
        return False, "too much walking for grandparent"
    if rain and not place["indoor"]:
        return False, "outdoor stop during rain"
    return True, ""


# Day skeleton: (label, earliest start, categories in preference order)
SLOTS = [
    ("Morning culture", 10 * 60, ["culture", "activity"]),
    ("Lunch", 12 * 60 + 30, ["food"]),
    ("Afternoon fun & shopping", 15 * 60, ["activity", "shopping", "culture"]),
    ("Tea & rest", 17 * 60 + 15, ["tea", "food"]),
    ("Evening treat", 18 * 60 + 30, ["food", "shopping", "activity"]),
]


def build_plan(family, budget, interests, style, steps, rain=False,
               closed_ids=(), fixed_stops=None, start_from=10 * 60,
               budget_left=None):
    """Greedy slot-by-slot plan. fixed_stops: already-done stops kept as-is."""
    fixed_stops = fixed_stops or []
    used = {s["place_id"] for s in fixed_stops}
    stops = list(fixed_stops)
    spent = sum(s["cost"] + s["travel_fare"] for s in stops)
    if budget_left is None:
        budget_left = budget - spent
    prev = BY_ID[stops[-1]["place_id"]] if stops else HOME
    clock = stops[-1]["end"] if stops else start_from
    rejected = []

    for label, earliest, cats in SLOTS:
        if any(s["label"] == label for s in stops):
            continue
        start = max(clock, earliest)
        candidates = []
        for p in PLACES:
            if p["category"] not in cats or p["id"] in used:
                continue
            t_min, fare, km = travel(prev, p)
            arrive = start + t_min
            end = arrive + p["duration"]
            ok, why = eligible(p, family, arrive, end, rain, closed_ids)
            if not ok:
                rejected.append(f"{p['name']}: {why}")
                continue
            cost, gross, disc, note = stop_cost(p, family, arrive)
            total = cost + fare
            home_reserve = travel(p, HOME)[1]
            if total > budget_left - home_reserve:  # keep reserve for ride home
                rejected.append(f"{p['name']}: Rs {total:,} exceeds remaining Rs {budget_left:,}")
                continue
            # keep a reserve for later slots in value mode
            sc = score_place(p, family, interests, style) - t_min * 0.15
            if label == "Lunch" and ("dessert" in p["tags"] or p["cost_pp"] < 400):
                sc -= 25  # lunch must be a proper meal, not ice cream
            candidates.append((sc,
                               p, arrive, end, t_min, fare, km, cost, gross, disc, note))
        if not candidates:
            steps.append(f"No {label.lower()} stop fits the remaining budget/time — skipped it.")
            continue
        candidates.sort(key=lambda c: -c[0])
        _, p, arrive, end, t_min, fare, km, cost, gross, disc, note = candidates[0]
        stops.append(dict(
            label=label, place_id=p["id"], name=p["name"], area=p["area"],
            category=p["category"], start=arrive, end=end,
            start_label=fmt_time(arrive), end_label=fmt_time(end),
            travel_minutes=t_min, travel_km=km, travel_fare=fare,
            cost=cost, gross=gross, discount=disc, offer_note=note,
            walking=p["walking"], indoor=p["indoor"], rating=p["rating"],
            open_label=f"{p['open']}:00–{p['close']}:00", done=False,
        ))
        used.add(p["id"])
        budget_left -= cost + fare
        clock = end
        prev = p
        steps.append(
            f"{label}: chose {p['name']} — open {p['open']}:00–{p['close']}:00, "
            f"{t_min} min travel ({km} km, Rs {fare:,}), entry/food Rs {cost:,}"
            + (f", {note}" if note else "") + "."
        )

    # ride home
    t_min, fare, km = travel(prev, HOME)
    total_cost = sum(s["cost"] + s["travel_fare"] for s in stops) + fare
    return dict(
        style=style, stops=stops, home_fare=fare, home_minutes=t_min,
        total_cost=total_cost, budget=budget,
        remaining=budget - total_cost,
        within_budget=total_cost <= budget,
        walking_load=sum(WALK_RANK[s["walking"]] for s in stops),
        rejected=rejected[:6],
        finish_label=fmt_time(clock + t_min) if stops else "-",
    )


def parse_request(text, family, budget):
    """Stretch: understand simple English / Roman Urdu / Urdu requests."""
    notes = []
    if not text:
        return family, budget, notes
    t = text.lower()
    m = re.search(r"(?:rs\.?|rupees|budget)\s*([\d,]+)", t) or re.search(r"([\d,]{4,})\s*(?:rs|rupees|روپے)", t)
    if m:
        budget = int(m.group(1).replace(",", ""))
        notes.append(f"Budget Rs {budget:,} read from your message.")
    if any(w in t for w in ["bachay", "bachche", "kids", "children", "بچے", "بچوں"]):
        if family["children"] == 0:
            family["children"] = 2
        notes.append("Children mentioned — only kid-friendly stops chosen.")
    if any(w in t for w in ["dada", "dadi", "nana", "nani", "grandparent", "buzurg", "دادا", "دادی", "بزرگ"]):
        family["grandparent"] = True
        notes.append("Grandparent mentioned — low-walking stops and rest breaks prioritised.")
    if any(w in t for w in ["sasta", "cheap", "budget friendly", "کم خرچ"]):
        notes.append("Low-cost preference noted — value plan recommended.")
    return family, budget, notes


def plan_day(req):
    family = dict(
        adults=max(1, int(req.get("adults", 3))),
        children=max(0, int(req.get("children", 2))),
        grandparent=bool(req.get("grandparent", True)),
    )
    budget = int(req.get("budget", 8000))
    interests = req.get("interests") or ["history", "kids", "traditional"]
    steps = []
    family, budget, notes = parse_request(req.get("message", ""), family, budget)
    steps.extend(notes)
    people = family["adults"] + family["children"]
    steps.append(
        f"Understood the request: {people} people ({family['adults']} adults, "
        f"{family['children']} children"
        + (", grandparent who cannot walk far" if family["grandparent"] else "")
        + f"), budget Rs {budget:,}, interests: {', '.join(interests)}."
    )
    steps.append(f"Checked {len(PLACES)} mock Peshawar places/offers: opening hours, "
                 "travel time, cost, offer conditions, walking level, kid-friendliness.")

    steps_a, steps_b = list(steps), list(steps)
    plan_a = build_plan(family, budget, interests, "value", steps_a)
    plan_b = build_plan(family, budget, interests, "rich", steps_b)
    plan_a["title"] = "Plan A — Best Value (easy on budget & walking)"
    plan_b["title"] = "Plan B — Rich Experience (highest rated)"
    plan_a["steps"], plan_b["steps"] = steps_a, steps_b

    # Recommendation logic the user can audit
    if plan_a["within_budget"] and (not plan_b["within_budget"]
                                    or len(plan_a["stops"]) >= len(plan_b["stops"])):
        rec, why = "A", (f"Plan A fits the budget with Rs {plan_a['remaining']:,} spare, "
                         f"gives {len(plan_a['stops'])} stops vs {len(plan_b['stops'])} in Plan B, "
                         f"and keeps walking load low ({plan_a['walking_load']}) for the "
                         "grandparent and children.")
    elif plan_b["within_budget"]:
        rec, why = "B", ("Plan B fits the budget and packs in the highest-rated stops; "
                         "the family asked for a fuller day.")
    else:
        rec, why = "A", "Neither plan is perfect; Plan A is closest to budget. Consider raising the budget."
    return dict(family=family, budget=budget, plans=[plan_a, plan_b],
                recommended=rec, recommendation_reason=why,
                ai_note=gemini_explain(plan_a, plan_b, why))


def replan(req):
    """Midday change: rain starts and the next venue closes early."""
    family = req["family"]
    budget = int(req["budget"])
    interests = req.get("interests") or ["history", "kids", "traditional"]
    chosen = req["plan"]
    done_count = int(req.get("done_count", 2))
    done = []
    for s in chosen["stops"][:done_count]:
        s = dict(s)
        s["done"] = True
        done.append(s)
    next_stop = chosen["stops"][done_count] if len(chosen["stops"]) > done_count else None
    closed_ids = [next_stop["place_id"]] if next_stop else []
    spent = sum(s["cost"] + s["travel_fare"] for s in done)
    steps = [
        f"Change detected at midday: rain has started"
        + (f" and {next_stop['name']} is closing early." if next_stop else "."),
        f"Keeping {len(done)} completed stop(s) as done (Rs {spent:,} already spent).",
        f"Rebuilding the afternoon indoors within the remaining Rs {budget - spent:,}.",
    ]
    new_plan = build_plan(family, budget, interests, "value", steps,
                          rain=True, closed_ids=closed_ids, fixed_stops=done,
                          budget_left=budget - spent)
    new_plan["title"] = "Revised afternoon plan (rain-proof)"
    new_plan["steps"] = steps
    old_remaining = [s["name"] for s in chosen["stops"][done_count:]]
    new_remaining = [s["name"] for s in new_plan["stops"][done_count:]]
    changes = []
    if next_stop:
        changes.append(f"Removed {next_stop['name']} (closed early).")
    for name in old_remaining:
        if name not in new_remaining and (not next_stop or name != next_stop["name"]):
            changes.append(f"Replaced outdoor stop {name} because of rain.")
    for name in new_remaining:
        if name not in old_remaining:
            changes.append(f"Added indoor stop {name}.")
    changes.append(f"New total Rs {new_plan['total_cost']:,} "
                   f"(was Rs {chosen['total_cost']:,}); "
                   f"Rs {new_plan['remaining']:,} left of Rs {budget:,}.")
    return dict(plan=new_plan, changes=changes, spent_so_far=spent,
                ai_note=gemini_explain(new_plan, None, " ".join(changes)))


def gemini_explain(plan_a, plan_b, reason):
    """Optional Gemini (Vertex AI Agent Platform, ADC) friendly summary.
    Returns None when cloud is not configured — the app still works."""
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        return None
    try:
        from google import genai  # google-genai, installed on Cloud Run
        client = genai.Client(
            vertexai=True, project=project,
            location=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"))
        stops = "; ".join(f"{s['start_label']} {s['name']}" for s in plan_a["stops"])
        prompt = (
            "You are a friendly Peshawar family-day agent. In 3 short sentences, "
            "explain this plan to the family in simple English (add one Roman Urdu "
            f"sentence at the end). Plan: {stops}. Total Rs {plan_a['total_cost']} "
            f"of Rs {plan_a['budget']} budget. Reason for choice: {reason} "
            "Do not invent new places, prices or times.")
        resp = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt)
        return resp.text.strip()
    except Exception as exc:  # never break the demo because of AI layer
        return f"(Gemini explanation unavailable: {type(exc).__name__})"
