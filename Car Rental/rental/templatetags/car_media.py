from django import template
from django.templatetags.static import static

register = template.Library()

CATEGORY_IMAGES = {
    "suv": "images/car-suv.jpg",
    "4x4": "images/car-suv.jpg",
    "crossover": "images/car-suv.jpg",
    "sport": "images/car-sports.jpg",
    "coupe": "images/car-sports.jpg",
    "luxury": "images/car-sports.jpg",
    "convertible": "images/car-sports.jpg",
    "compact": "images/car-compact.jpg",
    "economy": "images/car-compact.jpg",
    "hatchback": "images/car-compact.jpg",
    "sedan": "images/car-sedan.jpg",
}

FALLBACK_IMAGES = [
    "images/car-sedan.jpg",
    "images/car-suv.jpg",
    "images/car-sports.jpg",
    "images/car-compact.jpg",
]


@register.simple_tag
def car_image_url(car):
    """Return a high-resolution local static image URL matched to the car's category."""
    cat_name = ""
    if car and getattr(car, "category", None):
        cat_name = (car.category.category_name or "").lower()

    for keyword, path in CATEGORY_IMAGES.items():
        if keyword in cat_name:
            return static(path)

    car_id = getattr(car, "car_id", 0) or 0
    return static(FALLBACK_IMAGES[car_id % len(FALLBACK_IMAGES)])
