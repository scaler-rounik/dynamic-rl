"""Seed stock images into the database."""

from sqlalchemy.orm import Session

from app.models.stock_image import StockImage

STOCK_IMAGES_PATH = "/images/stock/photos"

CATEGORIES: list[str] = [
    "innovation",
    "wildlife",
    "mountain",
    "food",
    "equipment",
    "sunlight",
    "nature",
    "business",
    "technology",
]

CATEGORY_TITLES: dict[str, list[str]] = {
    "innovation": [
        "Light bulb on blue background",
        "Circuit board closeup",
        "Robot arm in factory",
        "VR headset on table",
        "3D printer in action",
        "Drone flying over city",
        "Smart home device",
        "Hologram display",
        "AI neural network visualization",
        "Futuristic car concept",
        "Quantum computing chip",
        "Biotech lab equipment",
        "Augmented reality glasses",
        "Wearable tech bracelet",
        "Space satellite in orbit",
    ],
    "wildlife": [
        "Lion resting on savanna",
        "Eagle soaring over mountains",
        "Dolphin jumping from water",
        "Butterfly on purple flower",
        "Red fox in snowy forest",
        "Elephant at watering hole",
        "Owl perched on branch",
        "Sea turtle swimming",
        "Deer in morning mist",
        "Parrot in tropical forest",
        "Wolf howling at moon",
        "Penguin colony on ice",
        "Cheetah running in grassland",
        "Hummingbird at flower",
        "Bear catching salmon",
    ],
    "mountain": [
        "Snow-capped peak at sunrise",
        "Mountain lake reflection",
        "Hiking trail through alpine meadow",
        "Misty mountain range",
        "Rocky cliff face",
        "Mountain cabin in winter",
        "Aerial view of mountain valley",
        "Wildflowers on mountain slope",
        "Mountain stream waterfall",
        "Sunset behind mountain silhouette",
        "Glacial mountain landscape",
        "Mountain road winding up",
        "Cloud-covered mountain top",
        "Mountain forest in autumn",
        "Starry sky over mountain",
    ],
    "food": [
        "Fresh salad bowl",
        "Artisan bread loaves",
        "Colorful macarons display",
        "Sushi platter arrangement",
        "Coffee and pastry on table",
        "Fresh fruit market stand",
        "Grilled steak dinner",
        "Homemade pasta preparation",
        "Chocolate dessert plating",
        "Farmers market vegetables",
        "Breakfast pancake stack",
        "Asian noodle soup bowl",
        "Pizza fresh from oven",
        "Tropical smoothie bowl",
        "Cheese and wine pairing",
    ],
    "equipment": [
        "Professional camera setup",
        "Workshop tools on wall",
        "Laboratory microscope",
        "Industrial machinery closeup",
        "Music studio equipment",
        "Medical instruments tray",
        "Construction crane at site",
        "Telescope pointed at sky",
        "Kitchen appliances display",
        "Fitness gym equipment",
        "Welding sparks flying",
        "Vintage typewriter",
        "Dental office instruments",
        "Audio mixing console",
        "Scientific measurement tools",
    ],
    "sunlight": [
        "Golden hour beach scene",
        "Sunbeams through forest",
        "Sunrise over ocean horizon",
        "Sunflower field in summer",
        "Light streaming through window",
        "Sunset silhouette landscape",
        "Sun rays through clouds",
        "Warm light on wheat field",
        "Backlit morning dew drops",
        "Solar panels in sunshine",
        "Lens flare over meadow",
        "Dawn breaking over hills",
        "Sunlit garden path",
        "Amber sunset cityscape",
        "Light and shadow patterns",
    ],
    "nature": [
        "Tropical rainforest canopy",
        "Cherry blossom tree",
        "Desert sand dunes",
        "Coral reef underwater",
        "Autumn leaves on ground",
        "Misty forest morning",
        "Waterfall in green valley",
        "Wildflower meadow bloom",
        "Frozen lake in winter",
        "Palm trees on beach",
        "Moss-covered stones",
        "River flowing through canyon",
        "Lavender field in bloom",
        "Northern lights aurora",
        "Bamboo forest pathway",
    ],
    "business": [
        "Modern office workspace",
        "Team meeting in conference room",
        "Laptop on minimalist desk",
        "Handshake business deal",
        "Charts and graphs on screen",
        "Coworking space interior",
        "Business presentation setup",
        "Professional networking event",
        "Startup team brainstorming",
        "Financial district skyline",
        "Coffee shop remote work",
        "Planning notes on whiteboard",
        "Executive briefcase",
        "Video conference call",
        "Corporate building exterior",
    ],
    "technology": [
        "Coding on dual monitors",
        "Server room data center",
        "Smartphone on dark background",
        "Circuit board macro shot",
        "Fiber optic light cables",
        "Laptop keyboard closeup",
        "Cloud computing concept",
        "Digital tablet with stylus",
        "Network switch with cables",
        "Gaming setup with RGB lights",
        "Microchip semiconductor",
        "Smartwatch on wrist",
        "USB cables collection",
        "E-commerce website design",
        "Bluetooth speaker device",
    ],
}


def seed_stock_images(db: Session) -> None:
    """Seed stock images for all 9 categories (15 per category, 135 total)."""
    existing_count: int = db.query(StockImage).count()
    if existing_count > 0:
        print(f"    Stock images already seeded ({existing_count} records), skipping.")
        return

    images: list[StockImage] = []

    for category in CATEGORIES:
        titles: list[str] = CATEGORY_TITLES[category]
        for i in range(1, 16):
            is_premium: bool = i > 12  # last 3 per category are premium
            image: StockImage = StockImage(
                url=f"{STOCK_IMAGES_PATH}/{category}/{category}_{i}.jpg",
                title=titles[i - 1],
                category=category,
                premium=is_premium,
            )
            images.append(image)

    db.add_all(images)
    db.flush()
    print(f"    Seeded {len(images)} stock images across {len(CATEGORIES)} categories")
