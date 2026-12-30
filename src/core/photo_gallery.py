"""Built-in visual references. Only these local, shipped assets may reach Images."""
from pathlib import Path

_GALLERY = Path(__file__).resolve().parents[1] / "webapp/static/img/studio"

# The order is also the editorial order of the unfiltered feed.
EXAMPLES = {
    "neonface": ("people", "Розовый свет", "Rose light"),
    "night": ("city", "Токио на закате", "Tokyo at dusk"),
    "splash": ("objects", "Красный на красном", "Red on red"),
    "outdoor": ("nature", "Дорога в каньоне", "Canyon road"),
    "warm": ("people", "Тёмная студия", "Dark studio"),
    "sea": ("nature", "С высоты", "From above"),
    "portrait2": ("people", "На крыше", "Rooftop portrait"),
    "film": ("city", "Ночной неон", "Midnight neon"),
    "rose": ("nature", "Солнечное утро", "Sunlit morning"),
    "fashion": ("people", "Уличная мода", "Street fashion"),
    "scent": ("objects", "Свет сквозь стекло", "Through glass"),
    "paris": ("city", "Париж в сумерках", "Paris at twilight"),
    "portrait": ("people", "Синий контур", "Blue rim light"),
    "mist": ("nature", "Лес у воды", "Forest reflections"),
    "car": ("city", "В движении", "In motion"),
    "food": ("objects", "Завтрак в кафе", "Café breakfast"),
    "bw": ("people", "Золотой макияж", "Golden makeup"),
    "canyon": ("nature", "Млечный Путь", "Milky Way"),
    "product": ("objects", "Минимализм", "Minimalism"),
    "tokyo": ("city", "После дождя", "After the rain"),
    "street": ("people", "Деним", "Denim"),
    "snow": ("nature", "Северное сияние", "Northern lights"),
    "house": ("city", "Вечерний фасад", "Evening architecture"),
    "coffee": ("objects", "Кофе с друзьями", "Coffee with friends"),
}


def example_path(key: str) -> Path:
    if key not in EXAMPLES:
        raise ValueError("unknown photo example")
    return _GALLERY / f"{key}.webp"


def gallery(lang: str) -> list[dict[str, str]]:
    return [{"id": key, "group": group, "title": en if lang == "en" else ru}
            for key, (group, ru, en) in EXAMPLES.items()]
