"""Recipe Book - a desktop cooking app built with Python and Tkinter.

Features
    * Loads recipe data from the API providers enabled in this version
    * Uses paginated recipe cards and limited background image downloads for smoother browsing
    * Browse meals returned by TheMealDB across all first letters (subject to API access limits)
    * Search by dish, ingredient, category, country or region across both APIs
    * Food photos loaded directly from each TheMealDB meal record
    * Full ingredient lists and step-by-step instructions from API records
    * Servings stepper that rescales every ingredient automatically
    * "Watch video" button that opens a YouTube search for the dish
    * Recent dishes tab and favourites that are remembered between sessions

For the three-API version, paste your Spoonacular key into SPOONACULAR_API_KEY near the beginning of this file.

The code is organised with object-oriented programming (OOP):

    MODEL classes (hold the data and the rules - no screen code)
        Ingredient     one line of a shopping list, can scale itself
        Recipe         one dish: ingredients, steps, timings
        RecipeBook     the whole collection, knows how to search and filter
        FavoriteStore  remembers favourites in a small file on disk

    VIEW classes (draw things on the screen)
        RoundCard      a rounded box that other widgets sit inside
        ScrollableFrame  a frame that scrolls with the mouse wheel
        RecipeCard     the small tile shown in the main grid
        RecipeWindow   the in-app recipe detail page
        RecipeApp      the main window that ties everything together
j
Tkinter and the Python standard library are used. Install Pillow to display downloaded JPG photos: python -m pip install pillow.
"""

# ---------------------------------------------------------------- imports
#    allow you to use a functinality from another python libiary
import json                          # save/load favourites as text
import os                            # read API keys from environment variables
import queue                         # safely send background results to Tkinter
import re                            # parse API recipe servings and instructions
import threading                     # load food photos without freezing the window
import time                           # timestamp recent recipes and expire them after 48 hours
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.request                # download recipe photos from TheMealDB
import tkinter as tk                 # the window toolkit that ships with Python
from tkinter import ttk, simpledialog, messagebox  # themed dropdowns and API-key prompt
import webbrowser                    # opens links in your default browser
from dataclasses import dataclass, field    # shortcut for classes that mainly store data
from pathlib import Path             # file locations
from typing import List, Optional    # type hints: they document what a value should be
from urllib.parse import quote_plus, urlencode  # makes text safe to put inside a web address
from html import unescape
from html.parser import HTMLParser


# ---------------------------------------------------------------- theme
# the theme class stores all of the colours and fonts used throughout the program

class Theme:
    """Every colour and font in one place, so the whole look can be changed here."""

    BG = "#0B1220"            # window background
    CARD = "#131C2E"          # normal card
    CARD_HOVER = "#182440"    # card colour when the mouse is over it
    CARD2 = "#1A2744"         # slightly lighter panels
    TILE = "#1B2640"          # small info tiles
    BORDER = "#22304D"        # thin outlines
    ACCENT = "#FF8A4C"        # warm orange - the "food" colour
    ACCENT_HOVER = "#FFA170"  # lighter orange for hover effects
    TEXT = "#E8EEFA"          # main text
    MUTED = "#7F8CA8"         # secondary text
    GREEN = "#4ADE80"         # "easy"
    GOLD = "#FFC83D"          # "medium"
    RED = "#FF6B6B"           # "hard" and the favourite heart
    FONT = "Segoe UI"         # Tk falls back to a similar font if this is missing
    EMOJI = "Segoe UI Emoji"


# Where favourites are saved: a hidden file in your home folder.
# it crates all of the locations and resources your application needs
# Path.home() finds the current users home folder

CONFIG_PATH = Path.home() / ".recipe_book.json"
RECENT_PATH = Path.home() / ".recipe_book_recent.json"
RECENT_MAX_AGE_SECONDS = 2 * 24 * 60 * 60  # keep recently opened recipes for 48 hours
IMAGE_CACHE = Path.home() / ".recipe_book_images"
IMAGE_EXECUTOR = ThreadPoolExecutor(max_workers=2)
UI_CALLBACKS = queue.Queue()

# this function help your program commmunicate between background tasks and the graphical inferface.

def dispatch_to_ui(widget, callback) -> None:
    """Queue a widget update for the main Tkinter thread."""
    UI_CALLBACKS.put((widget, callback))


# TheMealDB provides recipes from many countries and regions.
# The public key "1" is for learning/testing. Replace it with your supporter key
# if you need TheMealDB's full catalogue access beyond the free API limits.

#these are the addresses and configuration needed to to connect the three API's

THEMEALDB_API_KEY = "1"
THEMEALDB_BASE = f"https://www.themealdb.com/api/json/v1/{THEMEALDB_API_KEY}"

# Spoonacular is enabled in the three-API version when its key is supplied above.
SPOONACULAR_BASE = "https://api.spoonacular.com"

# ---------------------------------------------------------------- API KEYS
# Paste your personal keys between the quotation marks below.
# These settings are near the beginning of the file so they are easy to find.
# Keep this file private: anyone who receives it can see the keys.
API_NINJAS_API_KEY = "PASTE_YOUR_API_NINJAS_KEY_HERE"
SPOONACULAR_API_KEY = "PASTE_YOUR_SPOONACULAR_KEY_HERE"

# API Ninjas recipe search. The key is sent in the X-Api-Key request header.
API_NINJAS_RECIPE_URL = "https://api.api-ninjas.com/v3/recipe"
# This value is set separately in each generated version:
APP_API_MODE = "all_three"  # fixed provider selection for this version

# Display names are country names; TheMealDB often stores the corresponding
# cuisine adjective (for example, "Nigerian" rather than "Nigeria").

# this country is important for the country search system
# this dictonary converts the country names into the format expected bt TheMealDB
COUNTRY_TO_THEMEALDB_AREA = {
    "united states": "American", "united kingdom": "British", "canada": "Canadian",
    "china": "Chinese", "croatia": "Croatian", "netherlands": "Dutch",
    "egypt": "Egyptian", "philippines": "Filipino", "france": "French",
    "greece": "Greek", "india": "Indian", "ireland": "Irish",
    "italy": "Italian", "jamaica": "Jamaican", "japan": "Japanese",
    "malaysia": "Malaysian", "mexico": "Mexican", "poland": "Polish",
    "portugal": "Portuguese", "russia": "Russian", "spain": "Spanish",
    "thailand": "Thai", "turkey": "Turkish", "ukraine": "Ukrainian",
    "vietnam": "Vietnamese", "nigeria": "Nigerian", "niger": "Nigerien",
    "ghana": "Ghanaian", "senegal": "Senegalese", "kenya": "Kenyan",
    "ethiopia": "Ethiopian", "south africa": "South African",
    "morocco": "Moroccan", "tunisia": "Tunisian", "cameroon": "Cameroonian",
    "uganda": "Ugandan", "tanzania": "Tanzanian", "algeria": "Algerian",
    "ivory coast": "Ivorian", "zimbabwe": "Zimbabwean", "zambia": "Zambian",
    "rwanda": "Rwandan", "botswana": "Botswanan",
}
THEMEALDB_AREA_TO_COUNTRY = {v.casefold(): k.title() for k, v in COUNTRY_TO_THEMEALDB_AREA.items()}
THEMEALDB_AREA_TO_COUNTRY.update({
    "american": "United States", "british": "United Kingdom", "canadian": "Canada",
    "chinese": "China", "croatian": "Croatia", "dutch": "Netherlands",
    "filipino": "Philippines", "french": "France", "greek": "Greece",
    "indian": "India", "irish": "Ireland", "italian": "Italy",
    "jamaican": "Jamaica", "japanese": "Japan", "malaysian": "Malaysia",
    "mexican": "Mexico", "polish": "Poland", "portuguese": "Portugal",
    "russian": "Russia", "spanish": "Spain", "thai": "Thailand",
    "turkish": "Turkey", "ukrainian": "Ukraine", "vietnamese": "Vietnam",
})

# this dictonary stores specific dish names that your program can search for when someone selects
# a country the code need this because not every API returns a dish from spesfic country
COUNTRY_DISH_QUERIES = {
    # Use several specific Nigerian dish names. TheMealDB's area filter does
    # not consistently return Nigerian meals, so these title searches are an
    # important fallback rather than relying on the cuisine endpoint alone.
    "nigeria": [
        "Jollof rice", "Egusi soup", "Suya", "Moi moi", "Akara", "Efo riro",
        "Ofada rice", "Puff puff", "Banga soup", "Nigerian pepper soup",
        "Afang soup", "Oha soup", "Nkwobi", "Isi ewu", "Yam porridge",
    ],
    "niger": ["Dambou", "Nigerien stew", "Kilishi", "Tuwo", "Nigerien food"],
    "ghana": ["Waakye", "Banku", "Kelewele", "Fufu", "Red red"],
    "senegal": ["Thieboudienne", "Yassa chicken", "Mafe", "Senegalese food"],
    "kenya": ["Ugali", "Nyama choma", "Sukuma wiki", "Githeri"],
    "ethiopia": ["Doro wat", "Injera", "Shiro", "Tibs"],
    "south africa": ["Bobotie", "Bunny chow", "Boerewors", "Chakalaka"],
    "morocco": ["Moroccan tagine", "Couscous", "Harira", "Pastilla"],
    "tunisia": ["Brik", "Lablabi", "Tunisian couscous"],
    "egypt": ["Koshari", "Ful medames", "Molokhia", "Hawawshi"],
    "cameroon": ["Ndole", "Achu", "Eru", "Poulet DG"],
    "uganda": ["Matoke", "Luwombo", "Rolex Ugandan food"],
    "tanzania": ["Tanzanian pilau", "Ugali", "Chipsi mayai"],
    "algeria": ["Chorba", "Chakhchoukha", "Rechta"],
    "ivory coast": ["Attieke", "Kedjenou", "Ivorian food"],
    "zimbabwe": ["Sadza", "Dovi", "Muriwo unedovi"],
    "zambia": ["Nshima", "Ifisashi", "Zambian food"],
    "rwanda": ["Isombe", "Brochettes", "Rwandan food"],
    "botswana": ["Seswaa", "Bogobe", "Vetkoek"],
}
COUNTRY_OPTIONS = ["Nigeria", "Niger", "Ghana", "Senegal", "Kenya", "Ethiopia",
    "South Africa", "Morocco", "Tunisia", "Egypt", "Cameroon", "Uganda",
    "Tanzania", "Algeria", "Ivory Coast", "Zimbabwe", "Zambia", "Rwanda", "Botswana"]

# (L.190-193) this fdunction standardises country names

def canonical_country_name(value: str) -> str:
    """Convert an API cuisine adjective into the country name used in the UI."""
    clean = " ".join(str(value or "").strip().split())      # str(value or "" converts the supplied value into text)
    return THEMEALDB_AREA_TO_COUNTRY.get(clean.casefold(), clean)

# (L.198-201) this checks weather you have entered a real API key if the place holder is still there, 
# the function returns an empty string 

def load_spoonacular_key() -> str:
    """Return the key configured near the beginning of this file."""
    value = SPOONACULAR_API_KEY.strip()
    return "" if value == "PASTE_YOUR_SPOONACULAR_KEY_HERE" else value

# The function communicates with the spoonacular API

def spoonacular_request(endpoint: str, api_key: str, **params): # api_key: str stores the API key
    """Call a Spoonacular endpoint using its documented x-api-key header."""
    query = urlencode(params)
    url = f"{SPOONACULAR_BASE}/{endpoint}" + (f"?{query}" if query else "")
    request = urllib.request.Request(url, headers={
        "User-Agent": "RecipeBook/1.0", "x-api-key": api_key,
        "Accept": "application/json",
    })
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))
    
# this class removes HTML formatting from recipe instructions somethies API's return instructions containing HTML elements

class _HTMLText(HTMLParser):
    """Small helper that turns API instruction HTML into readable plain text."""
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_data(self, data):
        value = data.strip()
        if value:
            self.parts.append(value)

# This function converts Spoonacular's recipe information into your 
# application standard Rcipe object this is 
# important because the three API's do not necessarily return information in the same format

def spoonacular_recipe_from_api(data: dict, requested_area: str = "") -> "Recipe":
    """Convert Spoonacular's complexSearch result into the app's shared Recipe model."""
    ingredients = []
    for item in data.get("extendedIngredients") or []:
        amount = item.get("amount")     # retrives the ingrigent quantity
        try:
            amount = float(amount) if amount is not None else None
        except (TypeError, ValueError):
            amount = None
        ingredients.append(Ingredient(amount, str(item.get("unit") or ""),
                                      str(item.get("name") or item.get("original") or "ingredient")))

    instructions = data.get("instructions") or ""
    parser = _HTMLText()
    try:
        parser.feed(unescape(instructions))
        instruction_text = " ".join(parser.parts)
    except Exception:
        instruction_text = instructions
    steps = []
    for section in data.get("analyzedInstructions") or []:
        for step in section.get("steps") or []:
            text = str(step.get("step") or "").strip()
            if text:
                steps.append(text)
    if not steps and instruction_text:
        steps = [part.strip() for part in instruction_text.split(". ") if part.strip()]
    if not steps:
        steps = ["Spoonacular did not provide cooking instructions for this result."]

    cuisines = data.get("cuisines") or []
    cuisine = ", ".join(cuisines) if cuisines else (requested_area or "International")
    dish_types = data.get("dishTypes") or []
    return Recipe(
        name=data.get("title") or "Unknown meal", emoji="🍽️",
        category=(dish_types[0].title() if dish_types else "International"),
        cuisine=cuisine, minutes=int(data.get("readyInMinutes") or 0),
        difficulty="Not rated", servings=int(data.get("servings") or 2),
        ingredients=ingredients, steps=steps,
        tip="Recipe information supplied by Spoonacular.",
        image_url=data.get("image") or "",
        meal_id=f"spoonacular_{data.get('id', '')}",
        source="Spoonacular", source_url=data.get("sourceUrl") or "",
        area_tags=[requested_area] if requested_area else [],
    )

# this section preforms similar work to the spoonacular section, but communicates with API Ninjas

def load_api_ninjas_key() -> str:
    """Return the API Ninjas key configured near the beginning of this file."""
    value = API_NINJAS_API_KEY.strip()
    return "" if value == "PASTE_YOUR_API_NINJAS_KEY_HERE" else value


def api_ninjas_request(api_key: str, title: str) -> list:
    """Search API Ninjas' Recipe API by recipe title."""
    query = urlencode({"title": title})
    request = urllib.request.Request(
        f"{API_NINJAS_RECIPE_URL}?{query}",
        headers={"X-Api-Key": api_key, "User-Agent": "RecipeBook/1.0"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if isinstance(payload, dict):
        if payload.get("error"):
            raise ValueError(str(payload["error"]))
        return payload.get("results") or []
    return payload if isinstance(payload, list) else []


def api_ninjas_recipe_from_api(data: dict, requested_area: str = "") -> "Recipe":
    """Convert an API Ninjas recipe into the app's common Recipe model."""
    ingredients = []
    for item in data.get("ingredients") or []:
        if isinstance(item, dict):
            amount = item.get("quantity")
            try:
                amount = float(amount) if amount is not None else None
            except (TypeError, ValueError):
                amount = None
            ingredients.append(Ingredient(amount, str(item.get("unit") or ""),
                                          str(item.get("name") or "ingredient")))
        elif item:
            ingredients.append(Ingredient(None, "", str(item)))

    raw_steps = data.get("instructions") or []
    if isinstance(raw_steps, str):
        steps = [part.strip() for part in re.split(r"\n+|(?<=[.!?])\s+", raw_steps) if part.strip()]
    else:
        steps = [str(step).strip() for step in raw_steps if str(step).strip()]
    if not steps:
        steps = ["No cooking instructions were supplied by API Ninjas for this recipe."]

    raw_servings = data.get("servings") or 2
    match = re.search(r"\d+", str(raw_servings))
    servings = int(match.group()) if match else 2
    title = str(data.get("title") or "Unknown meal")
    slug = re.sub(r"[^a-z0-9]+", "_", title.casefold()).strip("_")
    return Recipe(
        name=title, emoji="🍽️", category="International",
        cuisine=requested_area or "International", minutes=0,
        difficulty="Not rated", servings=max(1, servings),
        ingredients=ingredients, steps=steps,
        tip="Recipe information supplied by API Ninjas.", image_url="",
        meal_id=f"api_ninjas_{slug}", source="API Ninjas",
        source_url="https://api-ninjas.com/api/recipe",
        area_tags=[requested_area] if requested_area else [],
    )

# this sends requests to TheMealDB

def themealdb_request(endpoint: str, **params):
    """Request JSON data from TheMealDB, returning a Python dictionary."""
    from urllib.parse import urlencode
    url = f"{THEMEALDB_BASE}/{endpoint}?{urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": "RecipeBook/1.0"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def meal_from_api(data: dict, requested_area: str = "") -> "Recipe":        # this function converts a TheMealDb response into a recipe odject.
    """Convert a TheMealDB result into the Recipe format used by this app."""
    ingredients = []
    for number in range(1, 21):
        name = (data.get(f"strIngredient{number}") or "").strip()
        measure = (data.get(f"strMeasure{number}") or "").strip()
        if name:
            # API measurements are text, so keep them in the ingredient name.
            ingredients.append(Ingredient(None, "", f"{measure} {name}".strip()))
    instructions = (data.get("strInstructions") or "No instructions were supplied by the API.")
    steps = [part.strip() for part in instructions.replace("\r", "\n").split("\n") if part.strip()]
    if len(steps) <= 1:
        steps = [part.strip() for part in instructions.split(". ") if part.strip()]
    return Recipe(
        name=data.get("strMeal") or "Unknown meal",
        emoji="🍽️",
        category=data.get("strCategory") or "International",
        cuisine=data.get("strArea") or "International",
        minutes=0,
        difficulty="Not rated",
        servings=2,
        ingredients=ingredients,
        steps=steps,
        tip="Recipe information and photo supplied by TheMealDB.",
        image_url=data.get("strMealThumb") or "",
        meal_id=str(data.get("idMeal") or ""),
        area_tags=[requested_area] if requested_area else [],
    )


def is_non_alcoholic_drink(recipe: "Recipe") -> bool:
    """Keep the Drinks category to clearly non-alcoholic beverages."""
    if recipe.category.strip().casefold() != "drinks":
        return False
    alcoholic_terms = (
        "vodka", "rum", "gin", "tequila", "whiskey", "whisky", "bourbon",
        "brandy", "wine", "champagne", "prosecco", "beer", "ale", "lager",
        "cider", "sake", "vermouth", "liqueur", "schnapps", "bitters",
        "absinthe", "mead", "alcohol", "cocktail",
    )
    searchable = " ".join(
        [recipe.name] + [ingredient.name for ingredient in recipe.ingredients]
    ).casefold()
    return not any(term in searchable for term in alcoholic_terms)


# Photo lookup for the built-in dishes (they ship without an image URL).
# Order tried: Wikipedia article image -> Spoonacular (if key set) -> TheMealDB.

# This dictonary provides alternative search names for dishes 
# for example Moi Mio might also be listed as Moin Moin

BUILTIN_PHOTO_TITLES = {
    "Jollof Rice": ["Jollof rice"],
    "Egusi Soup": ["Egusi", "Egusi soup"],
    "Suya": ["Suya"],
    "Moi Moi": ["Moin moin", "Moi moi"],
    "Akara": ["Akara"],
    "Efo Riro": ["Efo riro", "Efo (dish)"],
    "Puff Puff": ["Puff-puff", "Puff puff"],
    "Nigerian Pepper Soup": ["Pepper soup", "Nigerian pepper soup"],
    "Nigerian Fried Rice": ["Nigerian fried rice", "Fried rice"],
    "Coconut Rice": ["Coconut rice"],
    "Ofada Rice and Ayamase": ["Ofada rice"],
    "Nigerian White Rice and Stew": ["Nigerian stew", "Rice and stew"],
    "Pounded Yam": ["Pounded yam"],
    "Amala": ["Amala"],
    "Eba": ["Eba"],
    "Fufu": ["Fufu"],
    "Semovita": ["Semolina", "Semovita"],
    "Ogbono Soup": ["Ogbono soup", "Ogbono"],
    "Okra Soup": ["Okra soup"],
    "Banga Soup": ["Banga soup", "Banga (soup)"],
    "Oha Soup": ["Oha soup", "Ofe oha"],
    "Afang Soup": ["Afang soup", "Afang"],
    "Edikang Ikong": ["Edikang Ikong", "Edikang ikong soup"],
    "Bitterleaf Soup": ["Bitterleaf soup", "Ofe onugbu"],
    "Nsala Soup": ["Nsala soup", "White soup"],
    "Nkwobi": ["Nkwobi"],
    "Isi Ewu": ["Isi ewu"],
    "Asun": ["Asun"],
    "Boli": ["Boli (food)", "Bole (food)"],
    "Dodo": ["Dodo (food)", "Fried plantain"],
    "Yam Porridge (Asaro)": ["Yam porridge", "Asaro"],
    "Beans Porridge": ["Beans porridge", "Ewa riro"],
    "Ewa Agoyin": ["Ewa agoyin"],
    "Gizdodo": ["Gizdodo"],
    "Ukwa": ["Ukwa", "African breadfruit"],
    "Chin Chin": ["Chin chin"],
    "Nigerian Meat Pie": ["Nigerian meat pie", "Meat pie"],
    "Scotch Egg": ["Scotch egg"],
    "Nigerian Egg Roll": ["Nigerian egg roll", "Egg roll (Nigerian)"],
    "Kuli Kuli": ["Kuli-kuli", "Kuli kuli"],
}
PHOTO_USER_AGENT = "RecipeBook/1.0 (desktop recipe app; Python urllib)"

# this function sends a request to an online service and returnse the response as JSON 
# it os used by the photo search functions

def _json_get(url: str, headers: Optional[dict] = None):
    request = urllib.request.Request(url, headers={"User-Agent": PHOTO_USER_AGENT,
                                                   "Accept": "application/json",
                                                   **(headers or {})})
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))

# this searches wikimedia commons for a phpotgraph of a particular dish
# this is usefull because two differnt dishes can somethimes have farmiliar names

def _commons_dish_photo(recipe: "Recipe") -> str:
    """Search Wikimedia Commons for a dish-specific food photograph.

    Including the country/cuisine in the search helps distinguish dishes with
    short or ambiguous names. Only actual image files are considered.
    """
    country = next((tag for tag in (recipe.area_tags or [])
                    if tag.casefold() not in {recipe.cuisine.casefold(), "built-in"}), "")
    query = " ".join(part for part in (recipe.name, country, "traditional food dish") if part)
    params = urlencode({
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": 8,
        "prop": "imageinfo", "iiprop": "url|mime", "iiurlwidth": 640,
    })
    try:
        payload = _json_get("https://commons.wikimedia.org/w/api.php?" + params)
        pages = (payload.get("query") or {}).get("pages") or {}
        for page in sorted(pages.values(), key=lambda item: item.get("index", 999)):
            info = (page.get("imageinfo") or [{}])[0]
            mime = info.get("mime", "")
            url = info.get("thumburl") or info.get("url") or ""
            if mime.startswith("image/") and url:   # if a suitable image is found, it returnes it if the search fails, it returns an empty string.
                return url
    except Exception:
        pass
    return ""

# this function tries several surces to find an image 
# the orader is 
#1 wikimedia commons
#2 wikipedia
#3 spoonacular
#4 TheMealDB

def resolve_builtin_image_url(recipe: "Recipe") -> str:
    """Find a dish-specific photo for a built-in recipe; return '' if unavailable."""
    # Wikimedia Commons is searched with both the dish and its country so that
    # the new regional recipes do not all fall back to unrelated generic images.
    commons_url = _commons_dish_photo(recipe)
    if commons_url:
        return commons_url

    titles = BUILTIN_PHOTO_TITLES.get(recipe.name, [recipe.name])
    for title in titles:
        try:
            data = _json_get("https://en.wikipedia.org/api/rest_v1/page/summary/"
                             + quote_plus(title.replace(" ", "_"), safe="_()"))
            if data.get("type") == "disambiguation":
                continue
            url = (data.get("thumbnail") or {}).get("source") or \
                  (data.get("originalimage") or {}).get("source") or ""
            if url:
                return url
        except Exception:
            continue

    key = load_spoonacular_key()
    if key:
        try:
            payload = spoonacular_request("recipes/complexSearch", key,
                                          query=recipe.name, number=1)
            for item in payload.get("results") or []:
                if item.get("image"):
                    return item["image"]
        except Exception:
            pass
    try:
        meals = themealdb_request("search.php", s=recipe.name).get("meals") or []
        for meal in meals:
            if meal.get("strMealThumb"):
                return meal["strMealThumb"]
    except Exception:
        pass
    return ""

# this function downloads the photograph and saves it in your computer

def download_meal_image(recipe: "Recipe") -> Path:
    """Download the exact image URL attached to this API meal and return its cache path."""
    if not recipe.image_url and recipe.source == "Built-in":
        recipe.image_url = resolve_builtin_image_url(recipe)
    if not recipe.image_url:
        raise ValueError("No image URL was found for this meal.")
    IMAGE_CACHE.mkdir(parents=True, exist_ok=True)
    safe_id = recipe.meal_id or str(abs(hash(recipe.name)))
    image_path = IMAGE_CACHE / f"meal_{safe_id}_photo_v2.jpg"
    cache_is_valid = False
    if image_path.exists() and image_path.stat().st_size > 0:
        try:
            from PIL import Image
            with Image.open(image_path) as cached_image:
                cached_image.verify()
            cache_is_valid = True
        except Exception:
            # Older versions could leave incomplete downloads in the cache.
            try:
                image_path.unlink()
            except OSError:
                pass

    if not cache_is_valid:
        request = urllib.request.Request(
            recipe.image_url,
            headers={"User-Agent": PHOTO_USER_AGENT if "wikimedia.org" in recipe.image_url
                     else "RecipeBook/1.0",
                     "Referer": "https://spoonacular.com/" if recipe.source == "Spoonacular"
                     else "https://www.themealdb.com/"},
        )
        with urllib.request.urlopen(request, timeout=12) as response:
            image_bytes = response.read()
        if not image_bytes:
            raise ValueError("The image server returned an empty file.")
        temporary_path = image_path.with_suffix(".tmp")
        temporary_path.write_bytes(image_bytes)
        temporary_path.replace(image_path)
    return image_pathSS


# ================================================================ MODEL
# this funnction choses between singular and plural words
# for example the cpde can store "egg|eggs"
# if the quantity is one i =t returns egg 
# if the wuantity is 2 it returns eggs

def pick_form(text: str, value: float) -> str:
    """Choose singular or plural for words written as 'egg|eggs'.

    If the text has no '|' it is returned unchanged. A quantity of 1 or less
    uses the singular, anything bigger uses the plural.
    """
    if "|" not in text:
        return text
    singular, plural = text.split("|")
    return singular if value <= 1 else plural

# this function makes ingredient quantities easier to read
# instead of displaying akward decimals, it converts commmon fractions into cooking measurements
# eg
# 0.25 - 1/4
# 0.5  - 1/2
# 0.75 - 3/4
# 1.5 - 1 1/2

def format_amount(value: float) -> str:
    """Turn 1.5 into '1½', 0.25 into '¼', 3.0 into '3' - the way cooks write it."""
    fractions = {0.0: "", 0.25: "¼", 1 / 3: "⅓", 0.5: "½", 2 / 3: "⅔", 0.75: "¾"}
    whole = int(value)
    remainder = value - whole
    if remainder > 0.92:                      # 2.97 is really 3
        whole, remainder = whole + 1, 0.0
    # Find the nearest "nice" fraction to what is left over.
    nearest = min(fractions, key=lambda f: abs(f - remainder))
    if abs(nearest - remainder) <= 0.06:      # close enough: use the fraction symbol
        symbol = fractions[nearest]
        if whole == 0 and not symbol:
            return "0"
        return f"{whole if whole else ''}{symbol}"
    return f"{value:.1f}".rstrip("0").rstrip(".")   # otherwise show a tidy decimal

# this class represents one ingredient in a recipe 
# for example Ingrident(2, "cups", "flour") 
# stores Anount: 2
# Unit: cups
# Name: Flour

@dataclass
class Ingredient:
    """One line of an ingredient list, e.g. 2 cups flour.

    `amount` is None for things like 'salt, to taste'. Names and units may use
    the 'singular|plural' trick so scaling reads naturally ('1 egg', '2 eggs').
    """

    amount: Optional[float]
    unit: str
    name: str

    def amount_text(self, factor: float = 1.0) -> str:
        """The quantity column, scaled by `factor` (e.g. 2.0 doubles the recipe)."""
        if self.amount is None:
            return ""
        value = self.amount * factor
        return f"{format_amount(value)} {pick_form(self.unit, value)}".strip()

    def name_text(self, factor: float = 1.0) -> str:
        """The ingredient name, using the right singular/plural for the amount."""
        value = (self.amount or 1) * factor
        return pick_form(self.name, value)

# this class represents one complete dish 
# it stores all the information needed to display a recipe 

@dataclass
class Recipe:
    """A single dish with everything needed to cook it."""

    name: str
    emoji: str
    category: str
    cuisine: str
    minutes: int
    difficulty: str            # "Easy", "Medium" or "Hard"
    servings: int
    ingredients: List[Ingredient]
    steps: List[str]
    tip: str = ""
    yields: str = "servings"   # what the number counts: "cookies", "pizzas", ...
    image_url: str = ""         # exact meal thumbnail URL supplied by TheMealDB
    meal_id: str = ""           # stable API ID, used for image caching
    source: str = "TheMealDB"
    source_url: str = ""
    # Search tags are kept separate from a verified cuisine/origin. For example,
    # Spoonacular keyword matches can be shown under the country searched without
    # claiming that every returned recipe definitely originated there.
    area_tags: List[str] = field(default_factory=list)

# this property returns the known orogin associated with a recipe

    @property
    def origin(self) -> str:
        """Best-known traditional origin; some dishes have several competing claims."""
        origins = {
            "Fluffy Pancakes": "United States (modern breakfast style)",
            "Shakshuka": "North Africa; especially Tunisia and Libya, with wider Middle Eastern roots",
            "Avocado Toast with Poached Egg": "Modern café dish; no single agreed place of origin",
            "Chicken Caesar Salad": "Tijuana, Baja California, Mexico (created by an Italian-American restaurateur)",
            "Tomato Basil Soup": "Italy (regional tomato soups)",
            "Beef Tacos": "Mexico",
            "Spaghetti Carbonara": "Rome, Lazio, Italy",
            "Butter Chicken": "Delhi, India",
            "Egg Fried Rice": "China (fried-rice traditions)",
            "Margherita Pizza": "Naples, Campania, Italy",
            "Classic Beef Burger": "United States (modern hamburger development)",
            "Garlic Butter Shrimp": "Multiple coastal cuisines; no single agreed origin",
            "Pan-Seared Salmon": "A cooking method used in many regions; no single origin",
            "Tuna Poke Bowl": "Hawaii, United States",
            "Palak Paneer": "North India",
            "Chickpea Coconut Curry": "South Asian-inspired; this version has no single traditional origin",
            "Greek Salad": "Greece",
            "Chocolate Chip Cookies": "Whitman, Massachusetts, United States",
            "Tiramisu": "Veneto, Italy (often associated with Treviso)",
            "Banana Bread": "United States (popularised in the 1930s)",
            "Fresh Guacamole": "Mexico; avocado-based preparations have ancient Mesoamerican roots",
            "Homemade Hummus": "Levant / Eastern Mediterranean; exact origin is disputed",
            "Mango Lassi": "Punjab, Indian subcontinent",
            "Classic Lemonade": "Ancient and medieval Mediterranean/Middle Eastern drink traditions",
        }
        return origins.get(self.name, self.cuisine)

# this provides am a;ternative when the application cannot load a food photograph

    @property
    def image_search_url(self) -> str:
        """Open a web image search if an online food photo cannot be loaded."""
        return "https://www.google.com/search?tbm=isch&q=" + quote_plus(self.name + " food")

# this creates a Youtube search URL for the dish

    @property
    def video_url(self) -> str:
        """A YouTube search for this exact dish, so the link never goes out of date."""
        return "https://www.youtube.com/results?search_query=" + quote_plus(
            f"how to make {self.name} recipe"
        )


# this choses the colour associated with the diffculity level
# easy - green
# medium - gold or yelloy
# hard - red

    @property
    def difficulty_color(self) -> str:
        """Green for easy, gold for medium, red for hard."""
        return {"Easy": Theme.GREEN, "Medium": Theme.GOLD, "Hard": Theme.RED}.get(self.difficulty, Theme.MUTED)

# this function detrimnes weather a recipe matches a user's serch
# it searches through
# Recipe name
# Cuisine
# Category
# orogin
#country tags
#ingredient names

    def matches(self, query: str) -> bool:
        """True if the search text appears in the name, cuisine, category or ingredients."""
        query = query.strip().lower()
        if not query:
            return True
        haystack = [self.name, self.cuisine, self.category, self.origin]
        haystack.extend(self.area_tags)
        haystack += [pick_form(i.name, 2) for i in self.ingredients]
        return any(query in text.lower() for text in haystack)

# this class manages the collection of recipes 
# think of it as the main libary containing all the dishes your application knows about

class RecipeBook:
    """The collection of all recipes. It owns the searching and filtering rules."""

# the constructor function recives a list of recioes and stores in inside the class

    def __init__(self, recipes: List[Recipe]):
        self.recipes = recipes

    def categories(self) -> List[str]:
        """Category names in the order they first appear (no duplicates)."""
        seen: List[str] = []
        for recipe in self.recipes:
            if recipe.category not in seen:
                seen.append(recipe.category)
        return seen

    def search(self, query: str = "", category: str = "All",
               only_names: Optional[set] = None) -> List[Recipe]:
        """Return recipes that pass every active filter.

        query      text to look for (empty = no text filter)
        category   a category name, or "All"
        only_names if given, only recipes whose name is in this set (used for favourites)
        """
        results = []
        for recipe in self.recipes:
            if category != "All" and recipe.category != category:
                continue
            if only_names is not None and recipe.name not in only_names:
                continue
            if not recipe.matches(query):
                continue
            results.append(recipe)
        return results

# the purpose of this function is to create nigerian recipes that you wanted to add directly into the appplacion

def build_nigerian_recipes() -> List[Recipe]:
    """Built-in popular Nigerian dishes so the Nigeria filter never comes up empty.

    API results still merge in beside these; nothing about searching changes.
    """
    def dish(name, emoji, category, minutes, difficulty, servings, ingredients, steps, tip):
        return Recipe(
            name=name, emoji=emoji, category=category, cuisine="Nigeria",
            minutes=minutes, difficulty=difficulty, servings=servings,
            ingredients=[Ingredient(a, u, n) for a, u, n in ingredients],
            steps=steps, tip=tip, meal_id="builtin_" + name.casefold().replace(" ", "_"),
            source="Built-in", area_tags=["Nigeria"],
        )

    return [
        dish("Jollof Rice", "🍚", "Side", 60, "Medium", 4,
             [(3, "cup|cups", "long-grain parboiled rice"), (4, "", "plum tomato|plum tomatoes"),
              (2, "", "red bell pepper|red bell peppers"), (1, "", "scotch bonnet pepper"),
              (2, "", "onion|onions"), (0.5, "cup", "vegetable oil"),
              (2, "tbsp", "tomato paste"), (3, "cup|cups", "chicken stock"),
              (2, "tsp", "curry powder"), (1, "tsp", "thyme"), (2, "", "bay leaf|bay leaves")],
             ["Blend tomatoes, bell peppers, scotch bonnet and one onion until smooth, then boil until reduced by about half.",
              "Heat the oil, fry the sliced second onion, then stir in the tomato paste for a few minutes.",
              "Add the reduced pepper sauce and fry until the oil rises to the top.",
              "Stir in curry powder, thyme, bay leaves, salt and the stock, and bring to a boil.",
              "Add the washed rice, cover tightly and cook on low heat for 30 minutes.",
              "Fluff, and let the bottom catch slightly for the smoky 'party jollof' flavour."],
             "A tight lid and low heat give the classic slightly smoky finish."),
        dish("Egusi Soup", "🍲", "Miscellaneous", 50, "Medium", 4,
             [(1, "cup", "ground egusi (melon seeds)"), (0.5, "cup", "palm oil"),
              (1, "", "onion"), (2, "tbsp", "ground crayfish"), (500, "g", "assorted beef or goat meat, cooked"),
              (200, "g", "spinach or bitterleaf, chopped"), (1, "", "scotch bonnet pepper"),
              (2, "cup|cups", "meat stock"), (2, "", "stock cube|stock cubes")],
             ["Heat the palm oil and fry the chopped onion briefly.",
              "Mix the ground egusi with a little water into a thick paste and drop spoonfuls into the oil.",
              "Fry gently for 10 minutes without stirring too much, so curds form.",
              "Add stock, crayfish, pepper, stock cubes and cooked meat. Simmer for 15 minutes.",
              "Stir in the greens and cook for 5 more minutes. Serve with pounded yam or eba."],
             "Don't over-stir early on; the egusi needs to form soft clumps."),
        dish("Suya", "🍢", "Beef", 40, "Easy", 4,
             [(500, "g", "thinly sliced beef sirloin"), (4, "tbsp", "yaji (suya spice, ground peanuts and chilli)"),
              (3, "tbsp", "vegetable oil"), (1, "tsp", "garlic powder"), (1, "tsp", "ginger powder"),
              (1, "", "onion, sliced"), (1, "", "tomato, sliced")],
             ["Mix the yaji, garlic powder, ginger powder, salt and oil into a paste.",
              "Coat the beef thoroughly and marinate for at least 2 hours.",
              "Thread onto skewers and grill over high heat, turning, until charred, about 10 minutes.",
              "Dust with extra yaji and serve with raw onion and tomato."],
             "Slice the beef very thin so it cooks fast and stays tender."),
        dish("Moi Moi", "🫘", "Vegetarian", 90, "Medium", 6,
             [(2, "cup|cups", "peeled black-eyed beans"), (2, "", "red bell pepper|red bell peppers"),
              (1, "", "scotch bonnet pepper"), (1, "", "onion"), (0.5, "cup", "vegetable oil"),
              (2, "", "boiled egg|boiled eggs"), (1, "cup", "warm water or stock"), (1, "", "stock cube")],
             ["Blend the soaked, peeled beans with peppers and onion into a smooth batter.",
              "Mix in oil, warm water, stock cube and salt.",
              "Pour into ramekins or foil cups, adding a piece of egg to each.",
              "Steam for 45 to 60 minutes until firm. Serve warm."],
             "Peel the beans well for a silky texture."),
        dish("Akara", "🧆", "Starter", 30, "Easy", 4,
             [(2, "cup|cups", "peeled black-eyed beans"), (1, "", "onion"),
              (1, "", "scotch bonnet pepper"), (1, "tsp", "salt"), (500, "ml", "vegetable oil for frying")],
             ["Blend beans with onion and pepper into a thick paste using very little water.",
              "Whip the batter with a spoon for 3 to 5 minutes until light and fluffy.",
              "Season with salt and fry spoonfuls in hot oil until golden on both sides.",
              "Drain and serve hot with pap or bread."],
             "Whipping the batter well is what makes akara fluffy."),
        dish("Efo Riro", "🥬", "Miscellaneous", 45, "Easy", 4,
             [(400, "g", "spinach, chopped"), (3, "", "red bell pepper|red bell peppers"),
              (2, "", "scotch bonnet pepper|scotch bonnet peppers"), (1, "", "onion"),
              (0.5, "cup", "palm oil"), (2, "tbsp", "ground crayfish"),
              (300, "g", "assorted meat or smoked fish"), (1, "tbsp", "locust beans (iru)")],
             ["Blend peppers and half the onion, then boil to reduce the water.",
              "Heat palm oil, fry the remaining onion and locust beans, then add the pepper sauce.",
              "Cook until thick and the oil separates, about 15 minutes.",
              "Add meat or fish, crayfish, salt and stock cubes and simmer for 10 minutes.",
              "Fold in the spinach and cook for 3 minutes. Serve with pounded yam or rice."],
             "Squeeze the water out of the spinach so the stew stays rich."),
        dish("Puff Puff", "🍩", "Dessert", 90, "Easy", 6,
             [(3, "cup|cups", "plain flour"), (0.5, "cup", "sugar"), (2, "tsp", "instant yeast"),
              (0.5, "tsp", "nutmeg"), (1.5, "cup|cups", "warm water"), (0.5, "tsp", "salt"),
              (500, "ml", "vegetable oil for frying")],
             ["Mix flour, sugar, yeast, nutmeg and salt, then stir in warm water to a thick, stretchy batter.",
              "Cover and let rise for 1 hour until doubled.",
              "Heat oil on medium and drop in small scoops of batter.",
              "Fry, turning, until golden brown all over. Drain and serve warm."],
             "Keep the oil at medium heat so the insides cook through."),
        dish("Nigerian Pepper Soup", "🍵", "Goat", 60, "Easy", 4,
             [(750, "g", "goat meat or catfish"), (2, "tbsp", "pepper soup spice mix"),
              (1, "", "onion"), (2, "", "scotch bonnet pepper|scotch bonnet peppers"),
              (1, "tbsp", "ground crayfish"), (1, "handful", "scent leaves or basil"), (1.5, "l", "water")],
             ["Season the meat with salt, onion and stock cubes and boil until nearly tender.",
              "Add the pepper soup spice, crayfish and scotch bonnet, plus water if needed.",
              "Simmer for 20 minutes until the meat is tender and the broth is fragrant.",
              "Stir in scent leaves, cook for 2 minutes and serve very hot."],
             "Use catfish for a lighter, quicker version."),
        dish("Nigerian Fried Rice", "🍛", "Side", 55, "Medium", 4,
             [(3, "cup|cups", "long-grain parboiled rice"), (2, "cup|cups", "chicken stock"),
              (1, "cup", "mixed diced carrots, green beans and sweetcorn"), (1, "", "green pepper"),
              (200, "g", "chicken liver or shrimp, diced"), (1, "", "onion"),
              (1, "tbsp", "curry powder"), (1, "tsp", "thyme"), (0.25, "cup", "vegetable oil"),
              (2, "", "spring onion|spring onions")],
             ["Parboil the rice in stock until about three-quarters cooked, then drain and set aside.",
              "Season the liver or shrimp with salt and curry powder and stir-fry in oil until just cooked. Remove.",
              "Fry the onion, then add the vegetables and green pepper and stir-fry for 3 minutes.",
              "Add the rice, liver or shrimp, thyme and remaining curry powder and toss over medium heat for 5 minutes.",
              "Fold in the spring onions, adjust the salt and serve with fried chicken or plantain."],
             "Keep the vegetables crisp by adding them to the pan only briefly."),
        dish("Coconut Rice", "🥥", "Side", 45, "Easy", 4,
             [(3, "cup|cups", "long-grain parboiled rice"), (2, "cup|cups", "coconut milk"),
              (1, "cup", "chicken stock"), (2, "", "plum tomato|plum tomatoes"),
              (1, "", "red bell pepper"), (1, "", "scotch bonnet pepper"), (1, "", "onion"),
              (3, "tbsp", "vegetable oil"), (1, "tsp", "thyme"), (1, "", "stock cube")],
             ["Blend tomatoes, bell pepper, scotch bonnet and half the onion, then boil until thick.",
              "Fry the sliced onion in oil, add the pepper sauce and fry for 10 minutes.",
              "Pour in coconut milk, stock, thyme and stock cube and bring to a boil.",
              "Add the washed rice, cover tightly and cook on low heat for 25 to 30 minutes.",
              "Fluff with a fork and serve with fried fish or chicken."],
             "Fresh coconut milk gives the best flavour."),
        dish("Ofada Rice and Ayamase", "🌶️", "Miscellaneous", 90, "Hard", 6,
             [(3, "cup|cups", "ofada rice"), (6, "", "green bell pepper|green bell peppers"),
              (3, "", "green scotch bonnet pepper|green scotch bonnet peppers"), (2, "", "onion|onions"),
              (1, "cup", "palm oil"), (2, "tbsp", "locust beans (iru)"), (500, "g", "assorted beef, tripe and cooked eggs"),
              (2, "tbsp", "ground crayfish")],
             ["Boil the ofada rice in plenty of water until tender, then drain.",
              "Blend the green peppers, scotch bonnets and one onion coarsely, then boil to reduce the water.",
              "Heat the palm oil until it darkens and just begins to smoke, then add the chopped onion and locust beans.",
              "Add the pepper mix and fry for 20 minutes, stirring often, until the oil separates.",
              "Add the cooked meats, crayfish and salt and simmer for 10 minutes. Serve over the rice, traditionally on banana leaves."],
             "Heating the palm oil until it darkens is what gives ayamase its signature taste."),
        dish("Nigerian White Rice and Stew", "🍅", "Side", 60, "Easy", 4,
             [(3, "cup|cups", "long-grain parboiled rice"), (6, "", "plum tomato|plum tomatoes"),
              (3, "", "red bell pepper|red bell peppers"), (2, "", "scotch bonnet pepper|scotch bonnet peppers"),
              (2, "", "onion|onions"), (0.75, "cup", "vegetable oil"), (2, "tbsp", "tomato paste"),
              (500, "g", "chicken or beef, cooked, with stock"), (2, "tsp", "curry powder"), (1, "tsp", "thyme")],
             ["Wash the rice and boil in salted water for 15 to 20 minutes until tender, then drain and steam briefly.",
              "Blend tomatoes, bell peppers, scotch bonnets and one onion, and boil until reduced and thick.",
              "Fry the sliced onion and tomato paste in oil, add the pepper mix and fry until the oil floats.",
              "Add curry powder, thyme, salt, the cooked meat and some stock. Simmer for 15 minutes.",
              "Serve the stew over the white rice."],
             "Fry the stew until the raw tomato taste disappears."),
        dish("Pounded Yam", "🍠", "Miscellaneous", 40, "Medium", 4,
             [(1, "kg", "white yam"), (1, "tsp", "salt"), (250, "ml", "water for boiling")],
             ["Peel the yam, cut into chunks and rinse.",
              "Boil in lightly salted water for 20 to 25 minutes until very soft.",
              "Pound in a mortar, or beat in a food processor, adding a splash of the hot water until smooth and stretchy.",
              "Shape into balls and serve hot with egusi, okra or efo riro."],
             "Pound it while still hot to avoid lumps."),
        dish("Amala", "🟤", "Miscellaneous", 20, "Medium", 4,
             [(300, "g", "yam flour (elubo)"), (3, "cup|cups", "boiling water")],
             ["Bring the water to a boil.",
              "Sprinkle the yam flour in gradually, stirring constantly with a wooden spoon.",
              "Turn the heat low, cover and steam for 3 minutes.",
              "Stir and press firmly against the pot until smooth and glossy. Serve with ewedu, gbegiri or ogbono."],
             "Add the flour slowly to stop lumps forming."),
        dish("Eba", "🟡", "Miscellaneous", 15, "Easy", 2,
             [(1.5, "cup|cups", "garri"), (2, "cup|cups", "boiling water")],
             ["Pour the boiling water into a bowl.",
              "Sprinkle in the garri a little at a time and let it sit for 30 seconds.",
              "Stir firmly with a wooden spoon until smooth and stretchy.",
              "Serve hot with egusi, okra or any soup."],
             "Use freshly boiled water for a smooth, lump-free eba."),
        dish("Fufu", "⚪", "Miscellaneous", 40, "Medium", 4,
             [(500, "g", "fermented cassava fufu flour or paste"), (3, "cup|cups", "water")],
             ["Mix the fufu flour with 1 cup of cold water into a smooth slurry.",
              "Heat the remaining water, whisk in the slurry and cook on medium heat, stirring constantly.",
              "Keep stirring and folding for 10 to 15 minutes until thick, smooth and stretchy.",
              "Shape into balls and serve with soup."],
             "Keep stirring so the fufu cooks evenly and stays smooth."),
        dish("Semovita", "🟨", "Miscellaneous", 15, "Easy", 3,
             [(1.5, "cup|cups", "semovita (semolina) flour"), (3, "cup|cups", "water")],
             ["Boil 2 cups of the water.",
              "Mix the semovita with the remaining cold water into a paste, then stir it into the boiling water.",
              "Cook on low heat, stirring and pressing out lumps, for about 5 minutes until firm and smooth.",
              "Cover for 2 minutes to steam, then serve with any soup."],
             "Make the paste first for a lump-free swallow."),
        dish("Ogbono Soup", "🍲", "Miscellaneous", 50, "Medium", 4,
             [(0.5, "cup", "ground ogbono seeds"), (0.5, "cup", "palm oil"), (500, "g", "assorted meat and stockfish"),
              (2, "tbsp", "ground crayfish"), (1, "", "scotch bonnet pepper"), (200, "g", "spinach or bitterleaf, chopped"),
              (3, "cup|cups", "meat stock"), (1, "", "stock cube")],
             ["Heat the palm oil gently and stir in the ground ogbono until it dissolves into a paste.",
              "Add the stock gradually, stirring until the soup turns thick and slightly drawing.",
              "Add the meat, stockfish, crayfish, pepper and stock cube and simmer for 15 minutes.",
              "Add the greens, cook for 3 minutes and serve with eba, amala or pounded yam."],
             "Whisk the ogbono into the warm oil before adding stock to avoid clumps."),
        dish("Okra Soup", "🥣", "Miscellaneous", 40, "Easy", 4,
             [(300, "g", "okra, chopped or grated"), (0.25, "cup", "palm oil"), (500, "g", "assorted meat and fish"),
              (2, "tbsp", "ground crayfish"), (1, "", "scotch bonnet pepper"), (1, "", "onion"),
              (2, "cup|cups", "stock"), (100, "g", "spinach or ugu leaves, chopped")],
             ["Boil the meat and fish with onion and seasoning until tender, keeping the stock.",
              "Add the stock and palm oil to a pot and bring to a boil.",
              "Add the okra, crayfish and pepper, and cook for 5 minutes, stirring now and then.",
              "Stir in the leafy greens, cook for 2 minutes and serve with swallow."],
             "Don't overcook the okra; it should stay bright green."),
        dish("Banga Soup", "🌴", "Miscellaneous", 75, "Hard", 4,
             [(1, "kg", "palm fruit, or 2 cups palm fruit concentrate"), (500, "g", "assorted meat and fish"),
              (2, "tbsp", "banga spice (oburunbebe stick, ataiko, beletete)"), (1, "", "onion"),
              (1, "", "scotch bonnet pepper"), (2, "tbsp", "ground crayfish"), (1, "handful", "scent leaves"),
              (3, "cup|cups", "water")],
             ["Boil, then pound or blend the palm fruit and strain to extract the thick palm juice.",
              "Add the juice to a pot with water, onion, pepper and banga spices and boil for 20 minutes.",
              "Add the cooked meat, fish and crayfish and simmer until the soup thickens and the oil rises.",
              "Add scent leaves, cook for 2 minutes and serve with starch, eba or white rice."],
             "Use palm fruit concentrate from a can or jar to save time."),
        dish("Oha Soup", "🍃", "Miscellaneous", 60, "Medium", 4,
             [(200, "g", "oha leaves, shredded"), (0.5, "cup", "palm oil"), (500, "g", "assorted meat and stockfish"),
              (2, "tbsp", "ofor (thickener) or cocoyam paste"), (2, "tbsp", "ground crayfish"),
              (1, "", "scotch bonnet pepper"), (3, "cup|cups", "meat stock"), (1, "", "stock cube")],
             ["Cook the meat and stockfish with salt and stock cube until tender.",
              "Stir in the cocoyam paste or ofor and simmer until it thickens the stock.",
              "Add palm oil, crayfish and pepper and cook for 10 minutes.",
              "Add the oha leaves, cook for 3 minutes and serve with pounded yam or fufu."],
             "Add the oha leaves last so they stay fresh and fragrant."),
        dish("Afang Soup", "🥬", "Miscellaneous", 60, "Medium", 4,
             [(200, "g", "afang leaves, ground or shredded"), (300, "g", "waterleaf, chopped"),
              (0.5, "cup", "palm oil"), (500, "g", "assorted meat, smoked fish and periwinkle"),
              (2, "tbsp", "ground crayfish"), (1, "", "scotch bonnet pepper"), (2, "cup|cups", "meat stock"), (1, "", "stock cube")],
             ["Cook the meat and stockfish with stock cube and salt until tender.",
              "Add waterleaf, a little stock and palm oil and cook until the waterleaf wilts.",
              "Stir in the ground afang, crayfish, pepper and smoked fish and simmer for 15 minutes.",
              "Serve with eba, fufu or pounded yam."],
             "Cook the waterleaf down first so the soup isn't watery."),
        dish("Edikang Ikong", "🌿", "Miscellaneous", 60, "Medium", 4,
             [(300, "g", "ugu (pumpkin leaves), chopped"), (200, "g", "waterleaf, chopped"),
              (0.5, "cup", "palm oil"), (500, "g", "assorted meat and dry fish"), (2, "tbsp", "ground crayfish"),
              (1, "", "scotch bonnet pepper"), (1, "", "onion"), (1, "", "stock cube")],
             ["Boil the meat and dry fish with onion and stock cube until tender.",
              "Add palm oil, crayfish and pepper to the pot and simmer for 5 minutes.",
              "Add the waterleaf and cook for 5 minutes until it releases water.",
              "Stir in the ugu, cook for 3 minutes without adding extra water and serve with fufu or eba."],
             "The dish relies on the vegetables' own juices, so don't add much water."),
        dish("Bitterleaf Soup", "🍵", "Miscellaneous", 70, "Medium", 4,
             [(200, "g", "washed bitterleaf"), (0.5, "cup", "palm oil"), (500, "g", "assorted meat and stockfish"),
              (2, "tbsp", "cocoyam paste or ofor"), (2, "tbsp", "ground crayfish"),
              (1, "", "scotch bonnet pepper"), (3, "cup|cups", "meat stock"), (1, "", "stock cube")],
             ["Wash the bitterleaf several times, squeezing well, to remove most of the bitterness.",
              "Cook the meats with stock cube, then add cocoyam paste in lumps and simmer until it dissolves and thickens the soup.",
              "Add palm oil, crayfish and pepper and simmer for 10 minutes.",
              "Add the bitterleaf, cook for 5 minutes and serve with pounded yam or eba."],
             "Wash the leaves until just a mild bitterness remains."),
        dish("Nsala Soup", "🐟", "Seafood", 50, "Medium", 4,
             [(1, "kg", "catfish or fresh fish, cut into pieces"), (2, "tbsp", "ground uziza seeds"),
              (2, "tbsp", "ground crayfish"), (1, "", "scotch bonnet pepper"), (1, "", "onion"),
              (2, "tbsp", "yam paste or pounded yam"), (1, "handful", "utazi or scent leaves"), (3, "cup|cups", "water")],
             ["Season the fish with salt, onion and stock cube and poach gently in the water until just cooked.",
              "Add the ground uziza, crayfish and pepper and simmer for 10 minutes.",
              "Stir in small lumps of yam paste and cook until they dissolve and the soup thickens.",
              "Add the scent leaves, cook for 2 minutes and serve hot with pounded yam."],
             "This white soup uses no palm oil. The yam thickens it."),
        dish("Nkwobi", "🍖", "Beef", 120, "Hard", 4,
             [(1, "kg", "cow foot, cleaned and cut"), (0.5, "cup", "palm oil"), (1, "tbsp", "potash (akanwu) or edible calcium carbonate"),
              (1, "tbsp", "ground ehuru (calabash nutmeg)"), (1, "tbsp", "ground crayfish"),
              (1, "", "scotch bonnet pepper"), (1, "", "onion, sliced"), (1, "handful", "utazi leaves")],
             ["Boil the cow foot with salt and stock cubes for 1 to 2 hours until very tender.",
              "Mix the potash with a little water, let it settle and pour off the clear liquid into the palm oil to make a thick yellow emulsion.",
              "Stir in ehuru, crayfish and pepper.",
              "Toss the hot cow foot in the sauce, top with sliced onion and utazi and serve warm."],
             "Use only the clear potash water, not the sediment."),
        dish("Isi Ewu", "🐐", "Goat", 120, "Hard", 4,
             [(1, "", "goat head, cleaned and cut"), (0.5, "cup", "palm oil"), (1, "tbsp", "potash (akanwu)"),
              (1, "tbsp", "ground ehuru"), (1, "tbsp", "ground crayfish"), (2, "", "scotch bonnet pepper|scotch bonnet peppers"),
              (1, "", "onion, sliced"), (1, "handful", "utazi leaves")],
             ["Boil the goat head with salt and seasoning until very tender.",
              "Make the palm oil and potash emulsion until thick and yellow.",
              "Add ehuru, crayfish and pepper to the sauce.",
              "Toss the meat in the sauce, top with onion and utazi and serve in a bowl."],
             "Serve warm as a party dish with cold drinks."),
        dish("Asun", "🔥", "Goat", 75, "Medium", 4,
             [(1, "kg", "goat meat, cut into bite-size pieces"), (4, "", "scotch bonnet pepper|scotch bonnet peppers"),
              (2, "", "red bell pepper|red bell peppers"), (2, "", "onion|onions"), (2, "tbsp", "vegetable oil"),
              (1, "tsp", "thyme"), (1, "", "stock cube")],
             ["Season the goat with salt, thyme, stock cube and half an onion, and boil until nearly tender.",
              "Grill or roast the meat until browned and slightly charred.",
              "Blend the peppers coarsely and fry in oil with sliced onion for 5 minutes.",
              "Toss the grilled goat in the peppery mix for 2 minutes and serve hot."],
             "Boil the meat first so it grills tender instead of tough."),
        dish("Boli", "🍌", "Vegetarian", 25, "Easy", 4,
             [(4, "", "ripe or unripe plantain|ripe or unripe plantains"), (1, "tbsp", "vegetable oil"),
              (1, "tsp", "salt")],
             ["Leave the plantains in their peel and brush with a little oil.",
              "Roast over charcoal, or in an oven at 220°C, turning often, until the skin is charred and the flesh is soft, about 20 minutes.",
              "Peel and serve hot with roasted groundnuts or pepper sauce."],
             "Ripe plantain gives a sweeter boli."),
        dish("Dodo", "🍌", "Side", 20, "Easy", 4,
             [(3, "", "ripe plantain|ripe plantains"), (250, "ml", "vegetable oil for frying"), (0.5, "tsp", "salt")],
             ["Peel the plantains and slice diagonally into thick pieces.",
              "Sprinkle with a little salt.",
              "Fry in hot oil in batches until deep golden on both sides, about 3 minutes per side.",
              "Drain on paper towels and serve with rice, stew or beans."],
             "Fully ripe, black-spotted plantains fry up sweetest."),
        dish("Yam Porridge (Asaro)", "🍠", "Vegetarian", 50, "Easy", 4,
             [(1, "kg", "white yam, peeled and cubed"), (3, "", "plum tomato|plum tomatoes"),
              (2, "", "red bell pepper|red bell peppers"), (1, "", "scotch bonnet pepper"), (1, "", "onion"),
              (0.25, "cup", "palm oil"), (2, "tbsp", "ground crayfish"), (100, "g", "spinach or ugu leaves"),
              (2, "cup|cups", "water")],
             ["Blend tomatoes, peppers and half the onion into a smooth sauce.",
              "Heat the palm oil, fry the sliced onion, then add the sauce and cook for 10 minutes.",
              "Add the yam, crayfish, salt and water and simmer until the yam is soft and starting to break down.",
              "Mash a few pieces to thicken, stir in the greens and cook for 3 minutes."],
             "Mash a few yam cubes against the pot for a creamier porridge."),
        dish("Beans Porridge", "🫘", "Vegetarian", 90, "Easy", 6,
             [(2, "cup|cups", "brown beans or black-eyed beans"), (0.25, "cup", "palm oil"), (1, "", "onion"),
              (1, "", "scotch bonnet pepper"), (2, "tbsp", "ground crayfish"), (1, "", "stock cube"),
              (200, "g", "smoked fish or cooked meat"), (6, "cup|cups", "water")],
             ["Rinse the beans and boil in water for 45 to 60 minutes until soft.",
              "Add the palm oil, chopped onion, pepper, crayfish, stock cube and smoked fish.",
              "Simmer for 20 minutes, mashing a few beans to thicken.",
              "Serve with fried plantain or bread."],
             "Add salt only once the beans are soft."),
        dish("Ewa Agoyin", "🌶️", "Vegetarian", 120, "Medium", 6,
             [(3, "cup|cups", "brown beans"), (1, "cup", "palm oil"), (4, "", "onion|onions"),
              (10, "", "dried red chilli|dried red chillies"), (2, "tbsp", "ground crayfish"),
              (1, "tsp", "salt"), (8, "cup|cups", "water")],
             ["Boil the beans until very soft and nearly dry, then mash roughly with a spoon.",
              "Heat the palm oil until dark and fragrant, then fry the sliced onions until deep brown.",
              "Add the blended dried chillies, crayfish and salt and fry for 15 minutes until dark, rich and smoky.",
              "Serve the mashed beans topped with the sauce, with bread or fried plantain."],
             "Fry the sauce slowly until it is deeply dark; that gives the signature taste."),
        dish("Gizdodo", "🍗", "Chicken", 45, "Easy", 4,
             [(500, "g", "chicken gizzards"), (3, "", "ripe plantain|ripe plantains"), (3, "", "red bell pepper|red bell peppers"),
              (2, "", "scotch bonnet pepper|scotch bonnet peppers"), (2, "", "onion|onions"), (3, "tbsp", "tomato paste"),
              (0.5, "cup", "vegetable oil"), (1, "tsp", "thyme"), (1, "", "stock cube")],
             ["Boil the gizzards with salt, stock cube and onion until tender, then cut into pieces.",
              "Fry the plantain cubes in oil until golden and set aside.",
              "Blend peppers and fry with tomato paste until thick.",
              "Add the gizzards and thyme and simmer for 10 minutes, then gently fold in the plantain."],
             "Add the fried plantain at the end so it stays intact."),
        dish("Ukwa", "🌰", "Vegetarian", 120, "Hard", 4,
             [(500, "g", "ukwa (African breadfruit seeds)"), (0.25, "cup", "palm oil"), (1, "tbsp", "potash (akanwu)"),
              (2, "tbsp", "ground crayfish"), (1, "", "scotch bonnet pepper"), (1, "", "onion"),
              (200, "g", "smoked fish"), (100, "g", "ugu leaves or utazi")],
             ["Soak the ukwa and boil with a little potash water for 1 to 2 hours until soft.",
              "Add palm oil, crayfish, chopped pepper and onion.",
              "Add the smoked fish and simmer for 10 minutes.",
              "Stir in the leaves, cook briefly and serve hot."],
             "Add more water as it cooks; ukwa takes a long time to soften."),
        dish("Chin Chin", "🍪", "Dessert", 60, "Easy", 8,
             [(3, "cup|cups", "plain flour"), (0.5, "cup", "sugar"), (0.5, "cup", "butter, cold"),
              (1, "", "egg"), (0.5, "cup", "milk"), (1, "tsp", "nutmeg"), (1, "tsp", "baking powder"),
              (500, "ml", "vegetable oil for frying")],
             ["Rub the butter into the flour, sugar, baking powder and nutmeg until it looks like breadcrumbs.",
              "Add the beaten egg and milk and knead into a firm dough.",
              "Roll out 5 mm thick and cut into small squares or strips.",
              "Fry in hot oil on medium heat, stirring, until golden. Drain and cool until crunchy."],
             "Fry on medium heat so the chin chin cooks through and stays crunchy."),
        dish("Nigerian Meat Pie", "🥧", "Starter", 90, "Medium", 8,
             [(3, "cup|cups", "plain flour"), (200, "g", "cold butter"), (250, "g", "minced beef"),
              (1, "", "potato, diced"), (1, "", "carrot, diced"), (1, "", "onion"),
              (1, "tsp", "curry powder"), (1, "tsp", "thyme"), (1, "", "egg, beaten"), (0.5, "cup", "cold water")],
             ["Rub butter into the flour with a pinch of salt, add cold water and bring into a dough. Chill for 30 minutes.",
              "Fry the onion and beef, add potato, carrot, curry powder, thyme and salt, and cook until the filling is thick. Cool.",
              "Roll out the dough, cut circles, fill, fold over and seal with a fork.",
              "Brush with egg and bake at 200°C for 25 to 30 minutes until golden."],
             "Keep the dough cold for a flaky crust."),
        dish("Scotch Egg", "🥚", "Starter", 50, "Medium", 4,
             [(4, "", "hard-boiled egg|hard-boiled eggs"), (400, "g", "sausage meat or minced meat"),
              (1, "tsp", "thyme"), (1, "tsp", "curry powder"), (2, "tbsp", "plain flour"),
              (1, "", "egg, beaten"), (1, "cup", "breadcrumbs"), (500, "ml", "vegetable oil for frying")],
             ["Season the sausage meat with thyme, curry powder and salt.",
              "Wrap each peeled egg in a layer of the meat.",
              "Roll in flour, then beaten egg, then breadcrumbs.",
              "Deep-fry at medium heat for 6 to 8 minutes until golden and cooked through. Drain and serve warm or cold."],
             "Chill the coated eggs for 15 minutes before frying so the crumb sticks."),
        dish("Nigerian Egg Roll", "🥚", "Starter", 90, "Medium", 6,
             [(6, "", "hard-boiled egg|hard-boiled eggs"), (3, "cup|cups", "plain flour"), (0.5, "cup", "butter"),
              (0.25, "cup", "sugar"), (1, "tsp", "baking powder"), (1, "tsp", "nutmeg"),
              (0.5, "cup", "milk"), (500, "ml", "vegetable oil for frying")],
             ["Rub butter into flour, sugar, baking powder, nutmeg and a pinch of salt.",
              "Add milk to make a soft dough and rest for 15 minutes.",
              "Roll out the dough, divide into 6 pieces and wrap each around a peeled egg, sealing the edges.",
              "Deep-fry on medium heat until golden brown all over, about 8 minutes. Drain and serve warm."],
             "Seal the dough completely so the egg doesn't show through."),
        dish("Kuli Kuli", "🥜", "Starter", 45, "Easy", 8,
             [(500, "g", "roasted peanuts"), (2, "tbsp", "ground ginger"), (1, "tsp", "cayenne pepper"),
              (1, "tsp", "salt"), (0.5, "cup", "warm water"), (250, "ml", "groundnut oil for frying")],
             ["Grind the roasted peanuts to a paste, then squeeze out the oil using a cloth or by pressing.",
              "Knead the paste with ginger, cayenne, salt and a little warm water into a firm dough.",
              "Shape into small sticks or rings.",
              "Fry in hot oil or bake at 160°C until crisp and golden. Cool completely before storing."],
             "Squeeze out as much oil as possible for a crunchier kuli kuli."),
    ]

# this class works together with the JSON file created earlier

class FavoriteStore:
    """Remembers which recipes you hearted, saving them to a small JSON file."""

    def __init__(self, path: Path):
        self.path = path
        self.names = self._load()

# reads the JSON file

    def _load(self) -> set:
        """Read the file. If it is missing or damaged, start with no favourites."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return set(data.get("favourites", []))
        except Exception:
            return set()

    def _save(self) -> None:
        """Write the current favourites to disk (silently ignore write problems)."""
        try:
            self.path.write_text(json.dumps({"favourites": sorted(self.names)}),
                                 encoding="utf-8")
        except Exception:
            pass

# returns true if the recipe is already a favourite

    def is_favorite(self, name: str) -> bool:
        return name in self.names

    def toggle(self, name: str) -> bool:
        """Add the recipe if it is not a favourite, remove it if it is. Returns the new state."""
        if name in self.names:
            self.names.remove(name)
        else:
            self.names.add(name)
        self._save()
        return name in self.names


# ================================================================ VIEW

# this classs vreates a rounded rectangular panels
# in inheritas from tk.Canvas

class RoundCard(tk.Canvas):
    """A rounded rectangle that works like a frame. Put your widgets in `.body`.

    Tkinter cannot draw rounded corners on its own, so this class paints a
    smooth polygon on a Canvas and floats a normal Frame on top of it.
    """

    def __init__(self, parent, fill=Theme.CARD, radius=20, pad=18,
                 outline=Theme.BORDER, **kwargs):
        # Match the parent's background so the corners look see-through.
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, **kwargs)
        self.fill, self.radius, self.pad, self.outline = fill, radius, pad, outline
        self.body = tk.Frame(self, bg=fill)                       # where content goes
        self._window = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.bind("<Configure>", self._redraw)                    # card resized -> repaint
        # When the content grows or shrinks, resize the card to fit it.
        self.body.bind("<Configure>",
                       lambda e: self.configure(height=e.height + 2 * self.pad))

    def set_fill(self, color: str) -> None:
        """Change the card colour (used for hover effects)."""
        self.fill = color
        self.body.configure(bg=color)
        self.itemconfigure("bg", fill=color)
        self._recolor_children(self.body, color)

    def _recolor_children(self, widget, color) -> None:
        """Give every plain child label/frame the new background colour."""
        for child in widget.winfo_children():
            if isinstance(child, (tk.Frame, tk.Label)) and not getattr(child, "keep_bg", False):
                child.configure(bg=color)
            self._recolor_children(child, color)

    def _redraw(self, event) -> None:
        """Paint the rounded background whenever the card changes size."""
        self.delete("bg")
        x1, y1, x2, y2, r = 1, 1, event.width - 1, event.height - 1, self.radius
        # Points tracing the rectangle; the extra points at each corner get curved.
        points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
                  x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.create_polygon(points, smooth=True, fill=self.fill,
                            outline=self.outline, tags="bg")
        self.tag_lower("bg")                                       # behind the content
        self.itemconfigure(self._window, width=max(event.width - 2 * self.pad, 1))

# creates the custom scrollbar 
# instead of usong the standard Windows scollbar the program draws it own scrollbar

class DarkScrollbar(tk.Canvas):
    """A small, fully custom scrollbar that avoids Windows' grey native trough."""

    def __init__(self, parent, command, bg=Theme.BG, **kwargs):
        super().__init__(parent, width=10, bg=bg, highlightthickness=0,
                         bd=0, relief="flat", takefocus=0, **kwargs)
        self.command = command
        self.bg_color = bg
        self.thumb_color = "#050A13"  # deliberately darker than Theme.BG (#0B1220)
        self.thumb_hover = "#070D18"
        self.first = 0.0
        self.last = 1.0
        self._drag_offset = None
        self._thumb_top = 0
        self._thumb_bottom = 0
        self.bind("<Configure>", self._draw)
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self._hovering = False

# recives information about how much the content is currently visable 

    def set(self, first, last):
        self.first = float(first)
        self.last = float(last)
        self._draw()

    def _draw(self, _event=None):
        self.delete("all")
        height = self.winfo_height()
        width = self.winfo_width()
        if height <= 1 or width <= 1:
            return
        # The entire track is exactly the app background; only the thumb is drawn.
        if self.last - self.first >= 0.999:
            self._thumb_top, self._thumb_bottom = 0, height
            return
        thumb_height = max(28, int(height * max(0.0, self.last - self.first)))
        self._thumb_top = int(self.first * height)
        self._thumb_top = min(max(0, self._thumb_top), max(0, height - thumb_height))
        self._thumb_bottom = min(height, self._thumb_top + thumb_height)
        color = self.thumb_hover if self._hovering else self.thumb_color
        # A narrow inset leaves no contrasting outline or box around the thumb.
        self.create_rectangle(2, self._thumb_top, width - 2, self._thumb_bottom,
                              fill=color, outline=color, width=0, tags="thumb")

    def _press(self, event):
        if self._thumb_top <= event.y <= self._thumb_bottom:
            self._drag_offset = event.y - self._thumb_top
        else:
            height = max(1, self.winfo_height())
            self.command("scroll", -1 if event.y < self._thumb_top else 1, "pages")

    def _drag(self, event):
        if self._drag_offset is None:
            return
        height = max(1, self.winfo_height())
        thumb_height = max(1, self._thumb_bottom - self._thumb_top)
        travel = max(1, height - thumb_height)
        top = min(max(0, event.y - self._drag_offset), travel)
        self.command("moveto", top / travel)

    def _release(self, _event):
        self._drag_offset = None

    def _enter(self, _event):
        self._hovering = True
        self._draw()

    def _leave(self, _event):
        self._hovering = False
        self._draw()

# this class creates a section of the applaction that can scroll vertically 

class ScrollableFrame(tk.Frame):
    """A frame whose contents scroll vertically with a scrollbar or mouse wheel."""

    def __init__(self, parent, bg=Theme.BG, on_resize=None):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0)
        self.on_resize = on_resize                    # optional function(width) for layouts
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0,
                                yscrollincrement=20)
        # Custom-drawn scrollbar: its track blends into the background and its
        # thumb is genuinely darker, without the native Windows grey border.
        self.scrollbar = DarkScrollbar(self, command=self.canvas.yview, bg=bg)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.inner = tk.Frame(self.canvas, bg=bg)     # put your widgets in here
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        # Keep the scrollable area in step with the content size.
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        # One global wheel listener; it only scrolls when the mouse is over *this* frame.
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(sequence, self._on_wheel, add="+")

# Adjusts the inner frame to match the width of the canvas \
# this helps the applaction respond when the window is resized

    def _on_canvas_resize(self, event) -> None:
        """Make the inner frame as wide as the canvas and tell the owner."""
        self.canvas.itemconfigure(self._window, width=event.width)
        if self.on_resize:
            self.on_resize(event.width)

    def _on_wheel(self, event) -> None:
        """Scroll when the pointer is over this frame (works on Windows, macOS, Linux)."""
        try:
            widget = self.winfo_containing(event.x_root, event.y_root)
            while widget is not None and widget is not self:   # walk up to find ourselves
                widget = widget.master
            if widget is None:
                return                                         # pointer is somewhere else
            if event.num == 4:                                 # Linux wheel up
                step = -3
            elif event.num == 5:                               # Linux wheel down
                step = 3
            else:                                              # Windows / macOS
                step = -3 if event.delta > 0 else 3
            self.canvas.yview_scroll(step, "units")
        except (tk.TclError, KeyError):
            pass                                               # window was closed

    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0)

# creates a tinker label using the applaction's chosen fron and colours A label is used to display text 

def make_label(parent, text, size=11, color=Theme.TEXT, bold=False, **kwargs):
    """Shortcut for a text label using the app's font. Pass bg=... to override the background."""
    bg = kwargs.pop("bg", parent.cget("bg"))
    return tk.Label(parent, text=text, bg=bg, fg=color,
                    font=(Theme.FONT, size, "bold" if bold else "normal"), **kwargs)


def make_button(parent, text, command, bg=Theme.ACCENT, hover=Theme.ACCENT_HOVER,
                fg="#1A0F08", padx=22, pady=11):
    """Shortcut for a flat button that lightens when the mouse hovers over it."""
    button = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                       activebackground=hover, activeforeground=fg, relief="flat", bd=0,
                       padx=padx, pady=pady, font=(Theme.FONT, 10, "bold"), cursor="hand2")
    button.bind("<Enter>", lambda e: button.configure(bg=hover))
    button.bind("<Leave>", lambda e: button.configure(bg=bg))
    return button

# makes a widget and it's children respond to mous clicks

def bind_click(widget, callback, skip=()):
    """Make a widget AND everything inside it clickable (except widgets in `skip`)."""
    if widget in skip:
        return
    widget.bind("<Button-1>", lambda e: callback(), add="+")
    try:
        widget.configure(cursor="hand2")
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        bind_click(child, callback, skip)

# this creates dieshes for the countries that dont return a dish from the API's

def build_african_builtin_recipes() -> List[Recipe]:
    """Return built-in starter recipes for the 11 requested African countries.

    These are local catalogue entries, not API search terms. Ingredient lists
    and preparation outlines are deliberately simple starting points; regional
    households have many variations, so seasonings and methods can be adapted.
    """
    country_dishes = {
        "Botswana": [
            "Seswaa", "Bogobe jwa Lerotse", "Morogo", "Dikgobe", "Matemekwane",
            "Madila", "Serobe", "Mogodu", "Phaphatha", "Ting Porridge",
            "Leleme", "Mopane Worms (Phane)", "Koko ya Setswana", "Samp and Beans",
            "Beef and Dumpling Stew",
        ],
        "Cameroon": [
            "Ndole", "Achu Soup", "Eru", "Poulet DG", "Koki", "Kondre",
            "Mbongo Tchobi", "Sangah", "Corn Chaff", "Kwacoco", "Fufu Corn and Njama Njama",
            "Yellow Soup", "Poulet Braisé", "Pepper Soup", "Cameroonian Puff-Puff",
        ],
        "Ethiopia": [
            "Doro Wat", "Tibs", "Shiro Wat", "Misir Wat", "Gomen", "Kik Alicha",
            "Kitfo", "Dulet", "Firfir", "Chechebsa", "Genfo", "Azifa",
            "Atakilt Wat", "Beyaynetu", "Injera",
        ],
        "Ivory Coast": [
            "Attiéké", "Kedjenou", "Garba", "Alloco", "Foutou Banane", "Sauce Graine",
            "Sauce Arachide", "Placali", "Poisson Braisé", "Poulet Braisé", "Riz Gras",
            "Foutou Igname", "Akpessi", "Claclo", "Kplala Sauce",
        ],
        "Niger": [
            "Dambou", "Kilishi", "Tuwo", "Tuwon Masara", "Tuwon Dawa", "Fari Masa",
            "Kosai", "Nigerien Rice with Peanut Sauce", "Nigerien Goat Stew", "Grilled Meat Brochettes",
            "Masa", "Millet Porridge", "Cowpea and Vegetable Stew", "Peanut Chicken Stew",
            "Spiced Rice with Vegetables",
        ],
        "Rwanda": [
            "Isombe", "Rwandan Brochettes", "Ibihaza", "Akabenz", "Matoke", "Ikinyiga",
            "Igisafuria", "Umutsima", "Ibiharage", "Rwandan Beef Stew", "Goat Brochettes",
            "Cassava Leaf Stew", "Sweet Potato and Bean Stew", "Sambaza Fry", "Rwandan Vegetable Curry",
        ],
        "South Africa": [
            "Bobotie", "Bunny Chow", "Boerewors", "Chakalaka", "Pap", "Potjiekos",
            "Malva Pudding", "Milk Tart", "Koeksisters", "Biltong", "Sosaties", "Vetkoek",
            "Umngqusho", "Durban Chicken Curry", "Tomato Bredie",
        ],
        "Tanzania": [
            "Tanzanian Pilau", "Ugali", "Chipsi Mayai", "Wali wa Nazi", "Mchuzi wa Samaki",
            "Ndizi Nyama", "Maharage ya Nazi", "Mshikaki", "Zanzibar Biryani", "Urojo",
            "Makande", "Mtori", "Vitumbua", "Mandazi", "Kachumbari",
        ],
        "Uganda": [
            "Matoke", "Luwombo", "Ugandan Rolex", "Posho", "Groundnut Sauce", "Malewa",
            "Eshabwe", "Kikomando", "Muchomo", "Katogo", "Kalo", "Ugandan Chicken Stew",
            "Beans and Plantain", "Gonja", "Simsim Sauce Greens",
        ],
        "Zambia": [
            "Nshima", "Ifisashi", "Chikanda", "Vinkubala", "Kapenta", "Samp and Beans",
            "Village Chicken Stew", "Impwa", "Kalembula", "Delele", "Chibwabwa", "Vitumbuwa",
            "Kandolo", "Lumanda", "Zambian Peanut Stew",
        ],
        "Zimbabwe": [
            "Sadza", "Dovi", "Muriwo Unedovi", "Nyama Stew", "Mutakura", "Madora",
            "Kapenta", "Maputi", "Nhedzi Mushroom Soup", "Roadrunner Chicken", "Sadza Rezviyo",
            "Derere", "Gango", "Chimodho", "Zimbabwean Peanut and Greens Stew",
        ],
    }

    # Pantry profiles keep each country's built-in entries grounded in common
    # regional ingredients while allowing each dish to have a usable recipe card.
    pantry = {
        "Botswana": ["sorghum or maize meal", "beef or goat", "onion", "tomato", "leafy greens", "salt"],
        "Cameroon": ["palm oil", "cassava or cocoyam", "leafy greens", "smoked fish", "onion", "chilli"],
        "Ethiopia": ["berbere spice", "onion", "garlic", "ginger", "lentils or chickpeas", "niter kibbeh or oil"],
        "Ivory Coast": ["cassava or yam", "plantain", "tomato", "onion", "chilli", "fish or chicken"],
        "Niger": ["millet or sorghum", "cowpeas", "peanuts", "tomato", "onion", "dried chilli"],
        "Rwanda": ["beans", "cassava leaves", "plantain", "sweet potato", "onion", "tomato"],
        "South Africa": ["maize meal", "beef or sausage", "tomato", "onion", "cabbage", "curry spice"],
        "Tanzania": ["rice or maize flour", "coconut milk", "plantain", "fish", "tomato", "onion"],
        "Uganda": ["matoke or plantain", "groundnuts", "beans", "cassava flour", "tomato", "onion"],
        "Zambia": ["maize meal", "groundnuts", "pumpkin leaves", "tomato", "onion", "dried fish"],
        "Zimbabwe": ["maize meal", "peanuts", "pumpkin leaves", "beans", "tomato", "onion"],
    }

    recipes: List[Recipe] = []
    for country, dishes in country_dishes.items():
        cuisine = COUNTRY_TO_THEMEALDB_AREA.get(country.casefold(), country)
        for index, name in enumerate(dishes):
            ingredients = [Ingredient(None, "", item) for item in pantry[country]]
            ingredients.append(Ingredient(None, "", "salt and black pepper to taste"))
            steps = [
                f"Prepare the ingredients for {name}: wash and chop the vegetables, and cut or soak the main ingredients as needed.",
                "Heat a little oil or water in a suitable pot. Add the onion and aromatics, then cook until fragrant.",
                "Add the main ingredients and the remaining vegetables or grains. Season with salt and the spices used for this dish.",
                "Add water or stock as needed, then simmer or cook until the ingredients are tender and the flavours come together.",
                "Taste, adjust the seasoning, and serve hot. Pair with the traditional starch or side commonly served with this dish.",
            ]
            category = "Vegetarian" if any(word in name.casefold() for word in
                ("greens", "morogo", "isombe", "ifisashi", "chakalaka", "gomen", "shiro", "lentil", "beans", "derere")) else "Main"
            recipes.append(Recipe(
                name=name, emoji="🍲", category=category, cuisine=cuisine,
                minutes=35 + (index % 4) * 10,
                difficulty="Easy" if index % 3 == 0 else "Medium",
                servings=4, ingredients=ingredients, steps=steps,
                tip=f"This is a flexible built-in {country} recipe outline; adjust the seasoning and method to your family's regional version.",
                meal_id="builtin_" + country.casefold().replace(" ", "_") + "_" + str(index + 1),
                source="Built-in", area_tags=[country, cuisine],
            ))
    return recipes

# this class creates the small recipe cards displayed on the main browsing page
# each card contains#
# Food photograph
# recipe name
# food emoji
# Country?cusine
# category 
# recipe source
# favourite heart
# recent-viewing information, when applicable

class RecipeCard(RoundCard):
    """A recipe tile with a real TheMealDB photo, name and key facts."""

    def __init__(self, parent, recipe: Recipe, is_favorite: bool, on_open, on_toggle,
                 viewed_ago: str = ""):
        super().__init__(parent, fill=Theme.CARD, radius=18, pad=12, width=10)
        self.recipe = recipe
        self.photo = None
        self._photo_future = None
        body = self.body

        self.photo_label = tk.Label(body, text="Loading meal photo…", bg=Theme.CARD,
                                    fg=Theme.MUTED, font=(Theme.FONT, 9),
                                    width=30, height=7, anchor="center")
        self.photo_label.pack(fill="x", pady=(0, 8))
        self._load_card_photo()

        top = tk.Frame(body, bg=Theme.CARD)
        top.pack(fill="x")
        make_label(top, recipe.emoji, 20, bg=Theme.CARD).pack(side="left")
        self.heart = make_label(top, "♥", 18, Theme.MUTED, bg=Theme.CARD)
        self.heart.pack(side="right", anchor="n")
        self.heart.bind("<Button-1>", lambda e: on_toggle(recipe))

        make_label(body, recipe.name, 12, Theme.TEXT, True, bg=Theme.CARD,
                   wraplength=205, justify="left", anchor="w").pack(fill="x", pady=(7, 2))
        make_label(body, f"{recipe.cuisine}  ·  {recipe.category}", 9, Theme.MUTED,
                   bg=Theme.CARD, anchor="w").pack(fill="x")

        info = tk.Frame(body, bg=Theme.CARD)
        info.pack(fill="x", pady=(8, 0))
        make_label(info, f"{recipe.source} recipe", 9, Theme.MUTED, bg=Theme.CARD).pack(side="left")
        make_label(info, f"ID {recipe.meal_id}" if recipe.meal_id else "Online recipe", 8,
                   Theme.MUTED, bg=Theme.CARD).pack(side="right")

        if viewed_ago:
            make_label(body, f"Viewed {viewed_ago}", 9, Theme.ACCENT,
                       bg=Theme.CARD).pack(anchor="w", pady=(6, 0))

        bind_click(self, lambda: on_open(recipe), skip=(self.heart,))
        self.heart.configure(cursor="hand2")
        self.set_favorite(is_favorite)
        for widget in (self, body):
            widget.bind("<Enter>", lambda e: self.set_fill(Theme.CARD_HOVER), add="+")
            widget.bind("<Leave>", self._on_leave, add="+")

# startes a bg worker that downloads the photograph

    def _load_card_photo(self):
        def worker():
            try:
                image_path = download_meal_image(self.recipe)
                dispatch_to_ui(self, lambda path=image_path: self._show_card_photo(path))
            except Exception:
                try:
                    dispatch_to_ui(self, lambda: self.photo_label.configure(
                        text="Photo unavailable", image="", height=5))
                except tk.TclError:
                    pass
        if self.recipe.image_url or self.recipe.source == "Built-in":
            self._photo_future = IMAGE_EXECUTOR.submit(worker)
        else:
            self.photo_label.configure(text="No photo supplied", height=5)

    def destroy(self):
        """Cancel queued photo work when a card is removed from the page."""
        future = getattr(self, "_photo_future", None)
        if future is not None:
            future.cancel()
        super().destroy()

# uses pillow to open the downloaded photograph

    def _show_card_photo(self, image_path: Path):
        if not self.winfo_exists():
            return
        try:
            from PIL import Image, ImageTk
            with Image.open(image_path) as source:
                image = source.convert("RGB")
                image.thumbnail((230, 135))
                self.photo = ImageTk.PhotoImage(image)
            self.photo_label.image = self.photo
            self.photo_label.configure(image=self.photo, text="", height=0, width=0)
        except Exception:
            self.photo_label.configure(text="Could not display photo", image="", height=5)

    def _on_leave(self, event) -> None:
        try:
            widget = self.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, KeyError):
            widget = None
        while widget is not None and widget is not self:
            widget = widget.master
        if widget is None:
            self.set_fill(Theme.CARD)

    def set_favorite(self, is_favorite: bool) -> None:
        self.heart.configure(fg=Theme.RED if is_favorite else Theme.MUTED)

# inherits from Tinker's frame class

class RecipeWindow(tk.Frame):
    """Recipe details embedded in the main window, with an in-app back button."""

    def __init__(self, parent, recipe: Recipe, favorites: FavoriteStore, on_favorite_change, on_back):
        super().__init__(parent, bg=Theme.BG)
        self.recipe = recipe
        self.favorites = favorites
        self.on_favorite_change = on_favorite_change
        self.on_back = on_back
        self.servings = recipe.servings

        navigation = tk.Frame(self, bg=Theme.BG)
        navigation.pack(fill="x", padx=18, pady=(12, 4))
        make_button(navigation, "← Back to browsing", self.on_back,
                    bg=Theme.CARD2, hover=Theme.BORDER, fg=Theme.TEXT).pack(side="left")
        make_label(navigation, recipe.name, 13, Theme.TEXT, True).pack(side="left", padx=14)

        # Everything sits inside a scrollable area so long recipes fit.
        scroll = ScrollableFrame(self)
        scroll.pack(fill="both", expand=True)
        self.content = tk.Frame(scroll.inner, bg=Theme.BG)
        self.content.pack(fill="both", expand=True, padx=18, pady=16)

        self._build_header()
        self._build_food_image()
        self._build_actions()
        self._build_ingredients()
        self._build_method()
        if recipe.tip:
            self._build_tip()

    # ----- building the sections ------------------------------------------------

    # dislplayes
    # large food enoji recipe title
    # cuisine
    #category
    # orogin
    # cooking time
    # diffculty
    #servings

    # it uses smaller information tilies for the cooking time, diffculty ans serving quantity

    def _build_header(self) -> None:
        """Big emoji, title, cuisine line and three info tiles."""
        recipe = self.recipe
        top = tk.Frame(self.content, bg=Theme.BG)
        top.pack(fill="x")
        tk.Label(top, text=recipe.emoji, bg=Theme.BG,
                 font=(Theme.EMOJI, 54)).pack(side="left", padx=(0, 18))
        titles = tk.Frame(top, bg=Theme.BG)
        titles.pack(side="left", fill="x")
        make_label(titles, recipe.name, 24, Theme.TEXT, True, wraplength=520,
                   justify="left", anchor="w").pack(anchor="w")
        make_label(titles, f"{recipe.cuisine} cuisine  ·  {recipe.category}", 11,
                   Theme.MUTED).pack(anchor="w", pady=(2, 0))
        make_label(titles, "Origin: " + recipe.origin, 10, Theme.ACCENT,
                   wraplength=520, justify="left", anchor="w").pack(anchor="w", pady=(6, 0))

        # Three tiles: time, difficulty and the servings stepper.
        tiles = tk.Frame(self.content, bg=Theme.BG)
        tiles.pack(fill="x", pady=(18, 0))
        for column in range(3):
            tiles.grid_columnconfigure(column, weight=1, uniform="tile")
        self._tile(tiles, 0, "TIME", f"{recipe.minutes} min" if recipe.minutes else "Not provided", Theme.TEXT)
        self._tile(tiles, 1, "DIFFICULTY", recipe.difficulty, recipe.difficulty_color)
        self._build_servings_tile(tiles)

# creates an individual information panel

    def _tile(self, parent, column, title, value, color):
        """One small rounded info tile."""
        card = RoundCard(parent, fill=Theme.TILE, radius=14, pad=12, outline=Theme.TILE, width=10)
        card.grid(row=0, column=column, sticky="nsew", padx=5)
        make_label(card.body, title, 8, Theme.MUTED, True, bg=Theme.TILE).pack(anchor="w")
        make_label(card.body, value, 14, color, True, bg=Theme.TILE).pack(anchor="w", pady=(4, 0))

# creates the plus and minus buttons

    def _build_servings_tile(self, parent) -> None:
        """The tile with - and + buttons that rescale the ingredients."""
        card = RoundCard(parent, fill=Theme.TILE, radius=14, pad=12, outline=Theme.TILE, width=10)
        card.grid(row=0, column=2, sticky="nsew", padx=5)
        make_label(card.body, self.recipe.yields.upper(), 8, Theme.MUTED, True,
                   bg=Theme.TILE).pack(anchor="w")
        row = tk.Frame(card.body, bg=Theme.TILE)
        row.pack(anchor="w", pady=(2, 0))
        make_button(row, "−", lambda: self._change_servings(-1), bg=Theme.CARD2,
                    hover=Theme.BORDER, fg=Theme.TEXT, padx=9, pady=0).pack(side="left")
        self.servings_label = make_label(row, str(self.servings), 15, Theme.TEXT, True,
                                         bg=Theme.TILE, width=3)
        self.servings_label.pack(side="left")
        make_button(row, "+", lambda: self._change_servings(1), bg=Theme.CARD2,
                    hover=Theme.BORDER, fg=Theme.TEXT, padx=9, pady=0).pack(side="left")

# creates the food photograph section
# it initally displayes 
# Loading food photo
# it then downloads the miage using a bg worker

    def _build_food_image(self) -> None:
        """Display the exact image URL supplied with this TheMealDB recipe."""
        card = self._section("FOOD PHOTO")
        self.image_label = make_label(card.body, self.recipe.emoji + "\nLoading food photo...",
                                      18, Theme.MUTED, bg=Theme.CARD, justify="center",
                                      width=48, height=8)
        self.image_label.pack(fill="x", pady=(0, 8))
        make_button(card.body, "Find another photo online",
                    lambda: webbrowser.open(self.recipe.image_search_url),
                    bg=Theme.CARD2, hover=Theme.BORDER, fg=Theme.TEXT).pack(anchor="w")

        def worker() -> None:
            try:
                image_path = download_meal_image(self.recipe)
                dispatch_to_ui(self, lambda path=image_path: self._show_food_photo(path))
            except Exception as error:
                message = str(error)
                try:
                    dispatch_to_ui(self, lambda msg=message: self.image_label.configure(
                        text=self.recipe.emoji + "\nPhoto unavailable: " + msg[:100], image=""))
                except tk.TclError:
                    pass

        if self.recipe.image_url or self.recipe.source == "Built-in":
            IMAGE_EXECUTOR.submit(worker)
        else:
            self.image_label.configure(text=self.recipe.emoji + "\nNo photo was supplied for this meal.")

    def _show_food_photo(self, image_path: Path) -> None:
        """Display the downloaded image using Pillow."""
        if not self.winfo_exists():
            return
        try:
            from PIL import Image, ImageTk
            with Image.open(image_path) as source:
                image = source.convert("RGB")
                image.thumbnail((620, 360))
                self.food_photo = ImageTk.PhotoImage(image)
            self.image_label.image = self.food_photo
            self.image_label.configure(image=self.food_photo, text="", height=0, width=0)
        except ImportError:
            self.image_label.configure(
                text="Install Pillow to display this photo:\npython -m pip install pillow")
        except Exception:
            self.image_label.configure(text=self.recipe.emoji + "\nCould not display this photo.")

# creates tgree buttons 
# watch viedo
#explore orogin
# save recipe

    def _build_actions(self) -> None:
        """The Watch video and Save buttons."""
        row = tk.Frame(self.content, bg=Theme.BG)
        row.pack(fill="x", pady=(18, 4))
        make_button(row, "▶  Watch video", self._watch_video).pack(side="left")
        make_button(row, "🌍  Explore origin", self._explore_origin,
                    bg=Theme.CARD2, hover=Theme.BORDER, fg=Theme.TEXT).pack(side="left", padx=(10, 0))
        self.fav_button = make_button(row, "", self._toggle_favorite, bg=Theme.CARD2,
                                      hover=Theme.BORDER, fg=Theme.TEXT)
        self.fav_button.pack(side="left", padx=(10, 0))
        self._update_fav_button()

# is a resuiable function for creating rounded sections it is usesd for 
# food photos
# ingeridents
# cooking methods
# chef's tips

    def _section(self, title: str) -> RoundCard:
        """Create a titled rounded card for ingredients, method or the tip."""
        make_label(self.content, title, 10, Theme.MUTED, True).pack(anchor="w", pady=(20, 8))
        card = RoundCard(self.content, fill=Theme.CARD, radius=18, pad=18)
        card.pack(fill="x")
        return card

    def _build_ingredients(self) -> None:
        """Empty card for ingredients; _render_ingredients fills it (and refills it on scaling)."""
        card = self._section("INGREDIENTS")
        self.ingredient_frame = tk.Frame(card.body, bg=Theme.CARD)
        self.ingredient_frame.pack(fill="x")
        self.ingredient_frame.grid_columnconfigure(1, weight=1)
        self._render_ingredients()

    def _build_method(self) -> None:
        """Numbered cooking steps."""
        card = self._section("METHOD")
        for number, text in enumerate(self.recipe.steps, start=1):
            row = tk.Frame(card.body, bg=Theme.CARD)
            row.pack(fill="x", pady=7)
            badge = make_label(row, str(number), 11, Theme.ACCENT, True, bg=Theme.CARD2,
                               width=3, pady=4)
            badge.pack(side="left", anchor="n")
            make_label(row, text, 11, Theme.TEXT, bg=Theme.CARD, wraplength=540,
                       justify="left", anchor="w").pack(side="left", padx=(14, 0), fill="x")

    def _build_tip(self) -> None:
        """A highlighted chef's tip."""
        card = self._section("CHEF'S TIP")
        make_label(card.body, "💡  " + self.recipe.tip, 11, Theme.TEXT, bg=Theme.CARD,
                   wraplength=600, justify="left", anchor="w").pack(fill="x")

    # ----- behaviour --------------------------------------------------------------1123123

    # redraws the ingredient list using the currrently slected serving quantity 
    
    def _render_ingredients(self) -> None:
        """Redraw the ingredient list using the current servings."""
        for child in self.ingredient_frame.winfo_children():
            child.destroy()
        factor = self.servings / self.recipe.servings          # e.g. 8 / 4 = 2.0 (double)
        for row, ingredient in enumerate(self.recipe.ingredients):
            make_label(self.ingredient_frame, ingredient.amount_text(factor), 11,
                       Theme.ACCENT, True, bg=Theme.CARD, width=11,
                       anchor="w").grid(row=row, column=0, sticky="w", pady=4)
            make_label(self.ingredient_frame, ingredient.name_text(factor), 11, Theme.TEXT,
                       bg=Theme.CARD, wraplength=420, justify="left",
                       anchor="w").grid(row=row, column=1, sticky="w", pady=4)

    def _change_servings(self, delta: int) -> None:
        """Add or remove a serving (never below 1), then rescale the ingredients."""
        self.servings = max(1, min(99, self.servings + delta))
        self.servings_label.configure(text=str(self.servings))
        self._render_ingredients()

    def _watch_video(self) -> None:
        """Open a YouTube search for this recipe in the default browser."""
        webbrowser.open(self.recipe.video_url)

    def _explore_origin(self) -> None:
        """Search the web for the dish's history and regional origin."""
        query = f"{self.recipe.name} traditional origin history {self.recipe.origin}"
        webbrowser.open("https://www.google.com/search?q=" + quote_plus(query))

    def _toggle_favorite(self) -> None:
        """Heart or un-heart this recipe and tell the main window."""
        self.favorites.toggle(self.recipe.name)
        self._update_fav_button()
        self.on_favorite_change()

    def _update_fav_button(self) -> None:
        saved = self.favorites.is_favorite(self.recipe.name)
        self.fav_button.configure(text="♥  Saved" if saved else "♡  Save recipe",
                                  fg=Theme.RED if saved else Theme.TEXT)

# is the largest and most important class in the program the recipe class connects all the other classes togther 
# it manages 
# The main window
# Api connections
# Recipe searching 
# country filtering
# Pagination
# favourites
# recent dishes
# background processing

class RecipeApp:
    """The main window. It builds the screen and connects the model to the views."""

    MIN_CARD_WIDTH = 250          # cards never get narrower than this
    PAGE_SIZE = 56                # show up to 56 dishes per page

    def __init__(self):
        # --- model objects (the data) ---
        # The app catalogue is loaded from TheMealDB at startup; it is not hard-coded.
        self.catalogue_recipes: List[Recipe] = build_nigerian_recipes() + build_african_builtin_recipes()
        self.book = RecipeBook(self.catalogue_recipes)
        self.favorites = FavoriteStore(CONFIG_PATH)
        self.spoonacular_key = load_spoonacular_key()
        self.api_ninjas_key = load_api_ninjas_key()
        self.area_counts = {}
        # --- screen state ---
        self.selected = "All"             # active filter chip
        self.cards: List[RecipeCard] = [] # cards currently on screen
        self.columns = 0                  # how many cards fit per row right now
        self.chips = {}                   # chip name -> its label widget
        self.page = 0
        self.filtered_recipes: List[Recipe] = []
        self.recent_recipes: List[Recipe] = []
        self.recent_timestamps = {}
        self._load_recent_recipes()
        self.detail_view = None
        self._pending_refresh = None

        self.root = tk.Tk()
        self.root.title("Recipe Book")
        self.root.geometry("1120x800")
        self.root.minsize(560, 520)
        self.root.configure(bg=Theme.BG)

        # Style the country combobox so its input field blends into the app
        # background instead of appearing as a white system-themed control.
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")  # allows the combobox colours to be themed
        except tk.TclError:
            pass
        style.configure(
            "RecipeBook.TCombobox",
            fieldbackground=Theme.BG,
            background=Theme.BG,
            foreground=Theme.TEXT,
            arrowcolor=Theme.MUTED,
            bordercolor=Theme.BG,
            lightcolor=Theme.BG,
            darkcolor=Theme.BG,
            relief="flat",
            padding=5
        )
        style.map(
            "RecipeBook.TCombobox",
            fieldbackground=[("readonly", Theme.BG), ("!disabled", Theme.BG)],
            foreground=[("disabled", Theme.MUTED), ("!disabled", Theme.TEXT)],
            selectbackground=[("!disabled", Theme.CARD2)],
            selectforeground=[("!disabled", Theme.TEXT)],
            background=[("active", Theme.BG), ("!disabled", Theme.BG)]
        )

        # The status bar is packed first so it always keeps its space at the bottom.
        self.status = tk.StringVar()
        make_label(self.root, "", 9, Theme.MUTED, textvariable=self.status, anchor="w",
                   padx=28, pady=8).pack(fill="x", side="bottom")

        self.browse_view = tk.Frame(self.root, bg=Theme.BG)
        self.browse_view.pack(fill="both", expand=True)
        outer = tk.Frame(self.browse_view, bg=Theme.BG)
        outer.pack(fill="both", expand=True, padx=18, pady=(16, 0))
        self._build_header(outer)
        self._build_search(outer)
        self._build_filters(outer)
        self._build_grid(outer)
        self._refresh_country_options()
        self.refresh()
        self.status.set("Loading TheMealDB catalogue…")
        self.root.after(50, self._process_ui_callbacks)
        self._load_full_catalogue()

    # ----- building the screen ----------------------------------------------------

    # creates the heading at the top of the applaction

    def _build_header(self, parent) -> None:
        """Title and tagline."""
        header = tk.Frame(parent, bg=Theme.BG)
        header.pack(fill="x", pady=(0, 16))
        make_label(header, "🍽  Recipe Book", 24, Theme.TEXT, True).pack(side="left")
        make_label(header, "Explore recipes with API Ninjas + TheMealDB + Spoonacular" if APP_API_MODE == "all_three" else "Explore recipes with API Ninjas", 10, Theme.MUTED).pack(
            side="left", padx=(14, 0), pady=(12, 0))

# creates 2 imptorant variables 
# StringVar is a tinker variable that stores text and can automatically update assocatied widgets
# The first stores the dish-search text
# the second atores the seleced country

    def _build_search(self, parent) -> None:
        """Build search controls in a responsive grid that wraps at narrow widths."""
        card = RoundCard(parent, fill=Theme.CARD, radius=18, pad=10)
        card.pack(fill="x", pady=(0, 14))
        body = card.body
        self.query = tk.StringVar()
        self.area_filter = tk.StringVar(value="All countries / regions")
        self.query.trace_add("write", lambda *args: self._schedule_refresh())
        self.area_filter.trace_add("write", lambda *args: self._schedule_refresh())

        self.search_entry = tk.Entry(
            body, textvariable=self.query, font=(Theme.FONT, 11), relief="flat",
            bg=Theme.CARD, fg=Theme.TEXT, insertbackground=Theme.TEXT,
            highlightthickness=0
        )
        make_label(body, "🔍", 13, bg=Theme.CARD).grid(row=0, column=0, padx=(4, 8), pady=4, sticky="w")
        self.search_entry.grid(row=0, column=1, columnspan=5, sticky="ew", padx=(0, 4), pady=4, ipady=8)
        make_label(body, "Country:", 9, Theme.MUTED, bg=Theme.CARD).grid(row=1, column=0, padx=(4, 6), pady=4, sticky="w")
        suggested_areas = ["All countries / regions"] + [f"{name} (0 dishes)" for name in COUNTRY_OPTIONS]
        self.area_box = ttk.Combobox(
            body, textvariable=self.area_filter, state="normal",
            values=suggested_areas, width=19, style="RecipeBook.TCombobox"
        )
        self.area_box.grid(row=1, column=1, sticky="ew", padx=(0, 6), pady=4, ipady=3)
        self.area_box.bind("<<ComboboxSelected>>", self._on_area_selected)
        self.area_box.bind("<Return>", lambda event: self.search_country_online())
        self.country_search_button = make_button(
            body, "Find country", self.search_country_online, bg=Theme.ACCENT,
            hover=Theme.ACCENT_HOVER, fg="#1A0F08", padx=10, pady=7)
        self.country_search_button.grid(row=1, column=2, sticky="ew", padx=3, pady=4)
        self.both_search_button = make_button(
            body, ("Search API Ninjas" if APP_API_MODE == "ninjas_only" else "Search all 3 APIs"), self.search_both_apis, bg=Theme.CARD2,
            hover=Theme.BORDER, fg=Theme.TEXT, padx=10, pady=7)
        self.both_search_button.grid(row=1, column=3, sticky="ew", padx=3, pady=4)
        # API keys are configured in the constants near the beginning of this file.
        if APP_API_MODE == "ninjas_only":
            self.both_search_button.configure(text="Search API Ninjas")
        body.grid_columnconfigure(1, weight=1)
        body.bind("<Configure>", self._wrap_search_controls, add="+")

        help_text = ("Search dish names and country-specific dish keywords across API Ninjas, TheMealDB and Spoonacular. Set the API key constants near the beginning of this Python file."
                     if APP_API_MODE == "all_three" else
                     "Search recipe titles with API Ninjas. Country searches use dish-name keywords; ingredient search and the full Drinks catalogue are not available through this Recipe API endpoint.")
        make_label(parent, help_text, 9, Theme.MUTED).pack(anchor="w", pady=(0, 12))


# adjusts the search controlas when the applaction window becomes narrower
# for example if the window is wide the search controls can sit alongside each other
#  When the window is narrower the butons move onto another row
# this prevents the controls from becoming squashed
 
    def _wrap_search_controls(self, event=None) -> None:
        """Move search buttons to extra rows when the window becomes narrow."""
        if not hasattr(self, "country_search_button"):
            return
        width = self.root.winfo_width()
        compact = width < 900
        if compact:
            self.search_entry.grid_configure(columnspan=5)
            self.country_search_button.grid_configure(row=2, column=0, columnspan=2, sticky="ew")
            self.both_search_button.grid_configure(row=2, column=2, columnspan=2, sticky="ew")
            self.area_box.grid_configure(columnspan=5, sticky="ew")
            # Keep the country label on its own compact row.
            self.search_entry.grid_configure(row=0, column=1, columnspan=5)
            self.area_box.grid_configure(row=1, column=1, columnspan=5)
        else:
            self.area_box.grid_configure(row=1, column=1, columnspan=1, sticky="ew")
            self.country_search_button.grid_configure(row=1, column=2, columnspan=1, sticky="ew")
            self.both_search_button.grid_configure(row=1, column=3, columnspan=1, sticky="ew")

# function creates an additional wordwide food-search window when the relevent Api providers are enabled

    def open_worldwide_search(self) -> None:
        """Open the TheMealDB worldwide search screen when that provider is enabled."""
        if APP_API_MODE == "ninjas_only":
            messagebox.showinfo("Worldwide search", "This version uses API Ninjas only. Use the main search box to search recipe titles.", parent=self.root)
            return
        window = tk.Toplevel(self.root)
        window.title("Worldwide Food Search")
        window.geometry("900x700")
        window.minsize(680, 520)
        window.configure(bg=Theme.BG)
        window.transient(self.root)

        heading = tk.Frame(window, bg=Theme.BG)
        heading.pack(fill="x", padx=22, pady=(20, 10))
        make_label(heading, "🌍  Explore food around the world", 20, Theme.TEXT, True).pack(anchor="w")
        make_label(heading, "Search by dish or ingredient, or browse recipes by country/region.",
                   10, Theme.MUTED).pack(anchor="w", pady=(4, 0))

        controls = tk.Frame(window, bg=Theme.CARD, padx=12, pady=12)
        controls.pack(fill="x", padx=22, pady=(4, 12))
        query_var = tk.StringVar()
        tk.Entry(controls, textvariable=query_var, font=(Theme.FONT, 11), relief="flat",
                 bg=Theme.CARD2, fg=Theme.TEXT, insertbackground=Theme.TEXT).pack(
                     side="left", fill="x", expand=True, ipady=8, padx=(0, 10))
        area_var = tk.StringVar(value="All countries / regions")
        area_box = ttk.Combobox(controls, textvariable=area_var, state="readonly",
                                values=["All countries / regions"], width=24)
        area_box.pack(side="left", padx=(0, 10))
        status = tk.StringVar(value="Loading country and region list…")
        results_area = ScrollableFrame(window)
        results_area.pack(fill="both", expand=True, padx=22, pady=(0, 10))
        result_label = make_label(results_area.inner, "Choose a country or enter a food name, then press Search.",
                                  11, Theme.MUTED, justify="center")
        result_label.pack(pady=30)
        result_cards = []

        def show_status(message):
            status.set(message)

        make_label(window, "", 9, Theme.MUTED, textvariable=status, anchor="w",
                   padx=24, pady=7).pack(fill="x", side="bottom")

        def load_areas():
            try:
                payload = themealdb_request("list.php", a="list")
                areas = sorted({item.get("strArea", "") for item in (payload.get("meals") or [])
                                if item.get("strArea")})
                dispatch_to_ui(window, lambda: area_box.configure(
                    values=["All countries / regions"] + areas))
                dispatch_to_ui(window, lambda: show_status(
                    f"Loaded {len(areas)} countries/regions from TheMealDB."))
            except Exception:
                dispatch_to_ui(window, lambda: show_status(
                    "Could not load the country list. You can still search by dish name."))

        def run_search():
            query = query_var.get().strip()
            area = area_var.get()
            if not query and area == "All countries / regions":
                show_status("Enter a dish/ingredient or choose a country/region first.")
                return
            search_button.configure(state="disabled", text="Searching…")
            show_status("Searching TheMealDB worldwide…")
            for card in result_cards:
                card.destroy()
            result_cards.clear()
            result_label.pack_forget()

            def worker():
                try:
                    meals = []
                    if area != "All countries / regions":
                        summaries = themealdb_request("filter.php", a=area).get("meals") or []
                        # The area endpoint returns IDs; fetch full details for recipe cards.
                        for summary in summaries:
                            details = themealdb_request("lookup.php", i=summary["idMeal"]).get("meals") or []
                            if details:
                                meals.append(details[0])
                    elif query:
                        # Search by dish name and by main ingredient, then combine results.
                        meals = themealdb_request("search.php", s=query).get("meals") or []
                        ingredient_matches = themealdb_request(
                            "filter.php", i=query.replace(" ", "_")).get("meals") or []
                        existing_ids = {meal.get("idMeal") for meal in meals}
                        for summary in ingredient_matches[:15]:
                            if summary.get("idMeal") in existing_ids:
                                continue
                            details = themealdb_request("lookup.php", i=summary["idMeal"]).get("meals") or []
                            if details:
                                meals.append(details[0])

                    if query and area != "All countries / regions":
                        needle = query.lower()
                        def contains_query(meal):
                            fields = [meal.get("strMeal", "")] + [
                                meal.get(f"strIngredient{i}", "") or "" for i in range(1, 21)]
                            return any(needle in field.lower() for field in fields)
                        meals = [meal for meal in meals if contains_query(meal)]

                    # Remove duplicates while preserving API order.
                    unique = {}
                    for meal in meals:
                        unique[meal.get("idMeal", meal.get("strMeal", ""))] = meal
                    recipes = [meal_from_api(item) for item in unique.values()]
                    dispatch_to_ui(window, lambda: display_results(recipes))
                except Exception as error:
                    message = str(error)
                    dispatch_to_ui(window, lambda msg=message: search_failed(msg))

            threading.Thread(target=worker, daemon=True).start()

# creates a RecipeCard for every matching recipe 
# clicking on of these cards opens the recipe-details page 

        def display_results(recipes):
            if not window.winfo_exists():
                return
            search_button.configure(state="normal", text="Search")
            for recipe in recipes:
                card = RecipeCard(results_area.inner, recipe,
                                  self.favorites.is_favorite(recipe.name),
                                  lambda selected: (window.destroy(), self.open_recipe(selected)),
                                  self.toggle_favorite)
                card.pack(fill="x", padx=6, pady=6)
                result_cards.append(card)
            if recipes:
                show_status(f"Found {len(recipes)} recipe(s). Select a recipe to see its ingredients and method.")
            else:
                result_label.configure(text="No matching meals were found. Try another dish, ingredient or country.")
                result_label.pack(pady=30)
                show_status("No results found.")
            results_area.scroll_to_top()

        def search_failed(message):
            if not window.winfo_exists():
                return
            search_button.configure(state="normal", text="Search")
            result_label.configure(text="The worldwide search could not connect. Check your internet connection and try again.")
            result_label.pack(pady=30)
            show_status("API error: " + message[:120])

        search_button = make_button(controls, "Search", run_search, padx=18, pady=8)
        query_var.set("")
        threading.Thread(target=load_areas, daemon=True).start()
        query_entry = controls.winfo_children()[0]
        query_entry.bind("<Return>", lambda event: run_search())

# your country dropdown displayes coutry names with dish counts 
# for example Nigeria(40 dishes)
# however the Api search needs the actual country name rather than the country name plus its count
# the function removes the count Nigeria
# this keeps the displayed country information seperate from the actual value

    def _selected_area_name(self) -> str:
        """Remove the live dish-count suffix from a country dropdown selection."""
        value = self.area_filter.get().strip()
        if value.casefold() == "all countries / regions":
            return ""
        if value.endswith(" dishes)") and " (" in value:
            value = value.rsplit(" (", 1)[0]
        elif value.endswith(" dish)") and " (" in value:
            value = value.rsplit(" (", 1)[0]
        return value.strip()

#8483884
# rebuilds the country dropdown 
# it collects
# your built-in country options
# the cuisine names of loaded recipes
# recipe country tags
#
# then it counts how many differnt recipes belong to ecah country

    def _refresh_country_options(self) -> None:
        """Rebuild country options with counts based on recipes actually loaded."""
        names = set(COUNTRY_OPTIONS)
        for recipe in self.catalogue_recipes:
            if recipe.cuisine and recipe.cuisine.casefold() != "international":
                names.add(canonical_country_name(recipe.cuisine))
            for tag in recipe.area_tags:
                if tag:
                    names.add(canonical_country_name(tag))
        counts = {}
        for name in names:
            wanted = name.casefold()
            matching = set()
            for recipe in self.catalogue_recipes:
                cuisine_country = canonical_country_name(recipe.cuisine).casefold()
                tag_countries = {canonical_country_name(tag).casefold() for tag in recipe.area_tags}
                if cuisine_country == wanted or wanted in tag_countries:
                    matching.add(recipe.name.casefold())
            counts[name] = len(matching)
        self.area_counts = counts
        options = ["All countries / regions"]
        for name in sorted(names, key=str.casefold):
            count = counts.get(name, 0)
            noun = "dish" if count == 1 else "dishes"
            options.append(f"{name} ({count} {noun})")
        self.area_box.configure(values=options)
        current = self._selected_area_name()
        if current:
            count = counts.get(current, 0)
            noun = "dish" if count == 1 else "dishes"
            self.area_filter.set(f"{current} ({count} {noun})")

# runs when the user selects a country

    def _on_area_selected(self, event=None) -> None:
        """Show cached country recipes immediately, then refresh that country's API results."""
        self.page = 0       # first returns the user to the first page and updates the visable recipes 
        self.refresh()
        area = self._selected_area_name()
        # Always refresh a selected country, not only when its local result list
        # is empty. This recovers dishes missed by the initial catalogue load and
        # adds newly found Nigerian keyword matches without replacing other meals.
        if area:
            self.search_country_online()    # then: starts an online country search 
    # this means that the applaction can immediatly display already-loaded recipes while also searching for additional dishes

# functions can display a dialog asking the user for an APi key 
# they check that the entered key isn't empty
# they then appempt to save the key and update the appplactions status message 

    def set_spoonacular_key(self) -> None:
        """Ask for the user's Spoonacular key and save it locally for future runs."""
        key = simpledialog.askstring(
            "Spoonacular API key",
            "Paste your Spoonacular API key. It will be saved in your user folder.\n\n"
            "You can also set the SPOONACULAR_API_KEY environment variable instead.",
            parent=self.root, show="*"
        )
        if key is None:
            return
        key = key.strip()
        if not key:
            self.status.set("No Spoonacular key entered. TheMealDB will remain available.")
            return
        try:
            save_spoonacular_key(key)
            self.spoonacular_key = key
            self.status.set("Spoonacular key saved. Search both APIs to find additional recipes.")
        except OSError as error:
            messagebox.showerror("Could not save API key", str(error), parent=self.root)

    def set_api_ninjas_key(self) -> None:
        """Ask for and save the API Ninjas key."""
        key = simpledialog.askstring(
            "API Ninjas API key",
            "Paste your API Ninjas key. It will be saved in your user folder.\n\n"
            "You can also set the API_NINJAS_API_KEY environment variable.",
            parent=self.root, show="*"
        )
        if key is None:
            return
        key = key.strip()
        if not key:
            self.status.set("No API Ninjas key entered.")
            return
        try:
            save_api_ninjas_key(key)
            self.api_ninjas_key = key
            self.status.set("API Ninjas key saved. You can now search its recipe catalogue.")
        except OSError as error:
            messagebox.showerror("Could not save API key", str(error), parent=self.root)

# a short function
# instead of implementing another search system, it calls tha main search function
# this is an exapmle of code resuse

    def search_country_online(self) -> None:
        """Backward-compatible country button: search both recipe sources."""
        self.search_both_apis()

# the function can have three search providers 
# it uses the current dish-search text and slected country 

    def search_both_apis(self) -> None:
        """Search TheMealDB and Spoonacular, then add results to the persistent catalogue."""
        query = self.query.get().strip()
        area = self._selected_area_name()
        if not query and not area:
            # Selecting All countries / regions restores the full merged catalogue.
            self.book = RecipeBook(self.catalogue_recipes)
            self.page = 0
            self.refresh()
            self.status.set(f"Showing all {len(self.catalogue_recipes)} loaded recipes.")
            return

        self._area_search_token = getattr(self, "_area_search_token", 0) + 1
        token = self._area_search_token
        self.country_search_button.configure(state="disabled", text="Searching…")
        self.both_search_button.configure(state="disabled", text="Searching…")
        if APP_API_MODE == "ninjas_only":
            self.status.set("Searching API Ninjas…")
        else:
            self.status.set("Searching API Ninjas, TheMealDB and Spoonacular…")

        def worker():
            recipes = []
            errors = []
            # TheMealDB area filter returns summary rows; fetch every matching ID
            # with a bounded worker pool rather than silently stopping at 80.
            if APP_API_MODE != "ninjas_only":
                try:
                    meals = []
                    def get_meal_details(summary):
                        meal_id = summary.get("idMeal")
                        if not meal_id:
                            return None
                        records = themealdb_request("lookup.php", i=meal_id).get("meals") or []
                        return records[0] if records else None

                    if area:
                        # First use TheMealDB's own area filter with its cuisine label
                        # (e.g. Nigeria -> Nigerian). Then search local dish names as a
                        # fallback because some countries are absent from its area list.
                        api_area = COUNTRY_TO_THEMEALDB_AREA.get(area.casefold(), area)
                        summaries = themealdb_request("filter.php", a=api_area).get("meals") or []
                        with ThreadPoolExecutor(max_workers=6) as pool:
                            futures = [pool.submit(get_meal_details, item) for item in summaries]
                            for future in as_completed(futures):
                                try:
                                    item = future.result()
                                    if item:
                                        meals.append(item)
                                except Exception:
                                    continue
                        known_ids = {str(item.get("idMeal") or "") for item in meals}
                        for dish_term in COUNTRY_DISH_QUERIES.get(area.casefold(), []):
                            try:
                                matches = themealdb_request("search.php", s=dish_term).get("meals") or []
                                for item in matches:
                                    meal_id = str(item.get("idMeal") or "")
                                    if meal_id and meal_id not in known_ids:
                                        meals.append(dict(item))
                                        known_ids.add(meal_id)
                            except Exception as error:
                                errors.append(f"TheMealDB dish search ({dish_term}): {error}")

                        # Tag every result from this country search, including meals
                        # returned by TheMealDB's area filter and meals already found
                        # by another search term. Previously only newly-added keyword
                        # results received this tag, which could make Nigerian results
                        # disappear when the UI applied its country filter.
                        for item in meals:
                            item["_requested_area"] = area
                    elif query:
                        meals = themealdb_request("search.php", s=query).get("meals") or []
                        ingredient_matches = themealdb_request(
                            "filter.php", i=query.replace(" ", "_")).get("meals") or []
                        existing = {item.get("idMeal") for item in meals}
                        with ThreadPoolExecutor(max_workers=5) as pool:
                            futures = [pool.submit(get_meal_details, item)
                                       for item in ingredient_matches
                                       if item.get("idMeal") not in existing]
                            for future in as_completed(futures):
                                try:
                                    item = future.result()
                                    if item:
                                        meals.append(item)
                                except Exception:
                                    continue
                    recipes.extend(meal_from_api(item, requested_area=item.get("_requested_area", "")) for item in meals)
                except Exception as error:
                    errors.append("TheMealDB: " + str(error))

            # TheMealDB only supports the exact areas it lists. For countries it
            # does not list (such as Nigeria or Niger), Spoonacular is queried by
            # nationality and well-known dish keywords. These are search matches,
            # not proof that every recipe originated in that country.
            if APP_API_MODE == "all_three" and self.spoonacular_key:
                country_queries = COUNTRY_DISH_QUERIES
                try:
                    if area:
                        nationality = COUNTRY_TO_THEMEALDB_AREA.get(area.casefold(), area)
                        terms = [nationality] + country_queries.get(area.casefold(), [])
                        terms = list(dict.fromkeys(terms))
                        # Search each nationality/dish phrase without a cuisine
                        # restriction. Spoonacular cuisine labels are inconsistent
                        # for regional dishes, so an "African" filter hides matches.
                        # Keep the request count bounded to protect the user's quota.
                        for term in terms[:7]:
                            try:
                                payload = spoonacular_request(
                                    "recipes/complexSearch", self.spoonacular_key,
                                    query=term, number=20, offset=0,
                                    addRecipeInformation="true", instructionsRequired="false",
                                )
                                for item in payload.get("results") or []:
                                    recipes.append(spoonacular_recipe_from_api(item, requested_area=area))
                            except Exception as error:
                                errors.append(f"Spoonacular ({term}): {error}")
                    elif query:
                        payload = spoonacular_request(
                            "recipes/complexSearch", self.spoonacular_key,
                            query=query, number=50, offset=0,
                            addRecipeInformation="true", instructionsRequired="false",
                        )
                        for item in payload.get("results") or []:
                            recipes.append(spoonacular_recipe_from_api(item))
                except Exception as error:
                    errors.append("Spoonacular: " + str(error))
            elif APP_API_MODE == "all_three" and (area or query):
                errors.append("Spoonacular key not configured")

            # API Ninjas searches by recipe title. Its standard response returns
            # one recipe per request; multiple-result limits are a premium feature.
            if self.api_ninjas_key and (area or query):
                try:
                    if area:
                        nationality = COUNTRY_TO_THEMEALDB_AREA.get(area.casefold(), area)
                        terms = ([query] if query else []) + [nationality]
                        terms += COUNTRY_DISH_QUERIES.get(area.casefold(), [])
                        terms = list(dict.fromkeys(term for term in terms if term))[:10]
                    else:
                        terms = [query]
                    for term in terms:
                        try:
                            for item in api_ninjas_request(self.api_ninjas_key, term):
                                if isinstance(item, dict):
                                    recipes.append(api_ninjas_recipe_from_api(item, requested_area=area))
                        except Exception as error:
                            errors.append(f"API Ninjas ({term}): {error}")
                except Exception as error:
                    errors.append("API Ninjas: " + str(error))
            elif area or query:
                errors.append("API Ninjas key not configured")

            # Deduplicate the batch by title before sending it to the UI thread.
            unique = {}
            for recipe in recipes:
                key = " ".join(recipe.name.casefold().split())
                if key and key not in unique:
                    unique[key] = recipe
                elif key and recipe.area_tags:
                    unique[key].area_tags = sorted(set(unique[key].area_tags + recipe.area_tags))
            results = sorted(unique.values(), key=lambda item: item.name.casefold())
            dispatch_to_ui(self.root, lambda items=results, errs=errors:
                           self._combined_search_complete(token, area, items, errs))

        threading.Thread(target=worker, daemon=True).start()

# recives the results after the bg search finishes it first checks weather the search result is still the latest finishes.
# then it re-enables the search buttons

    def _combined_search_complete(self, token: int, area: str,
                                  recipes: List[Recipe], errors: List[str]) -> None:
        if token != getattr(self, "_area_search_token", 0):
            return
        self.country_search_button.configure(state="normal", text="Find country")
        self.both_search_button.configure(state="normal", text=("Search API Ninjas" if APP_API_MODE == "ninjas_only" else "Search all 3 APIs"))

        # Merge into the master catalogue rather than replacing it with a single
        # country's results. This is what makes returning to All restore everything.
        by_title = {" ".join(item.name.casefold().split()): item
                    for item in self.catalogue_recipes}
        added = 0
        for recipe in recipes:
            key = " ".join(recipe.name.casefold().split())
            if not key:
                continue
            existing = by_title.get(key)
            if existing is None:
                self.catalogue_recipes.append(recipe)
                by_title[key] = recipe
                added += 1
            else:
                existing.area_tags = sorted(set(existing.area_tags + recipe.area_tags))
                # Prefer TheMealDB's exact cuisine metadata when it exists; keep
                # the external search tag separately for country-search filtering.

        self.book = RecipeBook(self.catalogue_recipes)
        self.page = 0
        self._refresh_country_options()
        self._populate_filter_chips()
        self.refresh()

        if not recipes:
            if area:
                self.status.set(f"{area}: 0 dishes found in the connected APIs. The country remains listed so you can retry or search a specific dish.")
            elif "API Ninjas key not configured" in errors:
                self.status.set("Add your API Ninjas key to API_NINJAS_API_KEY near the beginning of this Python file, then restart the app.")
            elif "Spoonacular key not configured" in errors:
                self.status.set("No TheMealDB matches. Add your Spoonacular key to SPOONACULAR_API_KEY near the beginning of this Python file, then restart the app.")
            elif errors:
                self.status.set("No matching recipes. " + " | ".join(errors)[:220])
            else:
                self.status.set(
                    f"No matches found for {area or query}. Check your API Ninjas key and quota, "
                    "and try a more specific recipe title or country dish name."
                )
            return

        sources = sorted({recipe.source for recipe in recipes})
        message = f"Found {len(recipes)} API matches; added {added} new dishes from {' + '.join(sources)}."
        if area:
            message += (f" Country searches use recipe keywords for {area}; "
                        "neither API guarantees that every keyword match originated there.")
        if errors:
            message += " " + " | ".join(errors)[:160]
        self.status.set(message)

# is a compatibility function 
# it fowards the completed coi=untry search to _combined_search_complete

    def _country_search_complete(self, token: int, area: str,
                                 recipes: List[Recipe]) -> None:
        """Compatibility wrapper for older callbacks."""
        self._combined_search_complete(token, area, recipes, [])

# displayes an error if the country search fails
# it also reenables the search buttons

    def _country_search_failed(self, token: int, area: str, message: str) -> None:
        if token != getattr(self, "_area_search_token", 0):
            return
        self.country_search_button.configure(state="normal", text="Find country")
        self.both_search_button.configure(state="normal", text=("Search API Ninjas" if APP_API_MODE == "ninjas_only" else "Search all 3 APIs"))
        self.status.set(f"Could not search for {area}. {message[:140]}")

# creates the frame that holsd the filtet buttons

    def _build_filters(self, parent) -> None:
        """Create filter chips; category chips are populated after the API catalogue loads."""
        self.filter_row = tk.Frame(parent, bg=Theme.BG)
        self.filter_row.pack(fill="x", pady=(0, 14))
        self.chips = {}
        self._populate_filter_chips()

# creates the individual categories
# it always includes names = [
#     "All",
#     "Recent",
#     "♥ Favourites",
#     "Drinks"
# ] + categories

    def _populate_filter_chips(self) -> None:
        for child in self.filter_row.winfo_children():
            child.destroy()
        self.chips = {}
        # Always show a dedicated Drinks tab, even while the API catalogue is
        # still loading (or when no drink has been returned yet). Keep it near
        # the front of the navigation so users can find it easily.
        categories = [name for name in self.book.categories()
                      if name.strip().casefold() != "drinks"]
        names = ["All", "Recent", "♥ Favourites", "Drinks"] + categories
        for name in names:
            chip = tk.Label(self.filter_row, text=name,
                            font=(Theme.FONT, 9, "bold"), padx=10, pady=7,
                            cursor="hand2", bg=Theme.CARD2, fg=Theme.TEXT)
            chip.bind("<Button-1>", lambda e, n=name: self._select(n))
            self.chips[name] = chip
        self.filter_row.bind("<Configure>", self._layout_filter_chips, add="+")
        self._layout_filter_chips()
        if self.selected not in self.chips:
            self.selected = "All"
        self._style_chips()

# arrangse the filter buttons if there isnt enough horizontal space, the buttons move onto another row 
# this is another responsive layout feature

    def _layout_filter_chips(self, event=None) -> None:
        """Wrap category, Recent and Favourites tabs onto extra rows as needed."""
        if not self.chips:
            return
        width = max(200, self.filter_row.winfo_width())
        x = 0
        row = 0
        for chip in self.chips.values():
            chip.update_idletasks()
            chip_width = chip.winfo_reqwidth() + 6
            if x and x + chip_width > width:
                row += 1
                x = 0
            chip.place(x=x, y=row * 34)
            x += chip_width
        self.filter_row.configure(height=(row + 1) * 34)

# creates the main srollable area where recipe cards appear

    def _build_grid(self, parent) -> None:
        """Scrollable area that holds the recipe cards."""
        self.grid_area = ScrollableFrame(parent, on_resize=self._on_grid_resize)
        self.grid_area.pack(fill="both", expand=True)
        # Shown instead of cards when nothing matches.
        self.empty = make_label(self.grid_area, "No recipes found.\nTry another search or filter.",
                                13, Theme.MUTED, justify="center")
        self.page_bar = tk.Frame(parent, bg=Theme.BG)
        self.page_bar.pack(fill="x", pady=(8, 8))
        self.previous_button = make_button(self.page_bar, "← Previous", self._previous_page,
                                           bg=Theme.CARD2, hover=Theme.CARD_HOVER,
                                           fg=Theme.TEXT, padx=14, pady=7)
        self.previous_button.pack(side="left")
        self.page_text = make_label(self.page_bar, "Page 1", 9, Theme.MUTED, bg=Theme.BG)
        self.page_text.pack(side="left", expand=True)
        self.next_button = make_button(self.page_bar, "Next →", self._next_page,
                                       bg=Theme.CARD2, hover=Theme.CARD_HOVER,
                                       fg=Theme.TEXT, padx=14, pady=7)
        self.next_button.pack(side="right")

    # ----- behaviour --------------------------------------------------------------

# checks the queue called near the beginning of the file 
# it retrives bg tasks

    def _process_ui_callbacks(self) -> None:
        """Run background-worker callbacks on Tkinter's main thread."""
        try:
            while True:
                widget, callback = UI_CALLBACKS.get_nowait()
                try:
                    if widget.winfo_exists():
                        callback()
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        try:
            if self.root.winfo_exists():
                self.root.after(50, self._process_ui_callbacks)
        except tk.TclError:
            pass

# loads the inital online recipe catelouge
# if the allpaction is using API ninjas only it skips this process
# otherwise, it starts a bg worker

    def _load_full_catalogue(self) -> None:
        """Fetch the alphabet catalogue unless this is the API-Ninjas-only build."""
        if APP_API_MODE == "ninjas_only":
            self.status.set("Ready. Add your API Ninjas key, then search for a recipe or country.")
            self.empty.configure(text="Search for a dish or choose a country, then press Search API Ninjas.\nThe API Ninjas Recipe API returns title-matched recipes.")
            self.empty.place(relx=0.5, rely=0.3, anchor="center")
            return
        def worker():
            collected = {}
            failed_letters = []
            letters = "abcdefghijklmnopqrstuvwxyz"
            try:
                with ThreadPoolExecutor(max_workers=5) as pool:
                    futures = {pool.submit(themealdb_request, "search.php", f=letter): letter
                               for letter in letters}
                    completed = 0
                    first_batch_sent = False
                    for future in as_completed(futures):
                        letter = futures[future]
                        completed += 1
                        try:
                            payload = future.result()
                            for meal in payload.get("meals") or []:
                                meal_id = str(meal.get("idMeal") or "")
                                if meal_id:
                                    collected[meal_id] = meal
                        except Exception:
                            failed_letters.append(letter)

                        # Build the initial screen once, after a few responses arrive.
                        if completed >= 3 and not first_batch_sent:
                            first_batch_sent = True
                            recipes = [meal_from_api(meal) for meal in collected.values()]
                            recipes = [recipe for recipe in recipes
                                       if recipe.category.strip().casefold() != "drinks"
                                       or is_non_alcoholic_drink(recipe)]
                            recipes.sort(key=lambda recipe: recipe.name.casefold())
                            dispatch_to_ui(self.root, lambda items=recipes, done=completed:
                                           self._catalogue_progress(items, [], False, done))

                # The alphabetical search endpoint may not include the complete
                # Drinks category, so fetch that category explicitly as well.
                # The category endpoint returns summaries; look up full records.
                try:
                    drink_summaries = themealdb_request("filter.php", c="Drinks").get("meals") or []
                    with ThreadPoolExecutor(max_workers=6) as pool:
                        drink_futures = {
                            pool.submit(themealdb_request, "lookup.php", i=str(item.get("idMeal", ""))):
                                str(item.get("idMeal", ""))
                            for item in drink_summaries if item.get("idMeal")
                        }
                        for future in as_completed(drink_futures):
                            try:
                                details = future.result().get("meals") or []
                                if details:
                                    drink = details[0]
                                    drink_id = str(drink.get("idMeal") or "")
                                    if drink_id:
                                        collected[drink_id] = drink
                            except Exception:
                                continue
                except Exception as error:
                    failed_letters.append(f"Drinks category ({str(error)[:60]})")

                recipes = [meal_from_api(meal) for meal in collected.values()]
                # Keep drinks in the app non-alcoholic.
                recipes = [recipe for recipe in recipes
                           if recipe.category.strip().casefold() != "drinks"
                           or is_non_alcoholic_drink(recipe)]
                recipes.sort(key=lambda recipe: recipe.name.casefold())
                dispatch_to_ui(self.root, lambda items=recipes, failed=list(failed_letters):
                               self._catalogue_progress(items, failed, True, 26))
            except Exception as error:
                message = str(error)
                dispatch_to_ui(self.root, lambda msg=message: self._catalogue_failed(msg))

        threading.Thread(target=worker, daemon=True).start()

# handles sistuation where TheMEalDB cannnon be reached
# foe example
# no internet connection
# APi unavaliable
# API requeas faliure
# it updates the status message and displayes an error in the recipe area

    def _catalogue_failed(self, message: str) -> None:
        self.status.set("Could not load TheMealDB. Check your internet connection and try again.")
        self.empty.configure(text="TheMealDB catalogue could not be loaded.\n" + message[:160])
        self.empty.place(relx=0.5, rely=0.3, anchor="center")

# this function updates the the applaction while the alphabetical searches are running 

    def _catalogue_progress(self, recipes: List[Recipe], failed_letters: List[str],
                            is_final: bool, letters_done: int) -> None:
        """Refresh visible dishes as API batches arrive and update country choices."""
        # Keep API-loaded catalogue entries while preserving any Spoonacular
        # recipes already discovered during this session.
        # Preserve recipes discovered by country/dish searches while the
        # alphabetical TheMealDB catalogue finishes loading. This includes
        # TheMealDB keyword results as well as Spoonacular results.
        previously_searched = [r for r in self.catalogue_recipes
                               if r.source in {"Spoonacular", "API Ninjas"} or r.area_tags]
        merged = {" ".join(r.name.casefold().split()): r for r in recipes}
        for searched in previously_searched:
            key = " ".join(searched.name.casefold().split())
            if key not in merged:
                merged[key] = searched
            else:
                merged[key].area_tags = sorted(set(merged[key].area_tags + searched.area_tags))
        self.catalogue_recipes = list(merged.values())
        self.book = RecipeBook(self.catalogue_recipes)
        self._refresh_country_options()
        self._populate_filter_chips()
        self.refresh()

        if is_final:
            if recipes:
                message = (f"Loaded {len(recipes)} dishes from TheMealDB. Sorted A–Z. "
                           "The API does not provide popularity scores.")
                if failed_letters:
                    message += f" Some letters could not load: {', '.join(failed_letters)}."
                self.status.set(message)
            else:
                self.status.set("No meals loaded. Check your internet connection or TheMealDB API access.")
                self.empty.configure(text="TheMealDB catalogue could not be loaded.\nCheck your internet connection and try again.")
        elif recipes:
            self.status.set(f"Showing {len(recipes)} dishes so far — loading the rest of TheMealDB catalogue…")
        else:
            self.status.set(f"Connecting to TheMealDB… ({letters_done}/26 letters checked)")

# preformes a similar task when the catelouge has finished loading 
# it merges the newlet loaded TheMealDB recipes with prevously discovered recipes 
# it hten updates the interface and displayes the finial loading status

    def _catalogue_loaded(self, recipes: List[Recipe], failed_letters: List[str]) -> None:
        """Replace the initial catalogue while retaining country-search discoveries."""
        searched = [r for r in self.catalogue_recipes
                    if r.source in {"Spoonacular", "API Ninjas"} or r.area_tags]
        merged = {" ".join(r.name.casefold().split()): r for r in recipes}
        for item in searched:
            key = " ".join(item.name.casefold().split())
            if key not in merged:
                merged[key] = item
            else:
                merged[key].area_tags = sorted(set(merged[key].area_tags + item.area_tags))
        recipes = list(merged.values())
        self.catalogue_recipes = list(recipes)
        self.book = RecipeBook(self.catalogue_recipes)
        self._populate_filter_chips()
        self.refresh()
        if recipes:
            message = (f"Loaded {len(recipes)} dishes from TheMealDB. Sorted A–Z. "
                       "The API does not provide popularity scores in its free V1 catalogue.")
            if failed_letters:
                message += f" Some letters could not load: {', '.join(failed_letters)}."
            self.status.set(message)
        else:
            self.status.set("No meals loaded. Check your internet connection or TheMealDB API access.")
            self.empty.configure(text="TheMealDB catalogue could not be loaded.\nCheck your internet connection and try again.")

# changes the appearence of thr category butttons
# the currently selected category recives the oragne accent colour
# the other catergoies use the normal pannes colour

    def _style_chips(self) -> None:
        """Highlight the selected chip; dim the others."""
        for name, chip in self.chips.items():
            active = name == self.selected
            chip.configure(bg=Theme.ACCENT if active else Theme.CARD2,
                           fg="#1A0F08" if active else Theme.TEXT)
# runs when someone clicks a category 
# for example 
# Drinks
# the function changes the slected category, resets the page to zero, udates the button colours and refreshes the recipe list 

    def _select(self, name: str) -> None:
        """A chip was clicked."""
        self.selected = name
        self.page = 0
        self._style_chips()
        self.refresh()

# creates a consistent infentifier for a recipe it uses the recipe name in loearcase
# this helps prevent the dame dish appearing mutiple times in recent  

    @staticmethod
    def _recent_recipe_key(recipe: Recipe) -> str:
        """Return a stable key so the same recipe is not listed twice."""
        return recipe.meal_id or recipe.name.casefold()

# converts a recipe object into a pyton ditconary 
# because JSON cannot directly save a custon python recipe 
# the function converts the recipe into ordinat=ry data that JSON can store 
# in inclides 
# name 
# enoji
# category 
# cusine 
# ingredients 
# cooking steps 
# photograph URL
# redipe ID
# Source 
# country tags

    @staticmethod
    def _recent_recipe_to_dict(recipe: Recipe) -> dict:
        """Convert a recipe into JSON-safe data for the recent-history file."""
        return {
            "name": recipe.name, "emoji": recipe.emoji, "category": recipe.category,
            "cuisine": recipe.cuisine, "minutes": recipe.minutes,
            "difficulty": recipe.difficulty, "servings": recipe.servings,
            "ingredients": [
                {"amount": item.amount, "unit": item.unit, "name": item.name}
                for item in recipe.ingredients
            ],
            "steps": recipe.steps, "tip": recipe.tip, "yields": recipe.yields,
            "image_url": recipe.image_url, "meal_id": recipe.meal_id,
            "source": recipe.source, "source_url": recipe.source_url,
            "area_tags": recipe.area_tags,
        }

# doest the opposite 
# it takes the saved dictonary and reconstructus a recipe object
# this allows the applaction to restore previously viewed disher after being closed

    @staticmethod
    def _recent_recipe_from_dict(data: dict) -> Recipe:
        """Rebuild a Recipe saved in the recent-history file."""
        ingredients = [
            Ingredient(item.get("amount"), str(item.get("unit", "")),
                       str(item.get("name", "")))
            for item in data.get("ingredients", [])
        ]
        return Recipe(
            name=str(data.get("name", "Unknown meal")),
            emoji=str(data.get("emoji", "🍽️")),
            category=str(data.get("category", "International")),
            cuisine=str(data.get("cuisine", "International")),
            minutes=int(data.get("minutes", 0)),
            difficulty=str(data.get("difficulty", "Not rated")),
            servings=int(data.get("servings", 2)),
            ingredients=ingredients, steps=list(data.get("steps", [])),
            tip=str(data.get("tip", "")), yields=str(data.get("yields", "servings")),
            image_url=str(data.get("image_url", "")),
            meal_id=str(data.get("meal_id", "")),
            source=str(data.get("source", "TheMealDB")),
            source_url=str(data.get("source_url", "")),
            area_tags=list(data.get("area_tags", [])),
        )


#4563835683568


# reads the recent Json file
# it calculates the oldest allowed timestamp

    def _load_recent_recipes(self) -> None:
        """Load recent dishes and discard anything older than 48 hours."""
        cutoff = time.time() - RECENT_MAX_AGE_SECONDS
        try:
            saved_items = json.loads(RECENT_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            saved_items = []

        valid_items = []
        for item in saved_items if isinstance(saved_items, list) else []:
            try:
                opened_at = float(item["opened_at"])
                if opened_at < cutoff:
                    continue
                recipe = self._recent_recipe_from_dict(item["recipe"])
                valid_items.append((opened_at, recipe))
            except (KeyError, TypeError, ValueError):
                continue

        valid_items.sort(key=lambda pair: pair[0], reverse=True)
        self.recent_recipes = [recipe for _, recipe in valid_items[:100]]
        self.recent_timestamps = {self._recent_recipe_key(recipe): opened_at
                                  for opened_at, recipe in valid_items[:100]}
        self._save_recent_recipes()

# saves the recent recipes to the json file 
# it also removes expired entries
# the information is converted to JSOS unsing 
# json.dumps(saved_items, ensure_ascii=False)

    def _save_recent_recipes(self) -> None:
        """Persist only recipes opened within the last 48 hours."""
        cutoff = time.time() - RECENT_MAX_AGE_SECONDS
        saved_items = []
        kept_recipes = []
        kept_timestamps = {}
        for recipe in self.recent_recipes:
            key = self._recent_recipe_key(recipe)
            opened_at = self.recent_timestamps.get(key, 0)
            if opened_at < cutoff:
                continue
            kept_recipes.append(recipe)
            kept_timestamps[key] = opened_at
            saved_items.append({
                "opened_at": opened_at,
                "recipe": self._recent_recipe_to_dict(recipe),
            })
        self.recent_recipes = kept_recipes[:100]
        self.recent_timestamps = kept_timestamps
        try:
            RECENT_PATH.write_text(json.dumps(saved_items, ensure_ascii=False),
                                   encoding="utf-8")
        except OSError:
            pass

# converts a timestamp into redeable text 
# for example 
# less than a minute - just now
# 15 minutes - 15 minutes ago
# 2 hours - 2 hours ago
# and so on

#the function calculates the difference between the current time and the stored timestamp
# it then converts that difference into minutes, hours or days

    @staticmethod
    def _format_recent_age(opened_at: float) -> str:
        """Describe how long ago a recipe was last opened."""
        elapsed = max(0, int(time.time() - opened_at))
        if elapsed < 60:
            return "just now"
        if elapsed < 3600:
            minutes = elapsed // 60
            return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
        if elapsed < 24 * 3600:
            hours = elapsed // 3600
            return f"{hours} hour{'s' if hours != 1 else ''} ago"
        days = elapsed // (24 * 3600)
        return f"{days} day{'s' if days != 1 else ''} ago"

    def _expire_recent_recipes(self) -> None:
        """Remove recipes that have been in Recent for more than 48 hours."""
        cutoff = time.time() - RECENT_MAX_AGE_SECONDS
        self.recent_recipes = [
            recipe for recipe in self.recent_recipes
            if self.recent_timestamps.get(self._recent_recipe_key(recipe), 0) >= cutoff
        ]
        self._save_recent_recipes()

# prevents the applaction from rebulding the recipe cards after every individual keystroke

    def _schedule_refresh(self) -> None:
        """Wait briefly after typing before rebuilding the visible recipe page."""
        if self._pending_refresh is not None:
            try:
                self.root.after_cancel(self._pending_refresh)
            except tk.TclError:
                pass
        self._pending_refresh = self.root.after(300, self._run_scheduled_refresh)

    def _run_scheduled_refresh(self) -> None:
        self._pending_refresh = None
        self.page = 0
        self.refresh()

# checks weather the user is already on the first page
# if not, it subtracts one from the current page number and refreshes the display 

    def _previous_page(self) -> None:
        if self.page > 0:
            self.page -= 1
            self.refresh()

    def _next_page(self) -> None:
        page_count = max(1, (len(self.filtered_recipes) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        if self.page + 1 < page_count:
            self.page += 1
            self.refresh()

# this function is responsiable for displaying the correct recipes 
# almots evert time the user changes a filiter, searches or changes pages, this function is involved

    def refresh(self) -> None:
        """Render only one page of recipes to keep the interface responsive."""
        for card in self.cards:
            card.destroy()
        self.cards = []

        favourites_only = self.selected == "♥ Favourites"
        recent_only = self.selected == "Recent"
        category = "All" if (favourites_only or recent_only) else self.selected
        if recent_only:
            self._expire_recent_recipes()
            query_text = self.query.get().strip().casefold()
            results = [recipe for recipe in self.recent_recipes
                       if not query_text or query_text in recipe.name.casefold()]
        else:
            results = self.book.search(
                self.query.get(), category,
                self.favorites.names if favourites_only else None)
        selected_area = self._selected_area_name() if hasattr(self, "area_filter") else ""
        if selected_area:
            selected_country = canonical_country_name(selected_area).casefold()
            results = [recipe for recipe in results
                       if canonical_country_name(recipe.cuisine).casefold() == selected_country
                       or any(canonical_country_name(tag).casefold() == selected_country
                              for tag in recipe.area_tags)]
        if not recent_only:
            results.sort(key=lambda recipe: recipe.name.casefold())
        self.filtered_recipes = results

        page_count = max(1, (len(results) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = min(self.page, page_count - 1)
        start_index = self.page * self.PAGE_SIZE
        visible_results = results[start_index:start_index + self.PAGE_SIZE]

        for recipe in visible_results:
            viewed_ago = ""
            if recent_only:
                opened_at = self.recent_timestamps.get(self._recent_recipe_key(recipe), 0)
                if opened_at:
                    viewed_ago = self._format_recent_age(opened_at)
            card = RecipeCard(self.grid_area.inner, recipe,
                              self.favorites.is_favorite(recipe.name),
                              self.open_recipe, self.toggle_favorite,
                              viewed_ago=viewed_ago)
            self.cards.append(card)

        self.columns = 0
        self._layout_cards(self.grid_area.canvas.winfo_width())
        if results:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.3, anchor="center")

        self.previous_button.configure(state="normal" if self.page > 0 else "disabled")
        self.next_button.configure(state="normal" if self.page + 1 < page_count else "disabled")
        if results:
            first = start_index + 1
            last = min(start_index + len(visible_results), len(results))
            self.page_text.configure(text=f"Page {self.page + 1} of {page_count}  ·  Showing {first}–{last} of {len(results)}")
        else:
            self.page_text.configure(text="No dishes to display")

        area_note = f" · {selected_area}" if selected_area else ""
        self.status.set(f"Showing {len(results)} of {len(self.book.recipes)} recipes from connected sources"
                        f"   ·   {len(self.favorites.names)} favourites · A–Z{area_note}")
        self.grid_area.scroll_to_top()

# reuns when the recipe grid changes size
# it cakkes _layout_cards() toreposition the cards.

    def _on_grid_resize(self, width: int) -> None:
        self._layout_cards(width)

    def _layout_cards(self, width: int) -> None:
        """Place cards in rows. The number of columns follows the window width."""
        columns = max(1, width // self.MIN_CARD_WIDTH)
        if columns == self.columns:
            return                                       # nothing to change
        self.columns = columns
        inner = self.grid_area.inner
        for column in range(30):                         # reset old column settings
            inner.grid_columnconfigure(column, weight=0, uniform="")
        for column in range(columns):
            inner.grid_columnconfigure(column, weight=1, uniform="cards")
        for index, card in enumerate(self.cards):
            card.grid(row=index // columns, column=index % columns,
                      sticky="nsew", padx=6, pady=6)

# this runs when someone clicks a recipe card
# first it adds the recipe to the recent list 
# it removes any previous occurrence of the same recipe so it is'nt duplicated

    def open_recipe(self, recipe: Recipe) -> None:
        """Show recipe details inside the existing app window and track recent dishes."""
        # Opening a recipe starts its 48-hour Recent period again.
        self.recent_recipes = [item for item in self.recent_recipes
                               if self._recent_recipe_key(item) != self._recent_recipe_key(recipe)
                               and item.name.casefold() != recipe.name.casefold()]
        self.recent_recipes.insert(0, recipe)
        self.recent_timestamps[self._recent_recipe_key(recipe)] = time.time()
        self._save_recent_recipes()
        self._style_chips()
        self.browse_view.pack_forget()
        if self.detail_view is not None:
            self.detail_view.destroy()
        self.detail_view = RecipeWindow(self.root, recipe, self.favorites,
                                        self.on_favorites_changed, self.show_browse)
        self.detail_view.pack(fill="both", expand=True)

# this function handles the back button 
# it destroyes the current recipe-detailes page

    def show_browse(self) -> None:
        """Return from recipe details to the browsing page without opening a window."""
        if self.detail_view is not None:
            self.detail_view.destroy()
            self.detail_view = None
        self.browse_view.pack(fill="both", expand=True)
        if self.selected == "Recent":
            self.refresh()

# calles the FavouriteStore class to add or remove a recipe it them updates the interface

    def toggle_favorite(self, recipe: Recipe) -> None:
        """Heart clicked on a card."""
        self.favorites.toggle(recipe.name)
        self.on_favorites_changed()

    def on_favorites_changed(self) -> None:
        """Favourites changed anywhere: update hearts (or rebuild if viewing favourites)."""
        if self.selected == "♥ Favourites":
            self.refresh()
        else:
            for card in self.cards:
                card.set_favorite(self.favorites.is_favorite(card.recipe.name))
            self.status.set(f"Showing {len(self.cards)} of {len(self.book.recipes)} TheMealDB dishes"
                            f"   ·   {len(self.favorites.names)} favourites · A–Z")

# mainloop() starts tinker's event loop 
# this is what keeps the applaction runnong
# it waits forevents such as:
# button clicks
# keyboard input
# wondow resizong
# mouse movement
# scrollong

    def run(self) -> None:
        """Start the app and wait for the user."""
        self.root.mainloop()


# ---------------------------------------------------------------- start the app
if __name__ == "__main__":      # only runs when you start this file directly
    RecipeApp().run()
