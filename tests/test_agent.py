"""Official Category 4 Example A test + sanity checks. Run: python3 -m tests.test_agent"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import agent  # noqa: E402

REQ = {"adults": 3, "children": 2, "grandparent": True, "budget": 8000,
       "interests": ["history", "kids", "traditional"],
       "message": "Family of five, Rs 8,000, two young children, dada cannot walk far"}


def main():
    assert len(agent.PLACES) >= 30, "need 30+ mock places"
    result = agent.plan_day(dict(REQ))
    assert len(result["plans"]) == 2, "must compare at least two complete plans"
    for plan in result["plans"]:
        assert len(plan["stops"]) >= 4, f"{plan['title']}: needs 4+ stops"
        for s in plan["stops"]:
            assert s["walking"] != "high", "grandparent cannot walk far"
            assert s["start"] < s["end"]
        print(f"{plan['title']}: {len(plan['stops'])} stops, "
              f"Rs {plan['total_cost']:,} of Rs {plan['budget']:,}, "
              f"within_budget={plan['within_budget']}")
        for s in plan["stops"]:
            print(f"  {s['start_label']}-{s['end_label']} {s['name']} "
                  f"travel Rs {s['travel_fare']:,} stop Rs {s['cost']:,}")
    chosen = result["plans"][0 if result["recommended"] == "A" else 1]
    assert chosen["within_budget"], "recommended plan must fit Rs 8,000"
    print("Recommended:", result["recommended"], "-", result["recommendation_reason"])

    # Midday test: rain + next venue closes early
    out = agent.replan({"family": result["family"], "budget": 8000,
                        "plan": chosen, "done_count": 2,
                        "interests": REQ["interests"]})
    new = out["plan"]
    assert new["stops"][0]["done"] and new["stops"][1]["done"], "done stops kept"
    assert all(s["indoor"] for s in new["stops"][2:]), "afternoon must be rain-safe"
    assert new["total_cost"] <= 8000, "replan must stay within remaining money"
    print("\nReplan changes:")
    for c in out["changes"]:
        print(" -", c)
    for s in new["stops"]:
        print(f"  {s['start_label']}-{s['end_label']} {s['name']} "
              f"{'(done)' if s['done'] else ''} Rs {s['cost']:,}")
    print(f"New total Rs {new['total_cost']:,}, remaining Rs {new['remaining']:,}")
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
