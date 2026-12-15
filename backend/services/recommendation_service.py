from typing import Optional
from sqlalchemy.orm import Session, selectinload

from models.menu_package import MenuPackage
from services.dish_recommendation_service import (
    normalize_category,
    normalize_food_type,
    recommend_dishes,
    serialize_dish_recommendation,
    _matches_dietary_restrictions,
)


def _package_matches_preference(package: MenuPackage, preference: str) -> bool:
    if not package.dishes:
        return False
    dish_types = {d.food_type.strip().lower() for d in package.dishes}
    if preference == "vegetarian":
        return dish_types == {"vegetarian"}
    if preference == "non-vegetarian":
        return "non-vegetarian" in dish_types and dish_types == {"non-vegetarian"}
    if preference == "mixed":
        return "vegetarian" in dish_types and "non-vegetarian" in dish_types
    return False


def _package_matches_categories(package: MenuPackage, categories: Optional[list[str]]) -> bool:
    if not categories:
        return True
    requested = {normalize_category(c) for c in categories if c and c.strip()}
    if not requested:
        return True
    package_cats = {normalize_category(d.category) for d in package.dishes}
    return requested.issubset(package_cats)


def _package_matches_dietary(package: MenuPackage, dietary_restrictions: Optional[str]) -> bool:
    if not dietary_restrictions:
        return True
    return all(_matches_dietary_restrictions(d, dietary_restrictions) for d in package.dishes)


def _package_matches_cuisine(package: MenuPackage, cuisine: Optional[str]) -> bool:
    if not cuisine:
        return True
    target = cuisine.strip().lower()
    return any(d.cuisine and target in d.cuisine.lower() for d in package.dishes)


def recommend_menu(
    db: Session,
    guest_count: int,
    budget: float,
    food_preference: str,
    categories: Optional[list[str]] = None,
    event_type: Optional[str] = None,
    cuisine: Optional[str] = None,
    dietary_restrictions: Optional[str] = None,
):
    preference = normalize_food_type(food_preference)
    if preference not in {"vegetarian", "non-vegetarian", "mixed"}:
        return []

    packages = (
        db.query(MenuPackage)
        .options(selectinload(MenuPackage.dishes))
        .filter(MenuPackage.is_active == True)
        .all()
    )

    recommendations = []
    for package in packages:
        total_cost = float(package.price_per_person) * guest_count
        if budget is not None and total_cost > budget:
            continue
        if not _package_matches_preference(package, preference):
            continue
        if not _package_matches_categories(package, categories):
            continue
        if not _package_matches_dietary(package, dietary_restrictions):
            continue
        if not _package_matches_cuisine(package, cuisine):
            continue

        reason_parts = [
            f"Matches {preference} preference",
            f"₹{float(package.price_per_person):.2f}/person (₹{total_cost:.2f} total for {guest_count} guests)",
        ]
        if categories:
            reason_parts.append(f"includes {', '.join(categories)}")
        if event_type:
            reason_parts.append(f"suited for {event_type}")

        recommendations.append(
            {
                "package_id": package.id,
                "package_name": package.name,
                "description": package.description,
                "price_per_person": float(package.price_per_person),
                "guest_count": guest_count,
                "total_cost": round(total_cost, 2),
                "dishes": [dish.name for dish in package.dishes],
                "dish_details": [
                    serialize_dish_recommendation(
                        dish,
                        event_type=event_type,
                        dietary_restrictions=dietary_restrictions,
                    )
                    for dish in package.dishes
                ],
                "reason": "; ".join(reason_parts) + ".",
            }
        )

    return sorted(recommendations, key=lambda x: x["total_cost"])


def recommend_menu_with_fallback(
    db: Session,
    guest_count: int,
    food_preference: str,
    budget: Optional[float] = None,
    budget_per_person: Optional[float] = None,
    categories: Optional[list[str]] = None,
    event_type: Optional[str] = None,
    cuisine: Optional[str] = None,
    dietary_restrictions: Optional[str] = None,
) -> dict:
    if guest_count <= 0:
        raise ValueError("guest_count must be greater than 0")

    effective_total_budget = budget
    if effective_total_budget is None and budget_per_person is not None:
        effective_total_budget = float(budget_per_person) * guest_count

    effective_per_person_budget = budget_per_person
    if effective_per_person_budget is None and effective_total_budget is not None:
        effective_per_person_budget = float(effective_total_budget) / guest_count

    normalized_pref = normalize_food_type(food_preference)
    if normalized_pref not in {"vegetarian", "non-vegetarian", "mixed"}:
        return {
            "packages": [],
            "custom_dish_suggestions": [],
            "food_preference": food_preference,
            "explanation": (
                f"Unsupported food preference '{food_preference}'. "
                "Please specify Vegetarian, Non-Vegetarian, or Mixed."
            ),
        }

    # Predefined packages only apply when caller didn't request a subset of categories
    # OR when a package satisfies all requested categories.
    packages = []
    if effective_total_budget is not None:
        packages = recommend_menu(
            db=db,
            guest_count=guest_count,
            budget=effective_total_budget,
            food_preference=normalized_pref,
            categories=categories,
            event_type=event_type,
            cuisine=cuisine,
            dietary_restrictions=dietary_restrictions,
        )
    else:
        # When no budget ceiling was provided, evaluate all active matching packages
        packages = recommend_menu(
            db=db,
            guest_count=guest_count,
            budget=float("inf"),
            food_preference=normalized_pref,
            categories=categories,
            event_type=event_type,
            cuisine=cuisine,
            dietary_restrictions=dietary_restrictions,
        )

    custom_dishes = recommend_dishes(
        db=db,
        food_type=normalized_pref if normalized_pref != "mixed" else None,
        cuisine=cuisine,
        max_price=effective_per_person_budget,
        categories=categories,
        dietary_restrictions=dietary_restrictions,
        event_type=event_type,
    )

    if packages and not categories:
        explanation = (
            f"Found {len(packages)} active {normalized_pref} menu package(s) "
            f"for {guest_count} guests."
        )
    elif packages and categories:
        explanation = (
            f"Found {len(packages)} matching package(s) and {len(custom_dishes)} individual dish option(s) "
            f"for the requested categories ({', '.join(categories)})."
        )
    else:
        reason_notes = []
        if categories:
            reason_notes.append(f"requested specific categories ({', '.join(categories)})")
        reason_notes.append(f"strictly {normalized_pref} preference")
        if effective_total_budget is not None:
            reason_notes.append(f"total budget ₹{effective_total_budget:.2f}")
        explanation = (
            f"No predefined menu package matched all criteria ({', '.join(reason_notes)}). "
            f"Showing {len(custom_dishes)} available individual dish(es) from Menu Studio so you can build a custom menu."
        )

    return {
        "food_preference": normalized_pref,
        "guest_count": guest_count,
        "budget": effective_total_budget,
        "budget_per_person": effective_per_person_budget,
        "categories_requested": categories or [],
        "packages": packages,
        "custom_dish_suggestions": custom_dishes,
        "explanation": explanation,
    }
