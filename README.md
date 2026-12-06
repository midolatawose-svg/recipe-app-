# Recipe Book

A desktop recipe-browsing application built with **Python** and
**Tkinter**. It combines online recipe search with a built-in collection
of Nigerian and other African dishes. Recipes are shown in a paginated
card layout, and users can open a recipe to view its ingredients and
cooking instructions.

## Features

-   Search recipes by dish name, ingredient, category, country or
    region.
-   Retrieve recipe information from:
    -   **TheMealDB**
    -   **Spoonacular**
    -   **API Ninjas**
-   Browse built-in Nigerian recipes and built-in dishes from 11 other
    African countries.
-   View recipe ingredients and step-by-step instructions.
-   Adjust the serving count and automatically scale ingredient
    quantities.
-   Browse food photos. Built-in recipes can try several online image
    sources if they do not already have a photo URL.
-   Open a YouTube search for a recipe.
-   Save favourite recipes between app sessions.
-   View recently opened recipes; recent entries are kept for up to 48
    hours.
-   Browse recipes using category tabs/filters and pages.
-   Keep the main application in one window when opening and closing
    recipe details.
-   Use background tasks for image downloads and other loading work to
    help keep the interface responsive.

## Technologies and libraries

  -----------------------------------------------------------------------
  Technology                          Purpose
  ----------------------------------- -----------------------------------
  Python                              Main programming language

  Tkinter / ttk                       Desktop graphical user interface

  `urllib.request`                    Sends HTTP requests and downloads
                                      images

  `json`                              Reads API responses and saves
                                      favourites/recent items

  `threading` and                     Runs selected loading tasks in the
  `ThreadPoolExecutor`                background

  `queue`                             Passes background results back to
                                      the Tkinter interface

  `dataclasses`                       Defines structured recipe and
                                      ingredient objects

  `pathlib` and `os`                  Handles file paths and
                                      configuration

  Pillow (`PIL`)                      Validates cached images and
                                      supports image handling
  -----------------------------------------------------------------------

The application uses Python's standard library for most functionality.
**Pillow is an additional dependency** used by the image-cache
validation code.

## API setup

The API key settings are near the beginning of the Python file:

``` python
API_NINJAS_API_KEY = "PASTE_YOUR_API_NINJAS_KEY_HERE"
SPOONACULAR_API_KEY = "PASTE_YOUR_SPOONACULAR_KEY_HERE"
```

1.  Obtain your own API keys from the relevant providers.
2.  Replace each placeholder with the key for that service.
3.  Save the Python file before running it.

TheMealDB is configured with its public test key in this version:

``` python
THEMEALDB_API_KEY = "1"
```

TheMealDB's public key may have access limits. A different key can be
configured if your account/provider access requires it.

**Keep API keys private.** Do not publish a copy of the program
containing your personal keys or upload it to a public repository. If a
key has been exposed, replace it through the provider.

## Installation

### 1. Install Python

Install a recent version of Python 3. Make sure Python is available from
your terminal.

### 2. Open the project folder

Open the folder containing `recipe_book_african_builtins (1)(1).py` in
VS Code or a terminal.

### 3. Install Pillow

In the VS Code terminal or PowerShell, run:

``` powershell
python -m pip install pillow
```

Using `python -m pip` is useful on Windows when the standalone `pip`
command is not recognised.

Tkinter is included with many standard Python installations. If your
Python installation does not include Tkinter, install a Python
distribution that includes the Tk GUI support.

## Running the application

Run this command from the folder containing the Python file:

``` powershell
python "recipe_book_african_builtins (1)(1).py"
```

The application starts from the final main guard:

``` python
if __name__ == "__main__":
    RecipeApp().run()
```

This creates the main `RecipeApp` object and starts Tkinter's event
loop.

## Built-in recipe collection

The code contains a built-in Nigerian recipe collection and a separate
function that creates starter entries for these 11 countries:

-   Botswana
-   Cameroon
-   Ethiopia
-   Ivory Coast
-   Niger
-   Rwanda
-   South Africa
-   Tanzania
-   Uganda
-   Zambia
-   Zimbabwe

The African built-in catalogue contains 15 named dishes for each of
those 11 countries (165 entries in total). The Nigerian collection is
defined separately.

**Important:** The built-in African entries are generated from lists of
dish names and country pantry profiles. Their ingredient lists and
preparation outlines are starter-style/generated entries, not
individually researched, verified traditional recipes. They may need
checking and adapting before being treated as authoritative recipes.

## How the code is organised

The application uses object-oriented programming (OOP), separating
recipe data and logic from the graphical interface.

### Model and data classes

  -----------------------------------------------------------------------
  Class                               Responsibility
  ----------------------------------- -----------------------------------
  `Ingredient`                        Stores an ingredient's amount, unit
                                      and name; formats and scales
                                      quantities

  `Recipe`                            Stores a dish's name, cuisine,
                                      category, ingredients, steps, image
                                      and source details

  `RecipeBook`                        Holds the recipe collection and
                                      applies search and category filters

  `FavoriteStore`                     Loads, saves and updates the user's
                                      favourites
  -----------------------------------------------------------------------

### Interface classes

  -----------------------------------------------------------------------
  Class                               Responsibility
  ----------------------------------- -----------------------------------
  `Theme`                             Stores the application's colours
                                      and fonts

  `RoundCard`                         Creates a rounded panel for other
                                      interface elements

  `DarkScrollbar`                     Provides the customised scrollbar

  `ScrollableFrame`                   Creates a frame whose contents can
                                      be scrolled

  `RecipeCard`                        Displays a recipe tile in the
                                      browsing grid

  `RecipeWindow`                      Displays the selected recipe's
                                      details inside the app

  `RecipeApp`                         Builds the main window and
                                      coordinates searching, filtering
                                      and navigation
  -----------------------------------------------------------------------

### Important helper functions

-   `meal_from_api()` converts a TheMealDB result into the app's
    `Recipe` format.
-   `spoonacular_recipe_from_api()` converts a Spoonacular result into
    the same format.
-   `api_ninjas_recipe_from_api()` converts an API Ninjas result into
    the same format.
-   `build_nigerian_recipes()` creates the built-in Nigerian recipes.
-   `build_african_builtin_recipes()` creates the built-in entries for
    the 11 African countries listed above.
-   `download_meal_image()` downloads and caches a recipe photo.
-   `resolve_builtin_image_url()` tries to find an image for a built-in
    recipe.
-   `format_amount()` formats ingredient quantities using common cooking
    fractions.

## Files created by the application

The app stores its user data and downloaded photos in the current user's
home folder:

  Path                           Purpose
  ------------------------------ ------------------------------------
  `~/.recipe_book.json`          Saved favourite recipe names
  `~/.recipe_book_recent.json`   Recently opened recipe information
  `~/.recipe_book_images/`       Cached recipe images

On Windows, `~` refers to the current user's home directory.

## Troubleshooting

### The app says an API key is missing or invalid

-   Check that you replaced the correct placeholder in the Python file.
-   Make sure there are quotation marks around the key.
-   Check that the key belongs to the correct provider and that your
    account has API access.
-   Do not add extra spaces before or after the key.

### No recipes appear from an API

-   Check your internet connection.
-   Check that the relevant API key is valid and that the provider has
    not reached its usage limit.
-   Some providers do not have results for every dish or country.
-   Built-in recipes are separate from API search results and can
    provide local catalogue entries where API coverage is limited.

### Food photos do not appear

-   Check your internet connection.
-   Some providers or image pages may not supply a suitable image for
    every recipe.
-   Install Pillow using `python -m pip install pillow`.
-   The app caches downloaded images in `~/.recipe_book_images/`. If a
    cached image is damaged, the app attempts to remove and download it
    again.

### PowerShell does not recognise `pip`

Use:

``` powershell
python -m pip install pillow
```

instead of:

``` powershell
pip install pillow
```

## Notes

-   Recipe information and photo availability depend on the external
    services used by the app.
-   API results may differ over time and may be limited by provider
    access, quotas or search coverage.
-   Built-in recipe entries are stored in the Python code; they do not
    require an API result to exist.
-   The application uses `urllib.request` for HTTP requests rather than
    the third-party `requests` package.

## Starting point for learning the code

If you are studying how the program works, a useful order is:

1.  `Ingredient` --- understand how one ingredient is stored and scaled.
2.  `Recipe` --- understand how a complete recipe is represented.
3.  `RecipeBook` --- understand how recipes are searched and filtered.
4.  The API conversion functions --- see how different API formats
    become one `Recipe` object.
5.  `FavoriteStore` --- see how favourites are saved and loaded.
6.  `RecipeCard` and `RecipeWindow` --- see how recipe information is
    displayed.
7.  `RecipeApp` --- see how the full application is connected.

------------------------------------------------------------------------
