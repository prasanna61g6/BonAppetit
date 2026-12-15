from typing import Optional
from sqlalchemy.orm import Session
from models.dish import Dish


def normalize_food_type(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip().lower()
    if cleaned in {"veg", "vegetarian", "pure veg", "pure-veg", "pure vegetarian"}:
        return "vegetarian"
    if cleaned in {"non-veg", "non_veg", "non veg", "non-vegetarian", "non vegetarian"}:
        return "non-vegetarian"
    if cleaned in {"mixed", "both", "veg and non-veg", "veg & non-veg"}:
        return "mixed"
    return cleaned


def normalize_category(category: Optional[str]) -> Optional[str]:
    if not category:
        return None
    cleaned = category.strip().lower()
    aliases = {
        "starters": "starter",
        "appetizer": "starter",
        "appetizers": "starter",
        "desserts": "dessert",
        "sweets": "dessert",
        "mains": "main course",
        "main": "main course",
        "main courses": "main course",
        "beverages": "beverage",
        "drinks": "beverage",
        "breads": "bread",
        "snacks": "snack",
        "biryanis": "biryani",
    }
    return aliases.get(cleaned, cleaned)


def _matches_dietary_restrictions(dish: Dish, dietary_restrictions: Optional[str]) -> bool:
    if not dietary_restrictions:
        return True
    restriction_text = dietary_restrictions.strip().lower()
    if not restriction_text:
        return True

    dish_blob = " ".join(
        filter(None, [dish.name, dish.description, dish.dietary_info, dish.category])
    ).lower()

    if "jain" in restriction_text:
        if dish.food_type.lower() != "vegetarian":
            return False
        if any(term in dish_blob for term in ("onion", "garlic", "potato")):
            return False

    if "nut-free" in restriction_text or "no nuts" in restriction_text or "nut allergy" in restriction_text:
        if any(term in dish_blob for term in ("cashew", "almond", "peanut", "pistachio", "walnut", "nut")):
            return False

    if "dairy-free" in restriction_text or "vegan" in restriction_text:
        if dish.food_type.lower() != "vegetarian":
            return False
        if any(term in dish_blob for term in ("paneer", "butter", "cream", "milk", "ghee", "cheese", "curd")):
            return False

    if "gluten-free" in restriction_text:
        if any(term in dish_blob for term in ("naan", "roti", "wheat", "maida", "bread", "paratha")):
            return False

    return True


def _build_dish_reason(
    dish: Dish,
    event_type: Optional[str] = None,
    max_price: Optional[float] = None,
    dietary_restrictions: Optional[str] = None,
) -> str:
    parts = [f"{dish.food_type} {dish.category.lower()}"]
    if dish.cuisine:
        parts.append(f"in {dish.cuisine} cuisine")
    if max_price is not None:
        parts.append(f"within ₹{max_price:.2f}/serving (listed at ₹{float(dish.price_per_serving):.2f})")
    else:
        parts.append(f"priced at ₹{float(dish.price_per_serving):.2f}/serving")
    if event_type:
        parts.append(f"suitable for {event_type}")
    if dietary_restrictions:
        parts.append(f"compatible with {dietary_restrictions}")
    return ", ".join(parts) + "."


def serialize_dish_recommendation(
    dish: Dish,
    event_type: Optional[str] = None,
    max_price: Optional[float] = None,
    dietary_restrictions: Optional[str] = None,
) -> dict:
    return {
        "dish_id": dish.id,
        "dish_name": dish.name,
        "category": dish.category,
        "food_type": dish.food_type,
        "cuisine": dish.cuisine,
        "serving_size": dish.serving_size,
        "price_per_serving": float(dish.price_per_serving),
        "description": dish.description,
        "image_url": dish.image_url,
        "reason": _build_dish_reason(
            dish,
            event_type=event_type,
            max_price=max_price,
            dietary_restrictions=dietary_restrictions,
        ),
    }


def recommend_dishes(
    db: Session,
    category: Optional[str] = None,
    food_type: Optional[str] = None,
    cuisine: Optional[str] = None,
    max_price: Optional[float] = None,
    categories: Optional[list[str]] = None,
    dietary_restrictions: Optional[str] = None,
    search_query: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: Optional[int] = None,
):
    query = db.query(Dish).filter(Dish.is_available == True)

    normalized_food = normalize_food_type(food_type)
    if normalized_food and normalized_food != "mixed":
        query = query.filter(Dish.food_type.ilike(normalized_food))

    if cuisine:
        query = query.filter(Dish.cuisine.ilike(f"%{cuisine.strip()}%"))

    if max_price is not None:
        query = query.filter(Dish.price_per_serving <= max_price)

    dishes = query.order_by(Dish.price_per_serving.asc(), Dish.id.asc()).all()

    target_categories: set[str] = set()
    if category:
        target_categories.add(normalize_category(category) or "")
    if categories:
        for cat in categories:
            norm = normalize_category(cat)
            if norm:
                target_categories.add(norm)

    filtered: list[Dish] = []
    for dish in dishes:
        if target_categories:
            dish_cat_norm = normalize_category(dish.category)
            raw_cat = dish.category.strip().lower()
            if dish_cat_norm not in target_categories and raw_cat not in target_categories:
                continue

        if search_query:
            q_lower = search_query.strip().lower()
            haystack = " ".join(
                filter(None, [dish.name, dish.description, dish.category, dish.cuisine])
            ).lower()
            if q_lower not in haystack:
                continue

        if not _matches_dietary_restrictions(dish, dietary_restrictions):
            continue

        filtered.append(dish)

    if limit is not None and limit > 0:
        filtered = filtered[:limit]

    return [
        serialize_dish_recommendation(
            dish,
            event_type=event_type,
            max_price=max_price,
            dietary_restrictions=dietary_restrictions,
        )
        for dish in filtered
    ]
