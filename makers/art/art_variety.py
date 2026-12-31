#!/usr/bin/python3
"""Scene variety and layered text for the Night Sauna Radio art studio.

This module extends dashboard/art_sauna.py with eleven real scenes, a changing
cast (cat, white husky, brown owl, dog pack), per-scene funny lines and signs,
and a text-free plate for the seamless animation engine. All drawing is offline
with Pillow and numpy only.
"""
from __future__ import annotations

import hashlib
import math
import random
import re

import art_sauna as S

C = S.C
GRID = S.GRID

SCENE_KEYS = (
    "night_sauna", "day_lake", "sauna_inside", "last_call_bar", "cat_roof",
    "ice_fishing", "campfire", "bus_stop_snow", "aurora_sky", "sauna_stove",
    "snow_fight", "moon_canoe", "sauna_picnic", "snow_sled", "night_hot_tub",
    "ice_swim", "ice_rink", "sauna_ferry", "snow_castle", "frozen_falls",
    "sauna_tent", "moon_bike", "winter_market", "sauna_tram", "lake_swing",
    "jalka_kylpy", "pixel_paradise", "doom_punk", "comet_sauna",
)
SCENE_LABELS = {
    "night_sauna": "night sauna",
    "day_lake": "day sauna by the lake",
    "sauna_inside": "inside the sauna",
    "last_call_bar": "last call at the bar",
    "cat_roof": "cat on the roof",
    "ice_fishing": "ice fishing",
    "campfire": "campfire",
    "bus_stop_snow": "bus stop in snow",
    "aurora_sky": "aurora sky",
    "sauna_stove": "sauna stove",
    "snow_fight": "snow fight",
    "moon_canoe": "moonlight canoe on the lake",
    "sauna_picnic": "sauna picnic blanket in the sun",
    "snow_sled": "snow hill sled ride at dusk",
    "night_hot_tub": "steaming wooden hot tub at night",
    "ice_swim": "ice swimming hole at night",
    "ice_rink": "frozen lake ice rink with string lights",
    "sauna_ferry": "sauna ferry boat on the lake at night",
    "snow_castle": "snow castle in the moonlight",
    "frozen_falls": "frozen waterfall in the snow",
    "sauna_tent": "sauna tent in the snow at night",
    "moon_bike": "fatbike on a snowy trail under the moon",
    "winter_market": "winter market stalls by the sauna at night",
    "sauna_tram": "old tram sauna on snowy rails at night",
    "lake_swing": "lakeside swing under the midnight sun",
    "jalka_kylpy": "owl leg bath in the sauna with a puking moon",
    "pixel_paradise": "pixel dance floor under the disco moon",
    "doom_punk": "DOS punk PC stage under the red doom moon",
    "comet_sauna": "comet sauna riding through deep space",
}
SCENE_DAYPAL = {
    "night_sauna": "night", "day_lake": "day", "sauna_inside": "warm",
    "last_call_bar": "night", "cat_roof": "night", "ice_fishing": "dawn",
    "campfire": "night", "bus_stop_snow": "snow", "aurora_sky": "aurora",
    "sauna_stove": "warm", "snow_fight": "snowday", "moon_canoe": "night",
    "sauna_picnic": "day", "snow_sled": "snow", "night_hot_tub": "night",
    "ice_swim": "snow", "ice_rink": "snow", "sauna_ferry": "night",
    "snow_castle": "snow", "frozen_falls": "snow", "sauna_tent": "snow",
    "moon_bike": "snow", "winter_market": "night", "sauna_tram": "snow",
    "lake_swing": "day", "jalka_kylpy": "warm",     "pixel_paradise": "night",
    "doom_punk": "night",
    "comet_sauna": "space",
}

# Cover genre/title words pick distinct scenes from title + genre hash.
_GENRE_SCENES = (
    (("comet sauna", "space sauna", "cosmic sauna", "comet", "orbit", "zero g",
      "out of this world", "deep space"), "comet_sauna"),
    (("pentium punk", "doom punk", "dos punk", "pc punk", "pc speaker",
      "sound blaster", "beige computer", "crt monitor"), "doom_punk"),
    (("pixel paradise", "pixel dance", "dance floor", "banger", "disco"), "pixel_paradise"),
    (("jalka kylpy", "jalka kylby", "leg bath", "leg soak", "lauteilla"), "jalka_kylpy"),
    (("snow fight", "snowfight", "snowball", "snow fight"), "snow_fight"),
    (("ice fish", "icefish", "fishing", "fisher", "shanty", "sea shanty", "shanty"), "ice_fishing"),
    (("aurora", "northern lights", "polar", "electric", "synth", "space", "sky"), "aurora_sky"),
    (("campfire", "camp fire", "bonfire", "folk", "country", "reggae", "acoustic"), "campfire"),
    (("bus stop", "busstop", "nervous", "waiting", "blues", "hip hop", "hiphop", "rap"), "bus_stop_snow"),
    (("bar", "pub", "tavern", "jazz", "soul", "last call", "passed out", "wasted"), "last_call_bar"),
    (("high-voltage", "high voltage", "voltage", "ska-punk", "ska punk",
      "chaos", "shock", "spark"), "sauna_inside"),
    (("stove", "kiuas", "sauna stove", "metal", "heavy", "punk", "hardcore"), "sauna_stove"),
    (("inside", "indoor", "funk", "disco", "house", "dance", "party"), "sauna_inside"),
    (("cat", "kitten", "kitty", "meow", "roof", "rooftop"), "cat_roof"),
    (("lake", "beach", "dock", "pier", "latin", "salsa", "summer", "morning"), "day_lake"),
    (("western", "drift", "saddle", "cowboy"), "bus_stop_snow"),
    (("christmas", "xmas", "winter", "snow", "frost"), "snow_fight"),
)
_COVER_MOODS = ("happy", "calm", "wild", "love", "sad", "happy", "wild", "calm")

# Extra funny lines. Every scene has its own pool and they fit the scene.
_FUNNY = {
    "night_sauna": (
        "THE MOON DRINKS FOR TWO", "ONE MORE SAUNA ROUND", "HOT STEAM, COLD BEER",
        "THE CABIN IS FULL, THE BAR IS OPEN", "NO WIFI, GOOD NIGHT",
        "THE HUSKY ORDERED ANOTHER ROUND", "SAUNA FIRST, REGRETS LATER",
    ),
    "day_lake": (
        "SUN'S OUT, BUNS OUT", "DAY DRINKING BY THE LAKE", "THE DOCK IS A BAR NOW",
        "SWIM FIRST, DRINK LATER", "SUNDAY FUNDAY FOREVER", "SUNNY SIDE UP",
    ),
    "sauna_inside": (
        "TOO HOT TO LEAVE", "THE BENCH IS A THRONE", "STEAM IN, TROUBLE OUT",
        "NO SHOES, NO SHIRT, NO PROBLEM", "ONE MORE LADLE", "INDOORS IS BETTER",
    ),
    "last_call_bar": (
        "LAST CALL, FIRST REGRET", "ONE MORE AND WE WALK HOME", "THE BAR NEVER CLOSES",
        "PASSED OUT AND PROUD", "TAB IS OPEN, EYES ARE CLOSED", "CLOSING TIME IS A RUMOUR",
    ),
    "cat_roof": (
        "CATS ON THE ROOF AGAIN", "MEOW MEANS ANOTHER ROUND", "NO DOGS ALLOWED ON THE ROOF",
        "THE CAT BROKE THE ROOF", "ROOFTOP PANIC, BEER INCLUDED", "NINE LIVES, ZERO PLANS",
    ),
    "ice_fishing": (
        "THE FISH ARE DRINKING TOO", "ICE FISHING, WARM BEER", "BITE ME, I'M BUSY",
        "COLD HANDS, FULL COOLER", "THE HOLE IS THE BAR", "PATIENCE AND A PINT",
    ),
    "campfire": (
        "CAMPFIRE, EXTRA TOASTY", "SINGE YOUR TAIL, NOT YOUR BEER", "SMOKE GETS IN YOUR EYES",
        "ONE LOG, ONE ROUND", "WARM FEET, WARMER BEER", "STORY TIME BY THE FIRE",
    ),
    "bus_stop_snow": (
        "NEXT BUS: MAYBE", "THE BUS IS ALSO DRUNK", "WAITING IN THE SNOW", "BRR IS A DRINK",
        "LAST BUS, FIRST ROUND", "SNOWED IN, POURED OUT", "THE PACK MISSED THE BUS",
    ),
    "aurora_sky": (
        "THE SKY IS DRUNK TOO", "NORTHERN LIGHTS, SOUTHERN BEER", "AURORA AND ALE",
        "STARS, SNOW AND ONE MORE", "THE SKY PUT ON A SHOW", "WISH ON A HANGOVER",
    ),
    "sauna_stove": (
        "THE STOVE IS ANGRY AGAIN", "HOT STONES, COLD BEER", "DO NOT TOUCH THE STOVE",
        "STEAM ROOM STOVE, WARM HEART", "KIUAS IS COOKING", "TOO HOT TO HANDLE",
    ),
    "snow_fight": (
        "SNOWBALLS AND BEER", "THE PACK STARTED IT", "WHITE OUT, BROWN ALE",
        "DUCK, IT'S A SNOWBALL", "WINTER WAR, SUMMER SPIRITS", "SNOW FIGHT, NO RULES",
    ),
    "moon_canoe": (
        "ROW ROW ONE MORE ROUND", "THE MOON IS OUR LIGHTHOUSE", "PADDLE NOW, DRINK LATER",
        "THE LAKE IS A BAR TONIGHT", "CANOE FULL, COOLER FULL", "WATER WAY TO THE BAR",
    ),
    "sauna_picnic": (
        "SAUSAGE FIRST, SAUNA LATER", "PICNIC RULES: NO SOBER", "THE ANTS GET A ROUND TOO",
        "SUN'S OUT, BUNS OUT", "BLANKET, BOTTLE, BLISS", "NAPKIN ON, PANTS OFF",
    ),
    "snow_sled": (
        "SLED FAST, FLY SLOW", "THE HILL IS THE HIGHWAY", "NO BRAKES, MORE BEER",
        "WHEE IS A DRINK TOO", "DOWNHILL IS A LIFESTYLE", "ONE MORE RUN, ONE MORE RUM",
    ),
    "night_hot_tub": (
        "HOT TUB, COLD BEER", "STEAM UP TO THE MOON", "DO NOT BOIL THE DOG",
        "WARM WATER, WARMER BEER", "THE BUBBLES ARE FROM THE BEER", "SOAK NOW, THINK LATER",
    ),
    "ice_swim": (
        "SWIM FIRST, WARM LATER", "COLD DIP, WARM BEER", "THE HOLE IS THE BAR",
        "AVANTO AND ALE", "ONE MORE DIP", "BRAVE AND BAREFOOT",
    ),
    "ice_rink": (
        "SKATE NOW, FALL LATER", "HOLD MY BEER, WATCH THIS", "ICE IS NICE",
        "TWO SKATES, ONE BEER", "NO BRAKES ON ICE", "SLIP AND SIP",
    ),
    "sauna_ferry": (
        "FERRY FULL, COOLER FULL", "ALL ABOARD THE SAUNA", "NEXT STOP: NOWHERE",
        "DECK DRINKS, DOCK LATER", "THE BOAT IS A BAR", "SAIL SLOW, SIP FAST",
    ),
    "snow_castle": (
        "KING OF THE SNOW", "CASTLE RULES: NO SOBER", "THE KING DRINKS TOO",
        "SNOW THRONE, WARM HEART", "BUILT IT, DRINK IT", "FORT FIRST, FEET LATER",
    ),
    "frozen_falls": (
        "THE WATER IS CLOSED", "ICE ICE BABY", "FROZEN SOLID, SPIRITS HIGH",
        "DO NOT LICK THE FALLS", "COLD FALL, COLD BEER", "STAY FROSTY",
    ),
    "sauna_tent": (
        "TENT FIRST, SHOWER LATER", "INTO THE TENT", "SMOKE SAUNA CLUB",
        "NO WIFI IN THE TENT", "ZIP THE TENT, GRAB A CAN", "WARM TENT, COLD ONE",
    ),
    "moon_bike": (
        "PEDAL NOW, BEER LATER", "TWO WHEELS, ONE MOON", "FAT TIRES, BIG THIRST",
        "BIKE FAST, DRINK SLOW", "NO CHAIN, NO SHAME", "RIDE TO THE SAUNA",
    ),
    "winter_market": (
        "MARKET RULES: SNACK FIRST", "GLUG AND SHOP", "THE STALLS ARE OPEN",
        "SHOP TILL YOU DROP", "ONE MULLED BEER", "STALL CRAWL",
    ),
    "sauna_tram": (
        "NEXT STOP: SAUNA", "THE TRAM IS WARM", "RAILWAY TO RELAX",
        "TICKET TO TOASTY", "MIND THE STEAM", "LAST TRAM HOME",
    ),
    "lake_swing": (
        "SWING HIGH, SIP LOW", "MIDNIGHT SUN, NO BEDTIME", "PUSH ME, THEN POUR",
        "THE LAKE ATE MY SHOE", "SUMMER NEVER ENDS", "SWING SET, BEER WET",
    ),
    "jalka_kylpy": (
        "LEGS IN, BEER UP", "ONE LEG BATH, ONE BEER", "THE MOON ATE BAD FISH",
        "NAPPING CAT, PUKING MOON", "SOAK THE LEGS, SIP THE BEER",
        "LEGS SOAKING, BOTTLE OPEN",
    ),
    "pixel_paradise": (
        "BANGER OF THE YEAR", "HANDS UP, PIXEL PEOPLE", "THE FLOOR IS A SPEAKER",
        "ONE MORE DROP", "SCRATCH THE NIGHT", "ROCK THE SAUNA HOUSE",
    ),
    "doom_punk": (
        "C: RUN PUNK.BAT", "PC SPEAKER RIOT", "SAVE YOUR SOUL.BAK",
        "ABORT RETRY RIOT", "DOS PUNK NEVER DIES", "TURN IT UP TO 11",
        "BEEP BEEP RIOT",
    ),
    "comet_sauna": (
        "ZERO G, FULL STEAM", "THE SAUNA HAS LEFT THE PLANET", "SPACE IS COLD, STEAM IS HOT",
        "ONE SMALL STEP FOR A HUSKY", "TAXI TO THE COMET", "THE MOON HAS A RING NOW",
        "NO GRAVITY, NO PROBLEM",
    ),
}
_ALL_FUNNY = tuple(line for lines in _FUNNY.values() for line in lines)

_MOOD_WORDS = {
    "wild": ("drunk", "wasted", "hammered", "plastered", "trashed", "raging", "wild",
             "chaos", "crazy", "rave", "party", "mosh", "turbo", "insane", "booze",
             "bender", "howl", "howling", "blackout", "danger", "riot"),
    "calm": ("calm", "quiet", "peaceful", "soft", "gentle", "sober", "tea", "still",
             "rest", "serene", "cozy", "slow"),
    "love": ("love", "romantic", "heart", "sweet", "valentine", "crush"),
    "sad": ("sad", "blue", "rain", "rainy", "lonely", "cry", "melancholy", "alone"),
    "happy": ("happy", "cheers", "celebrate", "celebration", "dance", "toast",
              "alright", "joy", "fun", "smile", "bright", "music", "sing"),
}
_SLEEP_WORDS = ("last call", "lastcall", "everyone is out", "all out", "asleep",
                "sleep", "sleepy", "sleeping", "tired", "out cold", "passed out",
                "goodnight", "good night", "snore", "dream", "zzz", "hungover",
                "hangover", "morning after")
_CAT_WORDS = ("cat", "kitten", "kitty", "meow", "feline", "cat-astrophe", "catastrophe")
_PACK_WORDS = ("pack", "puppies", "puppy", "pups", "dogs", "dog", "litter", "bunch")
_OWL_WORDS = ("owl", "owls", "hoot", "hoots")
_HUSKY_WORDS = ("husky", "mascot", "wolf", "doggo")
_DAY_WORDS = ("day", "daytime", "sunny", "sun", "sunrise", "sunlight", "morning",
              "daylight", "noon", "afternoon")


def _has(low: str, words) -> bool:
    return any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) for w in words)


def _hash(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:12], 16)


def _scene_words_key(title: str, prompt: str) -> str:
    return " ".join(f"{title} {prompt}".lower().split())


def _pick_scene(low: str, title: str, prompt: str, rng: random.Random,
                cover: bool, sleep: bool, cat: bool, day_word: bool) -> str:
    key_text = _scene_words_key(title, prompt)
    if cover:
        for words, scene in _GENRE_SCENES:
            if any(_has(key_text, (w,)) for w in words):
                return scene
        h = _hash(key_text + "|scene")
        return SCENE_KEYS[h % len(SCENE_KEYS)]
    # Strong explicit scene words in a normal prompt.
    rules = (
        ("comet_sauna", ("comet sauna", "comet", "space sauna", "cosmic sauna", "orbit",
                         "zero-g", "zero g", "out of this world", "galaxy", "space storm",
                         "ringed planet", "deep space")),
        ("doom_punk", ("pentium punk", "doom punk", "dos punk", "pc punk",
                       "pc speaker", "sound blaster", "crt monitor", "beige computer")),
        ("pixel_paradise", ("pixel paradise", "pixel dance", "dance floor", "disco",
                            "banger", "turntable", "dj booth")),
        ("jalka_kylpy", ("jalka kylpy", "jalka kylby", "leg bath", "leg soak",
                         "legs in bucket", "lauteilla", "puking moon")),
        ("ice_swim", ("ice swim", "ice-swim", "avanto", "ice hole swim", "winter swim", "ice dip")),
        ("ice_rink", ("ice rink", "ice skating", "skating", "skate", "skates")),
        ("sauna_ferry", ("ferry", "sauna boat", "sauna ferry", "boat deck", "steamboat")),
        ("snow_castle", ("snow castle", "snowcastle", "snow fort", "snow throne")),
        ("frozen_falls", ("frozen falls", "frozen waterfall", "ice fall", "frozen river")),
        ("sauna_tent", ("sauna tent", "laavu", "tent", "smoke sauna")),
        ("moon_bike", ("fatbike", "fat bike", "bicycle", "bike ride", "snow bike")),
        ("winter_market", ("winter market", "market", "christmas market", "stall", "stalls")),
        ("sauna_tram", ("tram", "streetcar", "sauna tram", "rails")),
        ("lake_swing", ("lake swing", "swing", "midnight sun", "summer night")),
        ("snow_fight", ("snow fight", "snowball fight", "snowball", "snowballs")),
        ("moon_canoe", ("canoe", "rowboat", "row boat", "kayak", "paddl", "oar")),
        ("sauna_picnic", ("picnic", "blanket", "sausage", "sausages", "barbecue", "grill")),
        ("snow_sled", ("sled", "sleigh", "toboggan", "sledding")),
        ("night_hot_tub", ("hot tub", "hottub", "hot-tub", "palju", "jacuzzi", "wooden tub")),
        ("ice_fishing", ("ice fishing", "ice-fish", "icefish", "fishing", "ice hole",
                         "frozen lake", "fisherman")),
        ("campfire", ("campfire", "camp fire", "bonfire", "fire pit")),
        ("bus_stop_snow", ("bus stop", "bus-stop", "bus stop in snow", "waiting for the bus")),
        ("aurora_sky", ("aurora", "northern lights", "polar night", "meteor shower")),
        ("sauna_stove", ("sauna stove", "kiuas", "hot stones", "stove")),
        ("sauna_inside", ("inside the sauna", "inside sauna", "sauna inside", "sauna room",
                          "inside", "indoor", "indoors", "steam room")),
        ("last_call_bar", ("last call", "bar", "pub", "tavern", "bartender", "closing time",
                           "passed out")),
        ("cat_roof", ("cat on the roof", "roof", "rooftop")),
        ("day_lake", ("lake", "beach", "dock", "pier", "swim", "swimming")),
    )
    for scene, words in rules:
        if any(w in low for w in words):
            return scene
    if cat:
        return "cat_roof"
    if sleep:
        return "last_call_bar"
    if day_word:
        return "day_lake"
    return "night_sauna"


def _pick_cover_mood_level(key_text: str, rng: random.Random) -> tuple[str, int, str]:
    h = _hash(key_text + "|mood")
    mood = _COVER_MOODS[h % len(_COVER_MOODS)]
    level = 1 + ((h >> 9) % 3)
    if mood == "wild":
        level = 3
    elif mood == "calm":
        level = 1
    faces = S._FACES
    face = faces.get((mood, level)) or "smug"
    if mood == "calm" and (h >> 13) % 2:
        face = rng.choice(("smug", "happy"))
    return mood, level, face


def _pick_cast(low: str, scene_key: str, seed: int, rng: random.Random) -> list[str]:
    explicit = []
    if _has(low, _HUSKY_WORDS):
        explicit.append("husky")
    if _has(low, _OWL_WORDS):
        explicit.append("owl")
    if _has(low, _PACK_WORDS):
        explicit.append("puppies")
    if _has(low, _CAT_WORDS):
        explicit.append("cat")
    if explicit:
        if scene_key == "cat_roof" and "cat" not in explicit:
            explicit.insert(0, "cat")
        return explicit[:2]
    # Most scenes use a small cast of 1-2 animal friends, never always the full pack.
    defaults = {
        "night_sauna": (("husky", "owl"), ("husky",), ("cat", "owl"), ("husky", "puppies"), ("owl",)),
        "day_lake": (("husky", "owl"), ("cat", "owl"), ("husky",), ("owl",)),
        "sauna_inside": (("husky", "cat"), ("owl", "puppies"), ("husky", "owl")),
        "last_call_bar": (("husky", "owl"), ("puppies", "owl"), ("cat", "owl"), ("puppies",)),
        "cat_roof": (("cat",), ("cat", "owl"), ("cat", "puppies")),
        "ice_fishing": (("owl", "husky"), ("owl", "cat"), ("husky", "puppies"), ("owl",)),
        "campfire": (("husky", "owl"), ("cat", "owl"), ("owl",), ("cat", "husky")),
        "bus_stop_snow": (("husky", "puppies"), ("puppies",), ("cat", "owl"), ("cat",)),
        "aurora_sky": (("owl",), ("husky", "owl"), ("cat", "owl"), ("husky",)),
        "sauna_stove": (("puppies", "cat"), ("owl",), ("husky", "owl"), ("puppies",)),
        "snow_fight": (("puppies", "husky"), ("puppies", "cat"), ("owl", "puppies"), ("husky", "owl")),
        "moon_canoe": (("husky", "owl"), ("cat", "owl"), ("husky", "cat")),
        "sauna_picnic": (("husky", "cat"), ("owl", "cat"), ("husky", "owl")),
        "snow_sled": (("puppies", "husky"), ("puppies", "cat"), ("husky", "owl")),
        "night_hot_tub": (("husky", "cat"), ("puppies", "owl"), ("husky", "owl")),
        "ice_swim": (("husky", "owl"), ("cat", "owl"), ("husky",)),
        "ice_rink": (("puppies", "husky"), ("cat", "owl"), ("husky", "cat")),
        "sauna_ferry": (("husky", "owl"), ("cat", "owl"), ("puppies", "cat")),
        "snow_castle": (("puppies", "cat"), ("husky", "puppies"), ("owl", "cat")),
        "frozen_falls": (("owl", "husky"), ("puppies", "owl"), ("cat", "husky")),
        "sauna_tent": (("husky", "cat"), ("puppies", "owl"), ("husky", "owl")),
        "moon_bike": (("husky", "owl"), ("cat", "puppies"), ("husky", "puppies")),
        "winter_market": (("cat", "owl"), ("husky", "cat"), ("puppies", "owl")),
        "sauna_tram": (("husky", "owl"), ("cat", "puppies"), ("puppies", "husky")),
        "lake_swing": (("husky", "cat"), ("owl", "puppies"), ("husky", "owl")),
        "jalka_kylpy": (("owl", "cat"),),
        "pixel_paradise": (("husky", "owl"), ("puppies", "cat"), ("cat", "owl")),
        "doom_punk": (("husky", "owl"), ("husky", "puppies"), ("owl", "cat")),
        "comet_sauna": (("husky", "owl"), ("puppies", "cat"), ("husky", "cat")),
    }
    choices = defaults.get(scene_key) or (("husky", "owl"),)
    return list(choices[(seed + rng.randrange(997)) % len(choices)])


def _funny_from_prompt(prompt: str) -> str:
    raw = " ".join(str(prompt or "").split())
    # Quoted funny line: keep commas and colons inside the quotes.
    m = re.search(r'(?:funny(?:\s+line)?|line|caption|sign)\s*[:=]\s*(["\'])(.+?)\1', raw, re.I)
    if m:
        text = " ".join(m.group(2).split()).strip(" .!?\"'")
        if 3 <= len(text) <= 42:
            return text.upper()
    m = re.search(r'(?:funny(?:\s+line)?|line|caption|sign)\s*[:=]\s*[^"\'|;,]{4,48}', raw, re.I)
    if m:
        text = m.group(0).split(":", 1)[-1].split("=", 1)[-1]
        text = " ".join(text.split()).strip(" .!?\"'")
        if 3 <= len(text) <= 42:
            return text.upper()
    m = re.search(r'"([^"]{4,42})"', raw)
    if m:
        return " ".join(m.group(1).split()).strip(" .!?").upper()
    return ""


def _sign_specs(scene_key: str, rng: random.Random) -> list[dict]:
    specs = {
        "night_sauna": [{"text": "SAUNA", "x": 150.0, "y": 86.0, "cell": 1, "style": "wood"}],
        "day_lake": [{"text": "LAKE SAUNA", "x": 150.0, "y": 116.0, "cell": 1, "style": "wood"}],
        "sauna_inside": [{"text": "SAUNA", "x": 150.0, "y": 86.0, "cell": 2, "style": "wood"}],
        "last_call_bar": [{"text": "LAST CALL", "x": 118.0, "y": 66.0, "cell": 2, "style": "neon"}],
        "cat_roof": [{"text": "NO CATS", "x": 236.0, "y": 158.0, "cell": 1, "style": "wood"}],
        "ice_fishing": [{"text": "ICE FISHING", "x": 150.0, "y": 152.0, "cell": 1, "style": "board"}],
        "campfire": [{"text": "CAMP", "x": 42.0, "y": 146.0, "cell": 1, "style": "wood"}],
        "bus_stop_snow": [{"text": "BUS 24", "x": 72.0, "y": 142.0, "cell": 1, "style": "board"}],
        "aurora_sky": [{"text": "AURORA", "x": 108.0, "y": 144.0, "cell": 1, "style": "board"}],
        "sauna_stove": [{"text": "HOT", "x": 150.0, "y": 86.0, "cell": 2, "style": "neon"}],
        "snow_fight": [{"text": "TEAM SNOW", "x": 150.0, "y": 142.0, "cell": 1, "style": "board"}],
        "moon_canoe": [{"text": "MOON LAKE", "x": 58.0, "y": 184.0, "cell": 1, "style": "wood"}],
        "sauna_picnic": [{"text": "PICNIC", "x": 244.0, "y": 178.0, "cell": 1, "style": "board"}],
        "snow_sled": [{"text": "SLED HILL", "x": 150.0, "y": 176.0, "cell": 1, "style": "wood"}],
        "night_hot_tub": [{"text": "HOT TUB", "x": 150.0, "y": 152.0, "cell": 1, "style": "neon"}],
        "ice_swim": [{"text": "AVANTO", "x": 150.0, "y": 156.0, "cell": 1, "style": "board"}],
        "ice_rink": [{"text": "ICE RINK", "x": 150.0, "y": 92.0, "cell": 1, "style": "neon"}],
        "sauna_ferry": [{"text": "FERRY", "x": 150.0, "y": 84.0, "cell": 2, "style": "wood"}],
        "snow_castle": [{"text": "SNOW CASTLE", "x": 150.0, "y": 182.0, "cell": 1, "style": "board"}],
        "frozen_falls": [{"text": "FROZEN FALLS", "x": 150.0, "y": 149.0, "cell": 1, "style": "board"}],
        "sauna_tent": [{"text": "SAUNA TENT", "x": 150.0, "y": 166.0, "cell": 1, "style": "wood"}],
        "moon_bike": [{"text": "TRAIL 1", "x": 150.0, "y": 150.0, "cell": 1, "style": "board"}],
        "winter_market": [{"text": "MARKET", "x": 150.0, "y": 80.0, "cell": 2, "style": "neon"}],
        "sauna_tram": [{"text": "TRAM 3", "x": 214.0, "y": 112.0, "cell": 2, "style": "wood"}],
        "lake_swing": [{"text": "LAKE SWING", "x": 150.0, "y": 166.0, "cell": 1, "style": "wood"}],
        "jalka_kylpy": [{"text": "LAUTEET", "x": 84.0, "y": 181.0, "cell": 1, "style": "wood"},
                        {"text": "KIUAS", "x": 118.0, "y": 211.0, "cell": 1, "style": "wood"}],
        "pixel_paradise": [{"text": "PIXEL PARADISE", "x": 150.0, "y": 126.0, "cell": 1, "style": "neon"}],
        "doom_punk": [{"text": "DOS PUNK", "x": 226.0, "y": 102.0, "cell": 1, "style": "neon"}],
        "comet_sauna": [{"text": "COMET SAUNA", "x": 150.0, "y": 104.0, "cell": 1, "style": "neon"}],
    }
    return [dict(item) for item in specs.get(scene_key, [])]


def _bubble_specs(scene_key: str, cast: list[str], low: str, level: int,
                  sleep: bool, rng: random.Random) -> list[dict]:
    bubbles: list[dict] = []
    if scene_key == "pixel_paradise":
        return [
            {"text": "HANDS UP!", "x": 66.0, "y": 196.0, "tx": 80.0, "ty": 226.0},
            {"text": "DROP IT!", "x": 210.0, "y": 110.0, "tx": 176.0, "ty": 144.0},
            {"text": "SCRATCH!", "x": 58.0, "y": 150.0, "tx": 142.0, "ty": 166.0},
            {"text": "WHEE!", "x": 236.0, "y": 208.0, "tx": 214.0, "ty": 236.0},
        ]
    if scene_key == "doom_punk":
        return [
            {"text": "POGO!", "x": 70.0, "y": 208.0, "tx": 80.0, "ty": 226.0},
            {"text": "RIOT!", "x": 232.0, "y": 156.0, "tx": 214.0, "ty": 182.0},
            {"text": "BEEP!", "x": 150.0, "y": 92.0, "tx": 146.0, "ty": 110.0},
        ]
    if scene_key == "comet_sauna":
        return [
            {"text": "ZERO-G!", "x": 70.0, "y": 190.0, "tx": 92.0, "ty": 214.0},
            {"text": "WHEE!", "x": 210.0, "y": 214.0, "tx": 214.0, "ty": 244.0},
            {"text": "HOOT!", "x": 276.0, "y": 226.0, "tx": 272.0, "ty": 240.0},
            {"text": "MEOW!", "x": 96.0, "y": 82.0, "tx": 60.0, "ty": 116.0},
        ]
    if scene_key == "jalka_kylpy":
        return [
            {"text": "GLUG!", "x": 253.0, "y": 186.0, "tx": 236.0, "ty": 208.0},
            {"text": "BLECH!", "x": 168.0, "y": 108.0, "tx": 214.0, "ty": 82.0},
            {"text": "ZZZ...", "x": 132.0, "y": 124.0, "tx": 112.0, "ty": 146.0},
            {"text": "HIC!", "x": 154.0, "y": 158.0, "tx": 176.0, "ty": 184.0},
        ]
    if sleep:
        bubbles.append({"text": "ZZZ...", "x": 236.0, "y": 196.0, "tx": 226.0, "ty": 226.0})
        bubbles.append({"text": "ZZZ", "x": 112.0, "y": 184.0, "tx": 118.0, "ty": 214.0})
        return bubbles
    if "cat" in cast:
        bubbles.append({"text": "MEOW!", "x": 150.0, "y": 112.0, "tx": 154.0, "ty": 156.0})
    if "owl" in cast:
        bubbles.append({"text": "HOOT!", "x": 110.0, "y": 122.0, "tx": 114.0, "ty": 162.0})
    if level >= 2:
        bubbles.append({"text": "BURP!" if level >= 3 else "HIC!", "x": 216.0, "y": 108.0,
                        "tx": 205.0, "ty": 150.0})
    if level >= 1 and "husky" in cast:
        bubbles.append({"text": "HIC!", "x": 178.0, "y": 128.0, "tx": 190.0, "ty": 170.0})
    scene_line = {
        "ice_fishing": "BITE!", "bus_stop_snow": "BRR!", "snow_fight": "SPLAT!",
        "campfire": "TOASTY!", "aurora_sky": "WOW!", "sauna_stove": "HOT!",
        "day_lake": "SPLASH!", "sauna_inside": "STEAM!", "last_call_bar": "ONE MORE!",
        "cat_roof": "OOPS!", "night_sauna": "CHEERS!", "moon_canoe": "SPLASH!",
        "sauna_picnic": "NOM!", "snow_sled": "WHEE!", "night_hot_tub": "SIZZLE!",
        "ice_swim": "BRR!", "ice_rink": "WHOA!", "sauna_ferry": "AHOY!",
        "snow_castle": "ROAR!", "frozen_falls": "CRACK!", "sauna_tent": "WARM!",
        "moon_bike": "RING!", "winter_market": "SALE!", "sauna_tram": "DING!",
        "lake_swing": "WHEE!",
    }.get(scene_key, "CHEERS!")
    if len(bubbles) < 2:
        bubbles.append({"text": scene_line, "x": 222.0, "y": 104.0,
                        "tx": 210.0, "ty": 150.0})
    if scene_key == "campfire":
        bubbles.append({"text": "TOASTY!", "x": 92.0, "y": 190.0, "tx": 110.0, "ty": 220.0})
    if scene_key == "snow_fight":
        bubbles.append({"text": "SPLAT!", "x": 226.0, "y": 186.0, "tx": 208.0, "ty": 218.0})
    if scene_key == "bus_stop_snow":
        bubbles.append({"text": "BRR!", "x": 124.0, "y": 176.0, "tx": 132.0, "ty": 212.0})
    if scene_key == "ice_fishing":
        bubbles.append({"text": "BITE!", "x": 162.0, "y": 206.0, "tx": 158.0, "ty": 238.0})
    if rng.random() < 0.4:
        bubbles.append({"text": "HIC!", "x": 252.0, "y": 150.0, "tx": 240.0, "ty": 194.0})
    # keep at most 4; the owner and the final place are set in place_bubbles()
    return bubbles[:4]


# Which animal friend says which bubble. The first kind present in the picture wins.
_DEFAULT_SPEAKER = ("husky", "owl", "cat", "puppies")
_SPEAKER_PREF = {
    "MEOW!": ("cat",), "ZZZ...": ("cat", "husky", "owl"), "ZZZ": ("cat", "husky", "owl"),
    "HOOT!": ("owl",), "GLUG!": ("owl", "husky"), "BLECH!": ("owl", "husky"),
    "SCRATCH!": ("owl", "cat", "husky"),
    "POGO!": ("husky", "puppies", "cat"), "RIOT!": ("husky", "owl", "puppies", "cat"),
    "BEEP!": ("owl", "cat"),
    "ZERO-G!": ("husky", "puppies", "cat"), "TOASTY!": ("owl", "cat", "husky"),
    "HANDS UP!": ("husky", "puppies", "cat"), "DROP IT!": ("husky", "puppies", "cat"),
    "WHEE!": ("puppies", "husky"), "SPLAT!": ("puppies", "husky"),
    "BITE!": ("husky", "puppies"),
    "BURP!": ("husky", "puppies", "owl", "cat"), "HIC!": ("husky", "puppies", "owl", "cat"),
}
_OWN_ONLY = ("MEOW!", "HOOT!")


def _bubble_box(text: str, x: float, y: float) -> tuple[float, float, float, float]:
    """Box of one bubble on the 300 grid (same size as art_sauna.draw_bubble)."""
    w = float(S._text_w(str(text).upper(), 1, 1)) + 8.0
    h = 14.0
    return (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)


def _rects_overlap(a, b, margin: float = 3.0) -> bool:
    return not (a[2] + margin < b[0] or b[2] + margin < a[0]
                or a[3] + margin < b[1] or b[3] + margin < a[1])


def place_bubbles(plan: dict, anchors: dict) -> list[dict]:
    """Give every bubble an animal owner and put it right next to that speaker.

    Bubbles whose animal is not in the picture are dropped. The tail target
    (tx, ty) sits on the top of the speaker sprite so the bubble points at it.
    """
    cast = list(plan.get("cast") or [])
    chars = [c for c in (anchors.get("characters") or [])
             if c.get("kind") in cast and c.get("box")]
    by_kind: dict = {}
    for c in chars:
        by_kind.setdefault(c["kind"], c)
    face = anchors.get("face") or {"cx": 248.0, "cy": 74.0, "r": 21.0}
    fr = float(face.get("r") or 21.0) + 30.0
    placed: list[dict] = []
    out: list[dict] = []
    for spec in plan.get("bubbles") or []:
        bubble = dict(spec)
        text = str(bubble.get("text") or "").upper()
        prefs = _SPEAKER_PREF.get(text, _DEFAULT_SPEAKER)
        owner = next((by_kind[k] for k in prefs if k in by_kind), None)
        if owner is None and text not in _OWN_ONLY:
            owner = next((by_kind[k] for k in _DEFAULT_SPEAKER if k in by_kind), None)
        if owner is None:
            continue  # no animal friend in the picture can say it
        x0, y0, x1, y1 = [float(v) for v in owner["box"]]
        cx0 = (x0 + x1) / 2.0
        bw = float(S._text_w(text, 1, 1)) + 8.0
        cands: list[tuple[float, float]] = []
        for dy in (12.0, 18.0, 24.0, 34.0):
            for dx in (0.0, -22.0, 22.0, -40.0, 40.0):
                cands.append((cx0 + dx, y0 - dy))
        for dx, dy in ((x1 + 26.0, (y0 + y1) / 2.0), (x0 - 26.0, (y0 + y1) / 2.0)):
            cands.append((dx, dy))
        chosen = None
        for relax in (False, True):
            for (cx, cy) in cands:
                cx = max(bw / 2.0 + 4.0, min(296.0 - bw / 2.0, cx))
                cy = max(54.0, min(250.0, cy))
                rect = _bubble_box(text, cx, cy)
                if rect[0] < 3.0 or rect[2] > 297.0 or rect[1] < 50.0 or rect[3] > 252.0:
                    continue
                if any(_rects_overlap(rect, _bubble_box(o["text"], o["x"], o["y"])) for o in placed):
                    continue
                if not relax:
                    if ((cx - face["cx"]) ** 2 + (cy - face["cy"]) ** 2) < fr * fr:
                        continue
                    if any(_rects_overlap(rect, [float(v) for v in c["box"]], 1.0)
                           for c in chars if c is not owner):
                        continue
                chosen = (cx, cy)
                break
            if chosen:
                break
        if chosen is None:
            chosen = (max(bw / 2.0 + 4.0, min(296.0 - bw / 2.0, cx0)), max(54.0, y0 - 12.0))
        cx, cy = chosen
        bubble["x"], bubble["y"] = round(cx, 1), round(cy, 1)
        bubble["tx"] = round(max(x0 + 4.0, min(x1 - 4.0, cx)), 1)
        bubble["ty"] = round(y0 + 4.0, 1)
        bubble["owner"] = owner["kind"]
        placed.append(bubble)
        out.append(bubble)
    plan["bubbles"] = out
    return out


def bubble_owner_check(plan: dict, anchors: dict) -> dict:
    """Check every bubble has an animal owner in the picture and sits next to it."""
    cast = list(plan.get("cast") or [])
    boxes: dict = {}
    for c in anchors.get("characters") or []:
        boxes.setdefault(c.get("kind"), []).append([float(v) for v in c.get("box")])
    bubbles = plan.get("bubbles") or []
    issues: list[str] = []
    for i, b in enumerate(bubbles):
        text = str(b.get("text") or "")
        owner = b.get("owner")
        if not owner or owner not in cast or owner not in boxes:
            issues.append(f"bubble {i+1} '{text}' has no animal owner in the picture")
            continue
        cx, cy = float(b.get("x", 0)), float(b.get("y", 0))
        tx, ty = float(b.get("tx", cx)), float(b.get("ty", cy))
        near_tail = any(bx0 - 2.0 <= tx <= bx1 + 2.0 and by0 - 2.0 <= ty <= by1 + 8.0
                        for (bx0, by0, bx1, by1) in boxes[owner])
        if not near_tail:
            issues.append(f"bubble {i+1} '{text}' does not point at the {owner}")
            continue
        dx = min(max(bx0 - cx, 0.0, cx - bx1) for (bx0, by0, bx1, by1) in boxes[owner])
        dy = min(max(by0 - cy, 0.0, cy - by1) for (bx0, by0, bx1, by1) in boxes[owner])
        if (dx * dx + dy * dy) ** 0.5 > 75.0:
            issues.append(f"bubble {i+1} '{text}' is not next to the {owner}")
    return {"ok": not issues, "count": len(bubbles), "issues": issues,
            "owners": [b.get("owner") for b in bubbles]}


def extend_plan(base: dict, prompt: str, title: str, seed: int, cover: bool) -> dict:
    """Add scene, cast, funny line, signs and bubble plan to the base plan."""
    low = base.get("low") or " ".join(str(prompt or "").lower().split())
    rng = random.Random(int(seed) * 131 + 17)
    sleep = bool(base.get("sleep"))
    cat = bool(base.get("cat"))
    day_word = _has(low, _DAY_WORDS)
    key_text = _scene_words_key(title, prompt)
    scene_key = _pick_scene(low, title, prompt, rng, cover, sleep, cat, day_word)
    lib = SCENE_DAYPAL.get(scene_key, "night")
    day = lib == "day" or (scene_key in ("ice_fishing", "snow_fight") and base.get("day"))
    if cover:
        mood, level, face = _pick_cover_mood_level(key_text, rng)
        if scene_key in ("day_lake", "snow_fight", "ice_fishing", "bus_stop_snow"):
            day = True
        if mood == "wild":
            pass
    else:
        mood = base.get("mood") or "happy"
        level = int(base.get("level") or 2)
        face = base.get("face") or S._FACES.get((mood, level)) or "smug"
        if scene_key in ("day_lake", "snow_fight"):
            day = True
        if scene_key == "ice_fishing":
            day = True
        if scene_key == "bus_stop_snow":
            day = day_word
        if scene_key in ("night_sauna", "cat_roof", "campfire", "aurora_sky", "last_call_bar"):
            day = False
    if scene_key == "ice_fishing":
        day = True
    if scene_key == "sauna_stove":
        day = False
    if scene_key == "snow_fight":
        day = True
    if scene_key == "day_lake":
        day = True
    if scene_key == "aurora_sky":
        day = False
    if scene_key == "last_call_bar":
        day = False
    if scene_key == "cat_roof":
        day = False
    if scene_key == "moon_canoe":
        day = False
    if scene_key == "sauna_picnic":
        day = True
    if scene_key == "snow_sled":
        day = False
    if scene_key == "night_hot_tub":
        day = False
    if scene_key in ("ice_swim", "ice_rink", "sauna_ferry", "snow_castle", "frozen_falls",
                     "sauna_tent", "moon_bike", "winter_market", "sauna_tram", "jalka_kylpy",
                     "pixel_paradise", "doom_punk", "comet_sauna"):
        day = False
    if scene_key == "lake_swing":
        day = True
    if cover and scene_key in ("day_lake", "snow_fight", "ice_fishing", "bus_stop_snow"):
        day = True
    cast = _pick_cast(low, scene_key, seed, rng)
    if sleep:
        if not cast:
            cast = ["husky", "owl"]
    pack = 2 + (1 if level >= 2 else 0) + (1 if level >= 3 else 0)
    if _has(low, _PACK_WORDS):
        pack += 1
    if "pack" in low or "litter" in low:
        pack += 1
    pack = max(2, min(6, pack))
    # Funny line: explicit in prompt, then scene pool, then hash.
    funny = _funny_from_prompt(prompt) or _funny_from_prompt(title)
    pool = _FUNNY.get(scene_key) or _ALL_FUNNY
    if not funny:
        funny = pool[(_hash(key_text + "|funny") + int(seed)) % len(pool)]
    if cover:
        # The bottom band keeps the song title; the funny line sits above it.
        caption = title
        caption_key = "cover"
    else:
        if scene_key in ("night_sauna", "day_lake") and base.get("caption"):
            caption = base["caption"]
        else:
            caption = funny
            if caption not in S._CAPTIONS.get(mood, []):
                S._CAPTIONS.setdefault(mood, []).append(caption)
        caption_key = mood if mood in S._CAPTIONS else "happy"
    signs = _sign_specs(scene_key, rng)
    bubbles = _bubble_specs(scene_key, cast, low, level, sleep, rng)
    out = dict(base)
    out.update({
        "scene_key": scene_key, "scene_name": SCENE_LABELS.get(scene_key, scene_key),
        "scene_lib": lib, "day": bool(day), "mood": mood, "level": int(level),
        "face": face, "cast": cast, "funny": funny, "caption": caption,
        "caption_key": caption_key, "signs": signs, "bubbles": bubbles,
        "pack": pack if "puppies" in cast or scene_key == "night_sauna" else max(1, min(pack, 3)),
        "recipe": "scene2:" + scene_key,
    })
    return out


# ---------------------------------------------------------------------------
# Palette helpers
# ---------------------------------------------------------------------------

def _mix(a, b, t: float):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def palette_for(scene_key: str, day: bool) -> dict:
    lib = SCENE_DAYPAL.get(scene_key, "night")
    base = S.PALETTES["day" if day else "night"]
    pal = dict(base)
    if lib in ("day", "dawn", "snow", "snowday"):
        pal = dict(S.PALETTES["day"])
        if lib == "dawn":
            pal["sky"] = [(24, 34, 72), (72, 68, 118), (206, 130, 128), (248, 190, 140)]
            pal["moon"] = (255, 214, 150)
        elif lib == "snowday":
            # Dusk snow: still bright enough for a day snow fight, dark enough
            # to sit in the Night Sauna Radio palette like the original covers.
            pal["sky"] = [(16, 28, 62), (38, 58, 102), (84, 114, 160), (160, 180, 210)]
            pal["ground"] = [(204, 216, 236), (178, 194, 222), (146, 166, 200)]
            pal["grass_hi"] = (232, 240, 252)
            pal["grass_dark"] = (116, 136, 170)
            pal["pine_far"] = (84, 106, 144)
            pal["pine_mid"] = (44, 66, 102)
            pal["pine_near"] = (22, 38, 66)
            pal["moon"] = (255, 232, 160)
        elif lib == "snow":
            pal["sky"] = [(34, 58, 106), (74, 108, 158), (150, 186, 218), (226, 234, 242)]
            pal["ground"] = [(238, 242, 250), (220, 228, 242), (196, 208, 228)]
            pal["grass_hi"] = (250, 252, 255)
            pal["grass_dark"] = (168, 184, 208)
            pal["pine_far"] = (112, 136, 168)
            pal["pine_mid"] = (58, 86, 112)
            pal["pine_near"] = (32, 54, 76)
            pal["moon"] = (255, 232, 160)
        if lib == "snow":
            pal["sky"] = [(12, 20, 46), (24, 40, 82), (58, 78, 128), (132, 148, 190)]
            pal["ground"] = [(198, 212, 232), (176, 192, 216), (144, 162, 192)]
            pal["grass_hi"] = (236, 242, 252)
            pal["grass_dark"] = (108, 124, 156)
            pal["pine_far"] = (70, 88, 128)
            pal["pine_mid"] = (38, 54, 82)
            pal["pine_near"] = (20, 32, 54)
    elif lib == "aurora":
        pal = dict(S.PALETTES["night"])
        pal["sky"] = [(4, 8, 24), (8, 20, 46), (14, 40, 62), (32, 58, 84)]
        pal["ground"] = [(210, 220, 236), (180, 194, 218), (144, 160, 190)]
        pal["grass_hi"] = (240, 246, 252)
        pal["pine_far"] = (36, 54, 86)
        pal["pine_mid"] = (20, 34, 56)
        pal["pine_near"] = (10, 20, 36)
    elif lib == "warm":
        pal = dict(S.PALETTES["night"])
        pal["sky"] = [(30, 18, 24), (64, 34, 30), (110, 58, 36), (170, 96, 48)]
        pal["ground"] = [(42, 30, 28), (32, 22, 22), (22, 16, 18)]
    elif lib == "space":
        pal = dict(S.PALETTES["night"])
        pal["sky"] = [(4, 4, 18), (12, 8, 40), (26, 14, 62), (50, 22, 88)]
        pal["haze"] = (96, 70, 140)
        pal["ground"] = [(212, 228, 244), (176, 200, 228), (118, 144, 190)]
        pal["grass_hi"] = (240, 246, 252)
        pal["grass_dark"] = (120, 146, 190)
        pal["pine_far"] = (70, 66, 126)
        pal["pine_mid"] = (40, 46, 88)
        pal["pine_near"] = (22, 26, 54)
        pal["pine_hi"] = (88, 96, 150)
        pal["stars"] = [(246, 240, 255), (176, 214, 255), (255, 220, 170),
                        (204, 176, 255), (130, 196, 236)]
        pal["cloud"] = (44, 34, 86)
        pal["cloud_hi"] = (78, 64, 128)
    return pal


def _orb(G, pal: dict, cx: float, cy: float, r: float, face: str, is_day: bool) -> None:
    """Draw the smiling sun or the drinking moon with a clean face."""
    # dithered glow halo behind the orb, as on the original covers
    S._dither_ring(G, cx, cy, r + 1, r + 12, pal["moon_glow2"], step=2.4,
                   density=0.75, rng=random.Random(int(cx * 7 + cy * 13)))
    S._dither_ring(G, cx, cy, r + 0.5, r + 6, pal["moon_glow"], step=1.8,
                   density=0.85, rng=random.Random(int(cx * 3 + cy * 5)))
    if is_day:
        for i in range(16):
            ang = i * math.pi / 8 + 0.12
            long_ray = i % 2 == 0
            r0 = r + 3
            r1 = r + (12 if long_ray else 7.5)
            x0, y0 = cx + math.cos(ang) * r0, cy + math.sin(ang) * r0
            x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
            G.line([(x0, y0), (x1, y1)], pal["moon_shade"] if long_ray else pal["moon_deep"],
                   width=3.2 if long_ray else 2.4)
            if long_ray:
                G.line([(x0, y0 - 0.6), (x1, y1 - 0.6)], pal["moon"], width=1.4)
        G.disc(cx, cy, r, pal["moon_shade"])
        G.disc(cx - 0.8, cy - 0.8, r - 1.0, pal["moon"])
        G.ellipse(cx - r + 5, cy - r + 4, cx + r - 8, cy + r - 10, pal["moon_light"])
        S._face(G, pal, cx, cy + 0.5, r, face)
    else:
        G.disc(cx, cy, r, pal["moon_shade"])
        G.disc(cx - 0.8, cy - 0.8, r - 1.0, pal["moon"])
        G.ellipse(cx - r + 5, cy - r + 4, cx + r - 8, cy + r - 10, pal["moon_light"])
        for ox, oy, cr in ((-10, 2, 2.6), (-4, -12, 2.2), (7, 9, 3.0), (10, -6, 2.0),
                           (-12, -7, 1.8), (2, 14, 1.7), (13, 3, 1.6)):
            G.disc(cx + ox * r / 21.0, cy + oy * r / 21.0, cr * r / 21.0, pal["moon_crater"])
        # shaded lower-right crescent edge
        for deg in range(10, 100, 6):
            rad = math.radians(deg)
            G.disc(cx + math.cos(rad) * (r - 1.4), cy + math.sin(rad) * (r - 1.4), 1.4,
                   pal["moon_shade"])
        S._face(G, pal, cx, cy + 0.5, r, face)
        # a purple cloud wisp sliding across the moon edge
        cl, ch = pal.get("cloud"), pal.get("cloud_hi")
        if cl is not None:
            G.rect(cx + 8, cy + r * 0.45, min(298.0, cx + r + 40), cy + r * 0.45 + 3.4, cl)
            G.rect(cx + 14, cy + r * 0.45 - 1.2, min(296.0, cx + r + 34), cy + r * 0.45 + 1.0, ch)
            G.rect(cx - r - 26, cy - r * 0.35, cx - r - 2, cy - r * 0.35 + 3.0, cl)
            G.rect(cx - r - 22, cy - r * 0.35 - 1.0, cx - r - 6, cy - r * 0.35 + 0.8, ch)


def _band(G) -> None:
    G.rect(0, S.CAP_BAND, S.GRID, S.GRID, C["band"])
    G.rect(0, S.CAP_BAND, S.GRID, S.CAP_BAND + 0.7, C["band_line"])


# ---------------------------------------------------------------------------
# Small scene props
# ---------------------------------------------------------------------------

def _pine_row(G, pal, rng, y=186, x0=-10, x1=310, count=7, h=42, snowy=False) -> None:
    for i in range(count):
        cx = x0 + (x1 - x0) * (i + 0.5) / count + rng.uniform(-6, 6)
        hh = h * rng.uniform(0.75, 1.15)
        S._pine(G, cx, y, hh, hh * 0.46, pal["pine_mid"], pal["pine_hi"], pal["trunk"])
        if snowy:
            G.poly([(cx - hh * 0.15, y - hh * 0.72), (cx, y - hh * 0.52), (cx + hh * 0.15, y - hh * 0.72),
                    (cx, y - hh * 0.62)], fill=(244, 248, 255))


def _mini_cabin(G, pal, rng, x=24, y=172, w=74, h=46) -> tuple[int, int, int, int]:
    G.rect(x, y, x + w, y + h, C["wood"])
    for yy in range(int(y) + 4, int(y + h), 6):
        G.rect(x + 1, yy, x + w - 1, yy + 1, C["plank"])
    G.poly([(x - 6, y), (x + w / 2, y - h * 0.48), (x + w + 6, y)], fill=C["roof"])
    G.poly([(x + w / 2, y - h * 0.48), (x + w + 6, y), (x + w, y + 3), (x + w / 2, y - h * 0.4)],
           fill=C["roof_light"])
    G.rect(x + 10, y + 12, x + 24, y + 26, C["frame"])
    G.rect(x + 12, y + 14, x + 22, y + 24, C["window"])
    G.rect(x + w - 24, y + 16, x + w - 10, y + h, C["wood_dark"])
    G.rect(x + w - 14, y + 20, x + w - 8, y + 34, C["wood_light"])
    G.rect(x + w * 0.55, y - h * 0.34, x + w * 0.55 + 8, y - h * 0.02, C["brick"])
    return (int(x + 10), int(y + 12), int(x + 24), int(y + 26))


def _snow_ground(G, pal, rng, top=196) -> None:
    G.rect(0, top, 300, 284, (232, 238, 250))
    G.rect(0, top + 14, 300, 284, (218, 226, 242))
    G.rect(0, top + 46, 300, 284, (202, 214, 234))
    for i in range(14):
        x = rng.uniform(4, 290)
        y = rng.uniform(top + 4, 278)
        G.ellipse(x, y, x + rng.uniform(10, 28), y + rng.uniform(2, 5), (244, 248, 255))
    for x in (20, 92, 160, 236, 284):
        G.line([(x, top + 2), (x + 18, top + 1)], (250, 252, 255), width=1.4)


def _water(G, pal, rng, top=174, bottom=284) -> None:
    cols = [(40, 96, 140), (50, 116, 160), (66, 138, 178), (88, 158, 192)]
    for i in range(8):
        y0 = top + (bottom - top) * i / 8
        y1 = top + (bottom - top) * (i + 1) / 8
        G.rect(0, y0, 300, y1, cols[min(3, i // 2)])
    for i in range(28):
        x = rng.uniform(6, 280)
        y = rng.uniform(top + 5, bottom - 6)
        w = rng.uniform(5, 18)
        G.line([(x, y), (x + w, y)], (172, 216, 232) if i % 2 else (118, 174, 206), width=1.2)


def _fire(G, cx, cy, rng, size=1.0) -> None:
    for i in range(5):
        G.ellipse(cx - 22 * size, cy - 6 * size, cx + 22 * size, cy + 5 * size, C["stone"])
    for i in range(4):
        G.rect(cx - 18 * size + i * 3, cy - 2 + i * 2, cx + 20 * size - i * 3, cy + 2 + i * 2, C["bark"])
    for i in range(6):
        h = (18 + i % 3 * 8) * size
        x = cx - 14 * size + i * 5.5 * size
        col = C["fire_o"] if i % 2 else C["fire_y"]
        G.poly([(x - 5 * size, cy), (x, cy - h), (x + 5 * size, cy)], fill=col)
        G.poly([(x - 2.4 * size, cy), (x, cy - h * 0.6), (x + 2.4 * size, cy)], fill=C["fire_w"])
    for _ in range(10):
        sx, sy = cx + rng.uniform(-24, 24) * size, cy - rng.uniform(8, 38) * size
        G.rect(sx, sy, sx + 1.8, sy + 1.8, rng.choice([C["fire_y"], C["fire_w"], C["fire_o"]]))


def _drawn_cast(G, pal, rng, plan: dict, slots: list[dict], anchors: dict) -> None:
    """Draw the plan's cast at the given slots; slots map kind -> position."""
    cast = list(plan.get("cast") or [])
    level = int(plan.get("level") or 2)
    face = plan.get("face") or "happy"
    sleep = bool(plan.get("sleep"))
    pack = max(1, min(4, int(plan.get("pack") or 2)))
    by_kind = {slot["kind"]: slot for slot in slots}
    extra_pups = [slot for slot in slots if slot.get("kind") == "puppy_extra"]
    cat_extra = [slot for slot in slots if slot.get("kind") == "cat_extra"]
    for kind in cast:
        slot = by_kind.get(kind)
        if slot is not None:
            cx, base = float(slot["x"]), float(slot["y"])
            if kind == "husky":
                if sleep:
                    S._husky_sleep(G, cx, base, rng)
                else:
                    S._husky(G, cx, base, rng, level, face, glow=False)
                box = (max(0.0, cx - 62), max(0.0, base - 112), min(300.0, cx + 56), min(284.0, base + 4))
            elif kind == "owl":
                sc = float(slot.get("scale") or 1.0)
                S._owl(G, cx, base, rng, level, asleep=sleep, scale=sc)
                box = (max(0.0, cx - 24 * sc), max(0.0, base - 48 * sc),
                       min(300.0, cx + 24 * sc), min(284.0, base + 5))
            elif kind == "cat":
                S._cat(G, cx, base, rng)
                box = (max(0.0, cx - 32), max(0.0, base - 58), min(300.0, cx + 38), min(284.0, base + 6))
            elif kind == "puppies":
                sc = float(slot.get("scale") or 0.95)
                n = min(pack, 1 + len(extra_pups))
                if sleep:
                    pos = [(cx, base)] + [(e["x"], e["y"]) for e in extra_pups]
                    for i, (px, py) in enumerate(pos[:max(2, n)]):
                        S._puppy(G, px, py, rng, level, pose="sleep", tone=i, scale=sc)
                    bx = min(p[0] for p in pos[:max(2, n)]) - 22 * sc
                    box = (max(0.0, bx), max(0.0, base - 30 * sc),
                           min(300.0, cx + 52 * sc), min(284.0, base + 4))
                else:
                    pose = "howl" if level >= 3 else ("cheer" if level >= 2 else "sit")
                    hat = level >= 2
                    S._puppy(G, cx, base, rng, level, pose=pose, tone=0, hat=hat, scale=sc)
                    for i, e in enumerate(extra_pups[:3]):
                        S._puppy(G, e["x"], e["y"], rng, level,
                                 pose="cheer" if level >= 3 else "sit", tone=i + 1,
                                 hat=hat and i == 0, scale=float(e.get("scale") or sc))
                    xs = [cx] + [e["x"] for e in extra_pups[:3]]
                    ys = [base] + [e["y"] for e in extra_pups[:3]]
                    box = (max(0.0, min(xs) - 24 * sc), max(0.0, min(ys) - 46 * sc),
                           min(300.0, max(xs) + 24 * sc), min(284.0, max(ys) + 4))
            else:
                continue
            anchors["characters"].append({"kind": kind, "box": box,
                                          "phase": len(anchors["characters"]) * 1.1})
    if "cat" in cast and cat_extra:
        e = cat_extra[0]
        S._cat(G, e["x"], e["y"], rng)
        anchors["characters"].append({"kind": "cat", "box": (e["x"] - 32, e["y"] - 58, e["x"] + 38, e["y"] + 6),
                                      "phase": len(anchors["characters"]) * 0.9})


def _bottles(G, specs: list[dict], anchors: dict) -> None:
    for spec in specs:
        x, y = spec["x"], spec["y"]
        if spec.get("can"):
            S.draw_can(G, x, y, tone=spec.get("tone") or "can_green", lie=bool(spec.get("lie")),
                       h=float(spec.get("h") or 9.0))
        else:
            S.draw_bottle(G, x, y, h=float(spec.get("h") or 17.0),
                          tone=spec.get("tone") or "brown", lie=bool(spec.get("lie")))
        anchors["bottles"].append({"box": (x - 8, y - float(spec.get("h") or 17.0) - 2, x + 10, y + 2),
                                   "phase": len(anchors["bottles"]) * 0.7})


# ---------------------------------------------------------------------------
# Scenes
# ---------------------------------------------------------------------------

def _scene_night_sauna(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 186)
    # dithered mauve horizon haze, like the original Night Sauna covers
    for x in range(0, 300, 3):
        for band in range(5):
            y = 132 + band * 9
            if (x // 3 + band) % 2 == 0:
                col = _mix(pal["haze"], pal["sky"][2], 0.25 + band * 0.12)
                G.rect(x, y + rng.uniform(-1, 1), x + 2, y + 2 + rng.uniform(0, 1), col)
    S._stars(G, pal, rng, horizon=172, count=130)
    _orb(G, pal, 248.0, 76.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 248.0, "cy": 76.0, "r": 21.0, "day": False}
    S._forest(G, pal, rng)
    S._ground(G, pal, rng)
    S._front_pines(G, pal, rng)
    S._cabin(G, pal, rng, cat_scene=("cat" in plan["cast"]), day=False)
    anchors["smoke"] = (97.0, 103.0)
    anchors["window"] = (36, 172, 70, 208)
    if "cat" in plan["cast"]:
        # the cat sits on the roof when the prompt adds it to the normal sauna
        S._cat(G, 72, 136, rng)
        anchors["characters"].append({"kind": "cat", "box": (38, 78, 112, 144), "phase": 0.0})
    S._boombox(G, rng, int(plan["level"]))
    S._log_pile(G, rng)
    S._stump(G)
    slots = [
        {"kind": "husky", "x": 194.0, "y": 274.0},
        {"kind": "owl", "x": 98.0, "y": 274.0},
        {"kind": "puppies", "x": 229.0, "y": 251.0, "scale": 0.86},
        {"kind": "puppy_extra", "x": 262.0, "y": 281.0, "scale": 0.98},
        {"kind": "puppy_extra", "x": 284.0, "y": 282.0, "scale": 0.92},
        {"kind": "puppy_extra", "x": 58.0, "y": 282.0, "scale": 0.86},
    ]
    if plan.get("sleep"):
        slots = [{"kind": "husky", "x": 178.0, "y": 274.0},
                 {"kind": "owl", "x": 98.0, "y": 274.0},
                 {"kind": "puppies", "x": 232.0, "y": 284.0, "scale": 0.95},
                 {"kind": "puppy_extra", "x": 268.0, "y": 275.0, "scale": 0.95}]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 48, "y": 240, "tone": "brown"}, {"x": 57, "y": 240, "tone": "green"},
        {"x": 66, "y": 240, "tone": "brown"}, {"x": 24, "y": 282, "tone": "green"},
        {"x": 40, "y": 282, "tone": "brown"}, {"x": 92, "y": 282, "tone": "brown", "lie": int(plan["level"]) >= 3},
        {"x": 262, "y": 282, "tone": "green"}, {"x": 278, "y": 282, "tone": "can_green", "can": True, "h": 9},
        {"x": 290, "y": 282, "tone": "brown", "lie": int(plan["level"]) >= 3},
    ], anchors)
    for i in range(min(4, int(plan["level"]) + 1)):
        anchors["bottles"].append({"box": (150 + i * 5, 204 + i * 3, 178 + i * 5, 240 + i * 3),
                                   "phase": i * 0.6})


def _scene_day_lake(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 190)
    _orb(G, pal, 250.0, 68.0, 20.0, plan["face"], True)
    anchors["face"] = {"cx": 250.0, "cy": 68.0, "r": 20.0, "day": True}
    for (x0, x1, y0, h) in ((20, 74, 54, 6), (120, 172, 84, 5), (196, 230, 46, 4)):
        G.ellipse(x0, y0, x1, y0 + h, pal["cloud"])
        G.ellipse(x0 + 6, y0 - 2, x1 - 8, y0 + h - 2, pal["cloud_hi"])
    _pine_row(G, pal, rng, y=170, count=8, h=42)
    _water(G, pal, rng, 172, 284)
    anchors["water"] = (0, 172, 300, 284)
    # small cabin on the left shore instead of the big fixed cabin
    win = _mini_cabin(G, pal, rng, x=22, y=154, w=70, h=44)
    anchors["window"] = win
    anchors["smoke"] = (76.0, 140.0)
    # dock
    G.poly([(128, 226), (298, 214), (298, 238), (150, 250)], fill=C["wood"])
    G.poly([(128, 226), (298, 214), (298, 220), (136, 232)], fill=C["wood_light"])
    for i in range(7):
        x = 146 + i * 22
        G.rect(x, 224, x + 2.4, 248, C["wood_dark"])
    G.rect(150, 228, 156, 280, C["wood_dark"])
    G.rect(286, 218, 292, 268, C["wood_dark"])
    slots = [
        {"kind": "husky", "x": 202.0, "y": 236.0, "scale": 0.9},
        {"kind": "owl", "x": 118.0, "y": 242.0},
        {"kind": "cat", "x": 252.0, "y": 242.0},
        {"kind": "puppies", "x": 170.0, "y": 240.0, "scale": 0.8},
        {"kind": "puppy_extra", "x": 186.0, "y": 240.0, "scale": 0.76},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 158, "y": 230, "tone": "brown"}, {"x": 169, "y": 230, "tone": "can_green", "can": True},
        {"x": 270, "y": 226, "tone": "green"}, {"x": 282, "y": 226, "tone": "can_red", "can": True},
    ], anchors)
    for i in range(10):
        x, y = rng.uniform(18, 270), rng.uniform(182, 236)
        if 130 < x < 298 and 214 < y:
            continue
        G.line([(x, y), (x + rng.uniform(5, 14), y)], (170, 214, 232), width=1.2)


def _scene_sauna_inside(G, pal, rng, plan, anchors) -> None:
    G.rect(0, 0, 300, 284, C["wood"])
    for y in range(0, 284, 9):
        G.rect(0, y, 300, y + 1.4, C["plank"])
        G.rect(0, y + 1.4, 300, y + 3.0, _mix(C["wood"], C["wood_light"], 0.25))
    G.rect(0, 242, 300, 284, C["wood_dark"])
    for x in range(0, 300, 24):
        G.rect(x, 242, x + 1.4, 284, C["plank"])
    # round window with the sun/moon face
    G.disc(232, 68, 34, C["wood_dark"])
    G.disc(232, 68, 29, (28, 36, 72) if not plan["day"] else (86, 148, 216))
    _orb(G, pal, 232.0, 68.0, 17.0, plan["face"], bool(plan["day"]))
    anchors["face"] = {"cx": 232.0, "cy": 68.0, "r": 17.0, "day": bool(plan["day"])}
    anchors["window"] = (203, 39, 261, 97)
    # benches
    for (x0, y0, x1, y1) in ((10, 200, 126, 212), (174, 200, 290, 212), (18, 224, 118, 234), (182, 224, 282, 234)):
        G.rect(x0, y0, x1, y1, C["wood_light"])
        G.rect(x0, y1 - 3, x1, y1, C["wood_dark"])
        for lx in (x0 + 8, x1 - 12):
            G.rect(lx, y1, lx + 5, 246, C["wood_dark"])
    # small stove with stones and steam
    G.rect(130, 208, 170, 258, C["stone_dark"])
    G.rect(134, 212, 166, 254, C["stone"])
    for i in range(5):
        G.disc(138 + i * 6, 208, 4.4, C["stone_dark"])
        G.disc(138 + i * 6, 206.5, 3.2, (232, 122, 62) if i % 2 else (250, 172, 82))
    G.rect(140, 232, 160, 244, C["shadow"])
    G.rect(142, 234, 158, 242, (240, 120, 50))
    anchors["fire"] = {"cx": 150.0, "cy": 224.0, "r": 44.0}
    anchors["steam"] = (150.0, 196.0)
    slots = [
        {"kind": "husky", "x": 78.0, "y": 244.0, "scale": 0.84},
        {"kind": "owl", "x": 214.0, "y": 242.0},
        {"kind": "puppies", "x": 248.0, "y": 244.0, "scale": 0.82},
        {"kind": "puppy_extra", "x": 270.0, "y": 246.0, "scale": 0.78},
        {"kind": "cat", "x": 32.0, "y": 240.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 112, "y": 246, "tone": "brown"}, {"x": 122, "y": 246, "tone": "green"},
        {"x": 190, "y": 246, "tone": "can_green", "can": True},
        {"x": 176, "y": 246, "tone": "brown"},
    ], anchors)


def _scene_last_call_bar(G, pal, rng, plan, anchors) -> None:
    G.rect(0, 0, 300, 236, C["wood_dark"])
    for y in range(0, 236, 12):
        G.rect(0, y, 300, y + 1.6, C["plank"])
    # back shelf with bottles
    for sy in (104, 142):
        G.rect(18, sy, 170, sy + 4, C["wood_light"])
        G.rect(18, sy + 4, 170, sy + 7, C["plank"])
        for i in range(7):
            x = 28 + i * 19 + (sy % 3)
            if x > 160:
                break
            S.draw_bottle(G, x, sy, h=16 + (i % 3) * 2,
                          tone="green" if i % 3 == 1 else ("brown" if i % 2 else "can_green"))
    # window with moon/sun
    G.rect(202, 36, 290, 112, C["wood_light"])
    G.rect(207, 41, 285, 107, (22, 30, 66) if not plan["day"] else (94, 154, 216))
    _orb(G, pal, 246.0, 74.0, 18.0, plan["face"], bool(plan["day"]))
    anchors["face"] = {"cx": 246.0, "cy": 74.0, "r": 18.0, "day": bool(plan["day"])}
    anchors["window"] = (207, 41, 285, 107)
    # bar counter
    G.rect(0, 222, 300, 236, C["wood_light"])
    G.rect(0, 228, 300, 236, C["wood_dark"])
    G.rect(0, 236, 300, 284, _mix(C["wood"], C["wood_dark"], 0.55))
    for x in range(0, 300, 26):
        G.rect(x, 238, x + 1.5, 284, C["plank"])
    G.rect(0, 270, 300, 274, C["plank"])
    # stools
    for sx in (36, 92):
        G.rect(sx, 244, sx + 22, 250, C["wood_dark"])
        G.rect(sx + 8, 250, sx + 14, 280, C["wood_dark"])
    slots = [
        {"kind": "husky", "x": 152.0, "y": 250.0, "scale": 0.86},
        {"kind": "owl", "x": 74.0, "y": 244.0},
        {"kind": "cat", "x": 226.0, "y": 242.0},
        {"kind": "puppies", "x": 252.0, "y": 248.0, "scale": 0.84},
        {"kind": "puppy_extra", "x": 274.0, "y": 248.0, "scale": 0.8},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 118, "y": 224, "tone": "brown"}, {"x": 188, "y": 224, "tone": "can_green", "can": True},
        {"x": 202, "y": 224, "tone": "green"}, {"x": 22, "y": 226, "tone": "brown", "lie": True},
        {"x": 242, "y": 226, "tone": "can_red", "can": True, "lie": True},
    ], anchors)


def _scene_cat_roof(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 200)
    S._stars(G, pal, rng, horizon=190, count=90)
    _orb(G, pal, 248.0, 74.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 248.0, "cy": 74.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=196, count=9, h=46)
    # chimney behind the roof
    G.rect(48, 122, 86, 204, C["brick"])
    for y in range(128, 200, 9):
        G.rect(48, y, 86, y + 1.6, C["brick_dark"])
    for bx in (54, 68):
        G.rect(bx + (y % 3), 130, bx + 10, 136, C["brick_hi"])
    G.rect(43, 117, 91, 126, C["roof_dark"])
    G.rect(45, 117, 89, 120, C["roof_light"])
    anchors["smoke"] = (67.0, 114.0)
    # big roof slope across the bottom half
    G.poly([(0, 205), (300, 166), (300, 284), (0, 284)], fill=C["roof"])
    for row in range(10):
        y = 205 + row * 8.4
        G.line([(0, y), (300, y - 39)], C["roof_light"] if row % 2 else C["roof_dark"], width=1.3)
    for col in range(0, 306, 26):
        G.line([(col, 205 - col * 0.13), (col - 8, 284)], C["roof_dark"], width=1.1)
    G.poly([(132, 190), (174, 183), (206, 188), (198, 198), (162, 196), (140, 202)], fill=C["shadow"])
    for (sx, sy, ex, ey) in ((120, 190, 138, 184), (204, 186, 226, 192)):
        G.line([(sx, sy), (ex, ey)], C["wood_light"], width=2.2)
    # small lantern glow
    G.rect(232, 186, 242, 200, C["boombox_dark"])
    G.rect(234, 188, 240, 197, C["window"])
    anchors["fire"] = {"cx": 237.0, "cy": 192.0, "r": 22.0}
    slots = [
        {"kind": "cat", "x": 154.0, "y": 202.0},
        {"kind": "owl", "x": 68.0, "y": 122.0, "scale": 0.86},
        {"kind": "puppies", "x": 274.0, "y": 218.0, "scale": 0.78},
        {"kind": "husky", "x": 238.0, "y": 230.0, "scale": 0.8},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 26, "y": 242, "tone": "brown"}, {"x": 44, "y": 246, "tone": "can_green", "can": True},
        {"x": 272, "y": 256, "tone": "green"}, {"x": 260, "y": 238, "tone": "brown", "lie": True},
    ], anchors)


def _scene_ice_fishing(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 186)
    _orb(G, pal, 248.0, 76.0, 20.0, plan["face"], True)
    anchors["face"] = {"cx": 248.0, "cy": 76.0, "r": 20.0, "day": True}
    _pine_row(G, pal, rng, y=184, count=7, h=44, snowy=True)
    G.rect(0, 178, 300, 284, (226, 236, 248))
    G.rect(0, 198, 300, 284, (208, 224, 242))
    G.rect(0, 236, 300, 284, (190, 212, 236))
    # ice cracks
    for i in range(9):
        x = rng.uniform(10, 270)
        y = rng.uniform(196, 272)
        pts = [(x, y), (x + rng.uniform(14, 34), y + rng.uniform(-4, 5))]
        G.line(pts, (246, 250, 255), width=1.3)
    anchors["ice"] = (0, 190, 300, 284)
    # ice hole with a fish
    G.ellipse(150, 242, 198, 262, (30, 52, 82))
    G.ellipse(153, 244, 195, 258, (54, 96, 138))
    G.poly([(168, 250), (180, 244), (188, 250), (180, 256)], fill=(236, 168, 94))
    G.poly([(188, 250), (196, 244), (196, 256)], fill=(214, 132, 72))
    G.disc(174, 248, 1.2, (20, 22, 30))
    anchors["water"] = (150, 240, 198, 264)
    # stool + fishing rod
    G.rect(100, 244, 122, 250, C["wood_light"])
    G.rect(103, 250, 107, 282, C["wood_dark"])
    G.rect(115, 250, 119, 282, C["wood_dark"])
    G.line([(132, 222), (184, 214), (190, 240)], C["wood_light"], width=1.6)
    G.line([(190, 240), (188, 254)], (236, 244, 214), width=0.9)
    # small ice shanty on the right
    _mini_cabin(G, pal, rng, x=232, y=176, w=56, h=34)
    slots = [
        {"kind": "owl", "x": 106.0, "y": 250.0},
        {"kind": "husky", "x": 190.0, "y": 254.0, "scale": 0.82},
        {"kind": "cat", "x": 64.0, "y": 250.0},
        {"kind": "puppies", "x": 136.0, "y": 274.0, "scale": 0.78},
        {"kind": "puppy_extra", "x": 152.0, "y": 278.0, "scale": 0.72},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 82, "y": 246, "tone": "brown"}, {"x": 216, "y": 272, "tone": "green"},
        {"x": 228, "y": 272, "tone": "can_green", "can": True}, {"x": 24, "y": 268, "tone": "brown", "lie": True},
    ], anchors)


def _scene_campfire(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 190)
    S._stars(G, pal, rng, horizon=180, count=95)
    _orb(G, pal, 246.0, 72.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 246.0, "cy": 72.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=190, count=9, h=64)
    S._pine(G, 34, 236, 96, 48, pal["pine_near"], pal["pine_hi"], pal["trunk"])
    S._pine(G, 276, 230, 86, 42, pal["pine_near"], pal["pine_hi"], pal["trunk"])
    G.rect(0, 190, 300, 284, (28, 46, 40))
    G.rect(0, 216, 300, 284, (20, 34, 32))
    # tent far left
    G.poly([(24, 208), (62, 158), (98, 208)], fill=(104, 76, 54))
    G.poly([(62, 158), (98, 208), (80, 208)], fill=(76, 54, 40))
    G.poly([(54, 208), (62, 180), (70, 208)], fill=C["shadow"])
    # log seats
    G.rect(94, 244, 134, 254, C["bark"])
    G.rect(94, 244, 134, 247, C["log_end"])
    G.rect(172, 248, 214, 258, C["bark"])
    G.rect(172, 248, 214, 251, C["log_end"])
    _fire(G, 152.0, 250.0, rng, size=1.0)
    anchors["fire"] = {"cx": 152.0, "cy": 234.0, "r": 56.0}
    slots = [
        {"kind": "husky", "x": 222.0, "y": 264.0, "scale": 0.82},
        {"kind": "owl", "x": 84.0, "y": 256.0},
        {"kind": "cat", "x": 256.0, "y": 262.0},
        {"kind": "puppies", "x": 56.0, "y": 268.0, "scale": 0.82},
        {"kind": "puppy_extra", "x": 72.0, "y": 270.0, "scale": 0.76},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 118, "y": 268, "tone": "brown"}, {"x": 186, "y": 270, "tone": "green"},
        {"x": 198, "y": 270, "tone": "can_green", "can": True}, {"x": 238, "y": 276, "tone": "brown", "lie": True},
    ], anchors)


def _scene_bus_stop_snow(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 190)
    _orb(G, pal, 244.0, 70.0, 20.0, plan["face"], bool(plan["day"]))
    anchors["face"] = {"cx": 244.0, "cy": 70.0, "r": 20.0, "day": bool(plan["day"])}
    if not plan["day"]:
        S._stars(G, pal, rng, horizon=176, count=55)
    _pine_row(G, pal, rng, y=192, count=7, h=46, snowy=True)
    _snow_ground(G, pal, rng, top=192)
    anchors["snow"] = (0, 186, 300, 284)
    # road diagonal
    G.poly([(0, 284), (0, 258), (244, 218), (300, 232), (300, 284)], fill=(62, 74, 94))
    G.poly([(0, 258), (244, 218), (254, 222), (18, 263)], fill=(192, 202, 220))
    for i in range(5):
        x = 28 + i * 46
        y = 257 - i * 7
        G.line([(x, y), (x + 18, y - 2.6)], (236, 214, 112), width=1.6)
    # bus shelter on the right
    G.rect(194, 190, 292, 196, C["wood_dark"])
    G.rect(188, 184, 296, 190, (234, 240, 250))
    G.rect(196, 196, 290, 234, (56, 72, 96))
    G.rect(200, 200, 286, 232, (112, 140, 172))
    G.rect(200, 228, 286, 236, C["wood_light"])
    G.rect(202, 236, 208, 270, C["wood_dark"])
    G.rect(278, 236, 284, 270, C["wood_dark"])
    # sign post + board (board is drawn by _sign_boards)
    G.rect(68, 138, 76, 240, C["wood_dark"])
    G.rect(62, 238, 84, 244, (232, 238, 250))
    # lamp post with warm glow
    G.rect(32, 118, 38, 238, C["boombox_dark"])
    G.rect(24, 108, 48, 122, C["boombox_dark"])
    G.rect(28, 112, 44, 120, C["window"])
    anchors["fire"] = {"cx": 36.0, "cy": 116.0, "r": 28.0}
    slots = [
        {"kind": "husky", "x": 128.0, "y": 250.0, "scale": 0.84},
        {"kind": "owl", "x": 232.0, "y": 244.0},
        {"kind": "cat", "x": 254.0, "y": 248.0},
        {"kind": "puppies", "x": 108.0, "y": 266.0, "scale": 0.84},
        {"kind": "puppy_extra", "x": 128.0, "y": 272.0, "scale": 0.78},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 168, "y": 266, "tone": "brown"}, {"x": 180, "y": 266, "tone": "green"},
        {"x": 262, "y": 264, "tone": "can_green", "can": True}, {"x": 42, "y": 270, "tone": "brown", "lie": True},
    ], anchors)
    # snowflakes
    for _ in range(36):
        x, y = rng.uniform(4, 296), rng.uniform(58, 270)
        G.rect(x, y, x + 1.4, y + 1.4, (244, 248, 255))


def _scene_aurora_sky(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 196)
    S._stars(G, pal, rng, horizon=176, count=110)
    # aurora curtains
    for band, col in enumerate(((92, 232, 172), (86, 204, 220), (132, 118, 226), (72, 222, 148))):
        y0 = 48 + band * 19
        pts = []
        for i in range(0, 304, 12):
            y = y0 + 12 * math.sin(i / 38.0 + band * 1.2) + 6 * math.sin(i / 17.0 + band)
            pts.append((i, y))
        for i in range(len(pts) - 1):
            G.line([pts[i], pts[i + 1]], col, width=4.2 - band * 0.4)
            G.line([(pts[i][0], pts[i][1] + 5), (pts[i + 1][0], pts[i + 1][1] + 5)],
                   _mix(col, (10, 26, 44), 0.55), width=2.4)
        for i in range(12):
            x = rng.uniform(0, 300)
            y = y0 + 12 * math.sin(x / 38.0 + band * 1.2) + rng.uniform(4, 24)
            G.rect(x, y, x + 1.2, y + rng.uniform(4, 12), _mix(col, (14, 30, 48), 0.25))
    anchors["aurora"] = (0, 28, 300, 160)
    _orb(G, pal, 252.0, 64.0, 19.0, plan["face"], False)
    anchors["face"] = {"cx": 252.0, "cy": 64.0, "r": 19.0, "day": False}
    _pine_row(G, pal, rng, y=224, count=8, h=40, snowy=True)
    G.rect(0, 208, 300, 284, (220, 228, 242))
    G.rect(0, 232, 300, 284, (202, 212, 232))
    G.poly([(0, 230), (60, 212), (130, 222), (210, 204), (300, 218), (300, 284), (0, 284)],
           fill=(230, 236, 248))
    anchors["snow"] = (0, 204, 300, 284)
    _mini_cabin(G, pal, rng, x=14, y=184, w=48, h=30)
    slots = [
        {"kind": "owl", "x": 126.0, "y": 258.0},
        {"kind": "husky", "x": 190.0, "y": 264.0, "scale": 0.86},
        {"kind": "cat", "x": 244.0, "y": 262.0},
        {"kind": "puppies", "x": 80.0, "y": 264.0, "scale": 0.82},
        {"kind": "puppy_extra", "x": 96.0, "y": 266.0, "scale": 0.76},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 158, "y": 270, "tone": "brown"}, {"x": 170, "y": 270, "tone": "can_green", "can": True},
        {"x": 266, "y": 270, "tone": "green"},
    ], anchors)


def _scene_sauna_stove(G, pal, rng, plan, anchors) -> None:
    G.rect(0, 0, 300, 284, C["wood_dark"])
    for y in range(0, 284, 11):
        G.rect(0, y, 300, y + 1.4, C["plank"])
    G.rect(0, 244, 300, 284, C["stone_dark"])
    for i in range(9):
        G.rect(i * 34, 246 + (i % 2) * 3, i * 34 + 28, 276, C["stone"])
    # porthole with the moon
    G.disc(240, 62, 30, C["wood_dark"])
    G.disc(240, 62, 25, (20, 28, 60))
    _orb(G, pal, 240.0, 62.0, 15.0, plan["face"], False)
    anchors["face"] = {"cx": 240.0, "cy": 62.0, "r": 15.0, "day": False}
    anchors["window"] = (216, 38, 264, 86)
    # the big sauna stove
    G.ellipse(118, 166, 222, 282, C["stone_dark"])
    G.ellipse(124, 170, 216, 276, C["stone"])
    G.ellipse(132, 176, 208, 262, (42, 42, 58))
    # glowing stones on top
    for i in range(9):
        sx = 136 + (i % 5) * 16 + (i // 5) * 8
        sy = 172 - (i % 3) * 5
        G.disc(sx, sy, 7.2, C["stone_dark"])
        G.disc(sx, sy - 1, 5.6, (234, 112, 52) if i % 2 else (250, 174, 74))
        G.disc(sx - 1.4, sy - 2.4, 2.0, (255, 224, 138))
    # fire door
    G.rect(150, 212, 192, 250, C["shadow"])
    G.rect(154, 216, 188, 246, (236, 104, 44))
    for i in range(4):
        G.poly([(158 + i * 8, 246), (162 + i * 8, 222 + (i % 2) * 5), (166 + i * 8, 246)],
               fill=(252, 190, 88))
    anchors["fire"] = {"cx": 172.0, "cy": 216.0, "r": 64.0}
    anchors["steam"] = (172.0, 160.0)
    # bucket and ladle
    G.rect(34, 240, 68, 268, C["wood_light"])
    G.rect(34, 240, 68, 245, C["wood_dark"])
    G.line([(72, 238), (94, 220)], C["wood_light"], width=2.0)
    G.rect(48, 238, 52, 250, C["wood_dark"])
    # bench left
    G.rect(8, 202, 86, 212, C["wood_light"])
    G.rect(8, 210, 86, 214, C["wood_dark"])
    slots = [
        {"kind": "puppies", "x": 96.0, "y": 268.0, "scale": 0.9},
        {"kind": "puppy_extra", "x": 120.0, "y": 276.0, "scale": 0.82},
        {"kind": "owl", "x": 258.0, "y": 260.0},
        {"kind": "cat", "x": 242.0, "y": 282.0},
        {"kind": "husky", "x": 60.0, "y": 262.0, "scale": 0.78},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 24, "y": 272, "tone": "brown"}, {"x": 280, "y": 274, "tone": "green"},
        {"x": 232, "y": 244, "tone": "can_green", "can": True},
    ], anchors)


def _scene_moon_canoe(G, pal, rng, plan, anchors) -> None:
    """Night lake: a big drinking moon, a wooden canoe, a dock and the pack."""
    S._gradient(G, pal["sky"], 0, 182)
    S._stars(G, pal, rng, horizon=168, count=100)
    _orb(G, pal, 236.0, 62.0, 22.0, plan["face"], False)
    anchors["face"] = {"cx": 236.0, "cy": 62.0, "r": 22.0, "day": False}
    _pine_row(G, pal, rng, y=180, count=8, h=46, x0=-20, x1=320)
    _water(G, pal, rng, 172, 284)
    anchors["water"] = (0, 172, 300, 284)
    # moon reflection on the water
    for i in range(6):
        y = 182 + i * 14
        G.rect(222 - i * 2, y, 252 + i * 2, y + 2,
               pal["moon_shade"] if i % 2 else pal["moon"])
    # wooden dock on the left
    G.poly([(0, 226), (122, 214), (122, 228), (0, 242)], fill=C["wood"])
    G.poly([(0, 226), (122, 214), (122, 218), (0, 230)], fill=C["wood_light"])
    for x in (14, 52, 96):
        G.rect(x, 232, x + 5, 282, C["wood_dark"])
    # canoe in the middle of the lake with a lantern
    G.poly([(126, 240), (158, 250), (226, 248), (254, 236), (242, 256), (152, 262)],
           fill=C["wood_dark"])
    G.poly([(134, 243), (160, 250), (222, 248), (244, 240), (234, 252), (156, 257)],
           fill=C["wood_light"])
    G.rect(142, 248, 238, 251, C["plank"])
    G.line([(200, 204), (168, 262)], C["wood_light"], width=3.0)
    G.ellipse(194, 194, 210, 216, C["wood"])
    G.rect(232, 226, 240, 238, C["boombox_dark"])
    G.rect(234, 228, 238, 235, C["window"])
    anchors["fire"] = {"cx": 236.0, "cy": 232.0, "r": 24.0}
    # lily pads and reeds
    for (lx, ly, lr) in ((282, 250, 9), (270, 268, 7), (288, 274, 6)):
        G.ellipse(lx - lr, ly - lr * 0.45, lx + lr, ly + lr * 0.45, (48, 128, 84))
    for rx in (284, 290, 296):
        G.line([(rx, 238), (rx - 2, 214)], (54, 104, 66), width=1.8)
    slots = [
        {"kind": "husky", "x": 186.0, "y": 266.0},
        {"kind": "owl", "x": 72.0, "y": 240.0, "scale": 0.86},
        {"kind": "cat", "x": 242.0, "y": 236.0},
        {"kind": "puppies", "x": 44.0, "y": 238.0, "scale": 0.76},
        {"kind": "puppy_extra", "x": 68.0, "y": 240.0, "scale": 0.72},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 30, "y": 228, "tone": "brown"}, {"x": 42, "y": 227, "tone": "green"},
        {"x": 88, "y": 222, "tone": "can_green", "can": True},
        {"x": 158, "y": 248, "tone": "brown"}, {"x": 238, "y": 248, "tone": "green"},
    ], anchors)


def _scene_sauna_picnic(G, pal, rng, plan, anchors) -> None:
    """Bright day: a picnic blanket beside the sauna cabin, food and beer."""
    S._gradient(G, pal["sky"], 0, 176)
    _orb(G, pal, 252.0, 62.0, 20.0, plan["face"], True)
    anchors["face"] = {"cx": 252.0, "cy": 62.0, "r": 20.0, "day": True}
    for (x0, x1, y0, h) in ((96, 152, 48, 5), (154, 196, 78, 4), (18, 58, 86, 4)):
        G.ellipse(x0, y0, x1, y0 + h, pal["cloud"])
        G.ellipse(x0 + 6, y0 - 2, x1 - 8, y0 + h - 2, pal["cloud_hi"])
    _pine_row(G, pal, rng, y=176, count=5, h=40, x0=150, x1=330)
    G.rect(0, 168, 300, 284, (104, 168, 88))
    G.rect(0, 194, 300, 284, (86, 148, 78))
    G.rect(0, 226, 300, 284, (70, 126, 68))
    for i in range(26):
        gx = rng.uniform(4, 296)
        gy = rng.uniform(174, 280)
        G.line([(gx, gy), (gx + 1.5, gy - rng.uniform(2, 5))], (128, 190, 100), width=1.0)
    win = _mini_cabin(G, pal, rng, x=18, y=144, w=60, h=38)
    anchors["window"] = win
    anchors["smoke"] = (56.0, 132.0)
    # checkered picnic blanket angled in the lower middle
    G.poly([(70, 214), (214, 202), (252, 262), (98, 276)], fill=(238, 230, 198))
    G.poly([(80, 222), (208, 211), (238, 256), (104, 268)], fill=(206, 84, 82))
    for i in range(5):
        x0 = 92 + i * 26
        G.poly([(x0, 220 - i * 2), (x0 + 10, 219 - i * 2), (x0 + 4, 267 - i * 1.6),
                (x0 - 6, 268 - i * 1.6)], fill=(238, 230, 198))
    # picnic basket on the right
    G.rect(206, 210, 250, 238, C["wood_light"])
    G.rect(206, 210, 250, 217, C["wood_dark"])
    G.line([(218, 210), (228, 196), (240, 210)], C["wood_dark"], width=2.0)
    # blue cooler on the left
    G.rect(38, 234, 88, 268, (72, 132, 190))
    G.rect(38, 234, 88, 242, (42, 94, 142))
    G.rect(52, 224, 74, 234, (42, 94, 142))
    G.rect(58, 228, 68, 232, (208, 220, 236))
    # plates, sausages and a watermelon on the blanket
    for (px, py) in ((124, 236), (166, 230), (196, 242)):
        G.ellipse(px - 12, py - 4, px + 12, py + 4, (244, 246, 250))
        G.ellipse(px - 9, py - 2, px + 9, py + 2, (222, 226, 236))
    for (sx, sy) in ((118, 234), (126, 236), (160, 228), (190, 240)):
        G.ellipse(sx - 6, sy - 2.4, sx + 6, sy + 2.4, (176, 92, 52))
        G.line([(sx - 4, sy - 1), (sx + 4, sy - 1)], (222, 140, 82), width=1.0)
    G.poly([(140, 250), (162, 246), (160, 260)], fill=(224, 72, 84))
    G.poly([(144, 252), (158, 249), (157, 257)], fill=(232, 116, 112))
    for i in range(2):
        G.rect(150 + i * 3, 252 + i, 152 + i * 3, 254 + i, (28, 24, 30))
    # flowers in the grass
    for (fx, fy, col) in ((276, 210, (248, 120, 160)), (24, 250, (248, 214, 92)),
                          (286, 268, (248, 120, 160)), (34, 198, (248, 214, 92))):
        G.rect(fx, fy, fx + 1.4, fy + 7, (52, 118, 60))
        G.disc(fx + 0.7, fy, 3.0, col)
        G.disc(fx + 0.7, fy, 1.2, (255, 244, 196))
    slots = [
        {"kind": "husky", "x": 182.0, "y": 262.0},
        {"kind": "cat", "x": 116.0, "y": 238.0},
        {"kind": "owl", "x": 52.0, "y": 270.0},
        {"kind": "puppies", "x": 222.0, "y": 276.0, "scale": 0.8},
        {"kind": "puppy_extra", "x": 246.0, "y": 278.0, "scale": 0.76},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 150, "y": 243, "tone": "brown"}, {"x": 162, "y": 243, "tone": "can_green", "can": True},
        {"x": 88, "y": 246, "tone": "green"}, {"x": 232, "y": 252, "tone": "brown", "lie": True},
        {"x": 24, "y": 270, "tone": "brown"},
    ], anchors)


def _scene_snow_sled(G, pal, rng, plan, anchors) -> None:
    """Snowy night hill: a wooden sled with the pack, a husky pulling the rope."""
    S._gradient(G, pal["sky"], 0, 186)
    if not plan["day"]:
        S._stars(G, pal, rng, horizon=170, count=90)
    _orb(G, pal, 244.0, 66.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 244.0, "cy": 66.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=176, count=7, h=46, snowy=True)
    # snow hill sliding down to the right
    G.poly([(0, 284), (0, 150), (96, 162), (210, 214), (300, 246), (300, 284)], fill=(226, 234, 248))
    G.poly([(0, 196), (84, 176), (196, 224), (300, 258), (300, 284), (0, 284)], fill=(206, 218, 238))
    G.poly([(0, 236), (120, 212), (232, 252), (300, 272), (300, 284), (0, 284)], fill=(186, 202, 228))
    anchors["snow"] = (0, 150, 300, 284)
    _mini_cabin(G, pal, rng, x=230, y=148, w=52, h=32)
    anchors["smoke"] = (262.0, 136.0)
    anchors["window"] = (240, 160, 254, 174)
    # sled with wooden slats and a little flag
    G.line([(98, 224), (206, 248)], C["wood_dark"], width=4.0)
    G.line([(104, 214), (210, 236)], C["wood_dark"], width=4.0)
    G.line([(98, 224), (90, 240)], C["wood_dark"], width=3.0)
    G.poly([(112, 214), (204, 232), (200, 240), (108, 222)], fill=C["wood_light"])
    for i in range(5):
        x = 122 + i * 16
        y = 218 + i * 3.4
        G.line([(x, y), (x - 2, y + 10)], C["plank"], width=1.8)
    G.line([(112, 218), (72, 230)], (236, 228, 208), width=1.4)
    G.line([(200, 230), (200, 206)], C["wood_dark"], width=1.8)
    G.poly([(200, 206), (222, 211), (200, 218)], fill=C["hat_r"])
    G.rect(92, 226, 102, 232, C["boombox_dark"])
    G.rect(94, 227, 100, 231, C["window"])
    anchors["fire"] = {"cx": 97.0, "cy": 229.0, "r": 18.0}
    # snow spray behind the sled
    for _ in range(18):
        sx = rng.uniform(176, 292)
        sy = rng.uniform(236, 278)
        G.disc(sx, sy, rng.uniform(1.0, 2.4), (248, 250, 255))
    slots = [
        {"kind": "puppies", "x": 150.0, "y": 224.0, "scale": 0.84},
        {"kind": "puppy_extra", "x": 172.0, "y": 230.0, "scale": 0.8},
        {"kind": "owl", "x": 194.0, "y": 238.0, "scale": 0.84},
        {"kind": "husky", "x": 74.0, "y": 260.0},
        {"kind": "cat", "x": 246.0, "y": 270.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 130, "y": 230, "tone": "brown"}, {"x": 142, "y": 232, "tone": "can_green", "can": True},
        {"x": 216, "y": 252, "tone": "green"}, {"x": 44, "y": 274, "tone": "brown", "lie": True},
    ], anchors)


def _scene_night_hot_tub(G, pal, rng, plan, anchors) -> None:
    """Night sauna yard: a steaming round wooden hot tub under the moon."""
    S._gradient(G, pal["sky"], 0, 180)
    S._stars(G, pal, rng, horizon=166, count=100)
    # the moon sits on the LEFT in this scene for a different layout
    _orb(G, pal, 54.0, 66.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 54.0, "cy": 66.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=182, count=8, h=46)
    # wooden deck yard
    G.rect(0, 184, 300, 284, C["wood_dark"])
    for y in range(190, 284, 8):
        G.rect(0, y, 300, y + 1.3, C["plank"])
    # sauna cabin on the right edge
    G.rect(242, 112, 300, 236, C["wood"])
    for y in range(118, 236, 6):
        G.rect(242, y, 300, y + 1.0, C["plank"])
    G.poly([(236, 114), (271, 86), (300, 108), (300, 122)], fill=C["roof"])
    G.poly([(271, 86), (300, 108), (300, 102), (276, 84)], fill=C["roof_light"])
    G.rect(252, 150, 276, 186, C["frame"])
    G.rect(255, 153, 273, 183, C["window"])
    anchors["window"] = (252, 150, 276, 186)
    anchors["smoke"] = (262.0, 84.0)
    # round wooden hot tub in the center
    G.ellipse(60, 166, 240, 248, C["wood_dark"])
    G.ellipse(66, 162, 234, 236, C["wood"])
    G.ellipse(78, 170, 222, 228, (50, 140, 192))
    G.ellipse(84, 174, 216, 222, (86, 176, 216))
    for i in range(5):
        G.line([(92 + i * 26, 170), (92 + i * 26, 232)], C["plank"], width=1.4)
    G.line([(78, 196), (222, 196)], C["wood_light"], width=2.0)
    anchors["steam"] = (150.0, 168.0)
    # floating tray with two cold ones
    G.rect(132, 190, 178, 200, C["wood_light"])
    G.rect(132, 190, 178, 193, C["hi"] if "hi" in C else C["wood_hi"])
    G.rect(140, 180, 146, 194, C["bottle_brown"])
    G.rect(148, 182, 154, 194, C["bottle_green"])
    G.rect(0, 252, 300, 284, C["wood_dark"])
    for x in range(0, 304, 22):
        G.rect(x, 256, x + 1.4, 284, C["plank"])
    slots = [
        {"kind": "husky", "x": 110.0, "y": 258.0},
        {"kind": "cat", "x": 196.0, "y": 250.0},
        {"kind": "owl", "x": 244.0, "y": 264.0, "scale": 0.84},
        {"kind": "puppies", "x": 34.0, "y": 276.0, "scale": 0.8},
        {"kind": "puppy_extra", "x": 56.0, "y": 278.0, "scale": 0.74},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 228, "y": 244, "tone": "brown"}, {"x": 240, "y": 246, "tone": "can_green", "can": True},
        {"x": 20, "y": 248, "tone": "green"}, {"x": 270, "y": 276, "tone": "brown", "lie": True},
    ], anchors)
    # steam wisps drawn into the plate
    for i in range(6):
        sx = 120 + i * 13
        sy = 158 - (i % 3) * 6
        G.ellipse(sx - 7, sy - 4, sx + 7, sy + 4, (210, 228, 238))


def _scene_snow_fight(G, pal, rng, plan, anchors) -> None:
    S._gradient(G, pal["sky"], 0, 190)
    _orb(G, pal, 248.0, 68.0, 20.0, plan["face"], True)
    anchors["face"] = {"cx": 248.0, "cy": 68.0, "r": 20.0, "day": True}
    for (x0, x1, y0, h) in ((18, 82, 58, 6), (112, 160, 88, 5), (184, 226, 44, 4)):
        G.ellipse(x0, y0, x1, y0 + h, pal["cloud"])
        G.ellipse(x0 + 6, y0 - 2, x1 - 8, y0 + h - 2, pal["cloud_hi"])
    _pine_row(G, pal, rng, y=196, count=8, h=50, snowy=True)
    _snow_ground(G, pal, rng, top=190)
    anchors["snow"] = (0, 188, 300, 284)
    # snow fort on the right
    for row in range(3):
        for i in range(4):
            x = 226 + i * 17 + (row % 2) * 8
            y = 246 - row * 13
            G.ellipse(x, y, x + 20, y + 15, (242, 246, 253))
            G.ellipse(x + 2, y + 9, x + 20, y + 15, (204, 216, 236))
    # snowman far left
    G.disc(32, 236, 17, (244, 248, 254))
    G.disc(32, 214, 12, (244, 248, 254))
    G.disc(28, 211, 1.8, C["nose"])
    G.disc(36, 211, 1.8, C["nose"])
    G.poly([(32, 216), (44, 220), (32, 222)], fill=C["orange"])
    G.rect(22, 200, 42, 203, C["hat_r"])
    G.rect(26, 190, 38, 202, C["hat_r"])
    # snowballs in flight (static marks; animation adds moving ones)
    for (x, y) in ((110, 176), (150, 156), (188, 144), (206, 196)):
        G.disc(x, y, 4.0, (250, 252, 255))
    slots = [
        {"kind": "puppies", "x": 122.0, "y": 254.0, "scale": 0.92},
        {"kind": "puppy_extra", "x": 102.0, "y": 268.0, "scale": 0.84},
        {"kind": "puppy_extra", "x": 144.0, "y": 274.0, "scale": 0.82},
        {"kind": "husky", "x": 202.0, "y": 254.0, "scale": 0.88},
        {"kind": "cat", "x": 62.0, "y": 256.0},
        {"kind": "owl", "x": 250.0, "y": 242.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 76, "y": 280, "tone": "brown"}, {"x": 88, "y": 280, "tone": "can_green", "can": True},
        {"x": 188, "y": 282, "tone": "green"}, {"x": 214, "y": 282, "tone": "brown", "lie": True},
    ], anchors)


def _scene_ice_swim(G, pal, rng, plan, anchors) -> None:
    """Frozen lake with a dark ice-swimming hole, wooden ladder and steam."""
    S._gradient(G, pal["sky"], 0, 176)
    S._stars(G, pal, rng, horizon=160, count=95)
    _orb(G, pal, 246.0, 64.0, 20.0, plan["face"], False)
    anchors["face"] = {"cx": 246.0, "cy": 64.0, "r": 20.0, "day": False}
    _pine_row(G, pal, rng, y=180, count=8, h=46, snowy=True)
    _snow_ground(G, pal, rng, top=176)
    G.rect(0, 184, 300, 212, (222, 228, 238))
    # dark open water hole left of center
    G.ellipse(38, 184, 168, 252, (24, 46, 76))
    G.ellipse(44, 188, 162, 246, (16, 34, 60))
    G.ellipse(54, 192, 150, 216, (34, 74, 108))
    # wooden ladder going into the hole
    G.rect(150, 170, 158, 238, C["wood_dark"])
    G.rect(170, 170, 178, 238, C["wood_dark"])
    for y in range(180, 232, 12):
        G.rect(152, y, 176, y + 4, C["wood_light"])
    # snow bank and a towel bench on the right
    G.rect(190, 206, 300, 284, (238, 242, 250))
    G.rect(206, 210, 278, 218, C["wood"])
    G.rect(212, 218, 218, 246, C["wood_dark"])
    G.rect(266, 218, 272, 246, C["wood_dark"])
    anchors["steam"] = (104.0, 190.0)
    slots = [
        {"kind": "husky", "x": 86.0, "y": 270.0},
        {"kind": "owl", "x": 232.0, "y": 262.0, "scale": 0.9},
        {"kind": "puppies", "x": 56.0, "y": 278.0, "scale": 0.82},
        {"kind": "puppy_extra", "x": 270.0, "y": 280.0, "scale": 0.76},
        {"kind": "cat", "x": 196.0, "y": 280.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 192, "y": 208, "tone": "brown"}, {"x": 202, "y": 208, "tone": "can_green", "can": True},
        {"x": 282, "y": 280, "tone": "green"},
    ], anchors)
    for i in range(5):
        G.ellipse(78 + i * 12, 176 - (i % 2) * 8, 92 + i * 12, 186 - (i % 2) * 8, (214, 230, 240))


def _scene_ice_rink(G, pal, rng, plan, anchors) -> None:
    """Frozen lake turned into an ice rink with string lights and a bench."""
    S._gradient(G, pal["sky"], 0, 168)
    S._stars(G, pal, rng, horizon=154, count=80)
    _orb(G, pal, 52.0, 62.0, 20.0, plan["face"], False)
    anchors["face"] = {"cx": 52.0, "cy": 62.0, "r": 20.0, "day": False}
    _pine_row(G, pal, rng, y=170, count=9, h=44, snowy=True)
    _snow_ground(G, pal, rng, top=164)
    # ice sheet across the lower middle
    G.ellipse(18, 186, 284, 282, (170, 210, 236))
    G.ellipse(30, 192, 272, 268, (206, 232, 248))
    for x in (80, 150, 220):
        G.line([(x, 196), (x - 24, 262)], (238, 248, 255), width=1.5)
    # string lights across the top
    for i in range(13):
        x = 20 + i * 21
        y = 96 + (10 if i % 2 else 0)
        G.rect(x - 1, y, x + 2, y + 3, (255, 220, 120) if i % 3 else (255, 140, 170))
        G.line([(x, y), (x + 21, 96 + (0 if i % 2 else 10))], (40, 34, 48), width=1.0)
    # bench on the left and a small kiosk on the right
    G.rect(16, 226, 86, 236, C["wood"])
    G.rect(22, 236, 28, 266, C["wood_dark"])
    G.rect(74, 236, 80, 266, C["wood_dark"])
    G.rect(238, 150, 296, 222, C["wood_dark"])
    G.poly([(232, 152), (267, 130), (300, 150)], fill=C["roof"])
    G.rect(250, 172, 282, 206, C["frame"])
    G.rect(253, 175, 279, 203, C["window"])
    slots = [
        {"kind": "puppies", "x": 128.0, "y": 258.0, "scale": 0.95},
        {"kind": "puppy_extra", "x": 158.0, "y": 270.0, "scale": 0.86},
        {"kind": "husky", "x": 208.0, "y": 264.0, "scale": 0.9},
        {"kind": "cat", "x": 62.0, "y": 252.0},
        {"kind": "owl", "x": 252.0, "y": 250.0, "scale": 0.88},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 46, "y": 226, "tone": "can_green", "can": True}, {"x": 96, "y": 266, "tone": "brown"},
        {"x": 228, "y": 272, "tone": "brown", "lie": True},
    ], anchors)


def _scene_sauna_ferry(G, pal, rng, plan, anchors) -> None:
    """Sauna ferry boat on the lake at night: deck rail, cabin and water."""
    S._gradient(G, pal["sky"], 0, 178)
    S._stars(G, pal, rng, horizon=166, count=95)
    _orb(G, pal, 250.0, 62.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 250.0, "cy": 62.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=176, count=8, h=42)
    _water(G, pal, rng, top=176, bottom=284)
    # boat hull across the middle
    G.poly([(14, 222), (286, 222), (260, 258), (40, 258)], fill=C["wood_dark"])
    G.poly([(22, 224), (278, 224), (264, 240), (36, 240)], fill=C["wood"])
    # deck cabin with warm windows on the right
    G.rect(188, 148, 262, 224, C["wood"])
    for y in range(154, 224, 7):
        G.rect(188, y, 262, y + 1.0, C["plank"])
    G.rect(178, 142, 272, 152, C["roof"])
    G.rect(198, 170, 216, 196, C["frame"])
    G.rect(200, 172, 214, 194, C["window"])
    G.rect(228, 170, 246, 196, C["frame"])
    G.rect(230, 172, 244, 194, C["window"])
    anchors["window"] = (198, 170, 246, 196)
    anchors["smoke"] = (220.0, 130.0)
    # railing on the left deck
    G.rect(30, 192, 164, 197, C["wood_light"])
    for x in (38, 78, 118, 158):
        G.rect(x, 192, x + 4, 226, C["wood"])
    slots = [
        {"kind": "husky", "x": 96.0, "y": 228.0, "scale": 0.86},
        {"kind": "owl", "x": 156.0, "y": 214.0, "scale": 0.84},
        {"kind": "puppies", "x": 52.0, "y": 224.0, "scale": 0.78},
        {"kind": "puppy_extra", "x": 132.0, "y": 238.0, "scale": 0.74},
        {"kind": "cat", "x": 240.0, "y": 226.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 74, "y": 224, "tone": "brown"}, {"x": 180, "y": 228, "tone": "green"},
        {"x": 210, "y": 226, "tone": "can_green", "can": True},
    ], anchors)


def _scene_snow_castle(G, pal, rng, plan, anchors) -> None:
    """Snow castle with three brick towers and flags under the moon."""
    S._gradient(G, pal["sky"], 0, 184)
    S._stars(G, pal, rng, horizon=166, count=95)
    _orb(G, pal, 244.0, 60.0, 20.0, plan["face"], False)
    anchors["face"] = {"cx": 244.0, "cy": 60.0, "r": 20.0, "day": False}
    _pine_row(G, pal, rng, y=188, count=9, h=46, snowy=True)
    _snow_ground(G, pal, rng, top=184)
    # central gate and two side towers made of snow blocks
    for (x0, x1, top) in ((56, 112, 132), (188, 244, 132), (108, 192, 160)):
        for row in range(top, 244, 12):
            off = (row // 12 % 2) * 8
            for bx in range(x0 - 8 + off, x1, 20):
                G.rect(bx, row, min(x1, bx + 18), row + 11, (236, 242, 252))
                G.rect(bx, row + 8, min(x1, bx + 18), row + 11, (200, 214, 236))
        # battlements
        for bx in range(x0 - 4, x1 + 2, 16):
            G.rect(bx, top - 8, bx + 9, top, (242, 246, 253))
    # flags
    for x, top in ((84, 112), (216, 112), (150, 140)):
        G.rect(x - 1, top, x + 2, top - 28, C["wood_dark"])
        G.poly([(x + 1, top - 28), (x + 20, top - 22), (x + 1, top - 16)], fill=(220, 70, 96))
    # arched dark gate
    G.ellipse(134, 226, 166, 258, (38, 48, 72))
    G.rect(134, 242, 166, 258, (38, 48, 72))
    slots = [
        {"kind": "puppies", "x": 88.0, "y": 266.0, "scale": 0.94},
        {"kind": "puppy_extra", "x": 212.0, "y": 270.0, "scale": 0.86},
        {"kind": "husky", "x": 152.0, "y": 270.0, "scale": 0.88},
        {"kind": "cat", "x": 40.0, "y": 266.0},
        {"kind": "owl", "x": 262.0, "y": 262.0, "scale": 0.88},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 112, "y": 282, "tone": "brown"}, {"x": 184, "y": 282, "tone": "can_green", "can": True},
        {"x": 236, "y": 282, "tone": "green", "lie": True},
    ], anchors)


def _scene_frozen_falls(G, pal, rng, plan, anchors) -> None:
    """Frozen waterfall on an ice cliff with snow and pines at night."""
    S._gradient(G, pal["sky"], 0, 176)
    S._stars(G, pal, rng, horizon=160, count=90)
    _orb(G, pal, 246.0, 64.0, 20.0, plan["face"], False)
    anchors["face"] = {"cx": 246.0, "cy": 64.0, "r": 20.0, "day": False}
    _pine_row(G, pal, rng, y=184, count=7, h=46, snowy=True)
    _snow_ground(G, pal, rng, top=184)
    # rock cliff across the middle
    G.poly([(34, 196), (48, 92), (130, 76), (214, 98), (228, 196)], fill=(52, 66, 96))
    G.poly([(44, 186), (58, 98), (126, 84), (204, 104), (214, 186)], fill=(72, 88, 120))
    # frozen waterfall: blue-white ice column from the top lip to the pool
    G.poly([(108, 96), (150, 92), (156, 220), (100, 220)], fill=(120, 176, 214))
    G.poly([(116, 100), (144, 98), (148, 214), (112, 214)], fill=(196, 228, 246))
    for i in range(5):
        x = 116 + i * 6
        G.line([(x, 104 + i * 4), (x, 200 - i * 6)], (228, 244, 253), width=1.4)
    # icy pool at the bottom and ice spikes
    G.ellipse(80, 206, 178, 244, (150, 200, 228))
    G.ellipse(90, 212, 168, 236, (206, 234, 248))
    for x, top in ((82, 200), (96, 194), (160, 194), (176, 200)):
        G.poly([(x, 210), (x + 7, top), (x + 14, 210)], fill=(208, 234, 248))
    slots = [
        {"kind": "owl", "x": 62.0, "y": 266.0, "scale": 0.94},
        {"kind": "husky", "x": 136.0, "y": 268.0, "scale": 0.9},
        {"kind": "puppies", "x": 208.0, "y": 272.0, "scale": 0.86},
        {"kind": "puppy_extra", "x": 234.0, "y": 278.0, "scale": 0.78},
        {"kind": "cat", "x": 264.0, "y": 264.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 102, "y": 252, "tone": "brown"}, {"x": 176, "y": 256, "tone": "can_green", "can": True},
        {"x": 42, "y": 278, "tone": "green"},
    ], anchors)


def _scene_sauna_tent(G, pal, rng, plan, anchors) -> None:
    """Conical sauna tent in the snow with a glowing door and chimney smoke."""
    S._gradient(G, pal["sky"], 0, 182)
    S._stars(G, pal, rng, horizon=164, count=100)
    _orb(G, pal, 56.0, 64.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 56.0, "cy": 64.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=186, count=9, h=48, snowy=True)
    _snow_ground(G, pal, rng, top=186)
    # smoke rising left of the tent
    anchors["smoke"] = (150.0, 84.0)
    # big conical tent in the center
    G.poly([(74, 240), (150, 96), (228, 240)], fill=(96, 68, 48))
    G.poly([(88, 236), (150, 108), (214, 236)], fill=C["wood"])
    G.poly([(112, 236), (150, 140), (188, 236)], fill=C["wood_light"])
    # seam lines and snow cap
    G.line([(150, 96), (150, 240)], C["wood_dark"], width=1.5)
    G.poly([(128, 130), (150, 96), (172, 130), (162, 122), (150, 134), (138, 122)], fill=(236, 242, 252))
    # glowing open door
    G.poly([(132, 240), (168, 240), (156, 190), (144, 190)], fill=(28, 22, 34))
    G.poly([(136, 238), (164, 238), (155, 194), (145, 194)], fill=(255, 190, 90))
    anchors["window"] = (136, 194, 164, 238)
    # log pile right and smoke stack pipe on top
    G.rect(236, 224, 286, 232, C["wood"])
    G.rect(236, 234, 286, 242, C["wood"])
    G.rect(236, 244, 286, 252, C["wood_dark"])
    G.rect(146, 88, 154, 100, (72, 76, 92))
    slots = [
        {"kind": "husky", "x": 96.0, "y": 270.0},
        {"kind": "cat", "x": 186.0, "y": 266.0},
        {"kind": "owl", "x": 242.0, "y": 270.0, "scale": 0.9},
        {"kind": "puppies", "x": 30.0, "y": 278.0, "scale": 0.82},
        {"kind": "puppy_extra", "x": 54.0, "y": 280.0, "scale": 0.76},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 204, "y": 282, "tone": "brown"}, {"x": 222, "y": 282, "tone": "can_green", "can": True},
        {"x": 118, "y": 282, "tone": "green"},
    ], anchors)


def _scene_moon_bike(G, pal, rng, plan, anchors) -> None:
    """Fatbike on a snowy trail under a big drinking moon."""
    S._gradient(G, pal["sky"], 0, 178)
    S._stars(G, pal, rng, horizon=162, count=95)
    _orb(G, pal, 242.0, 84.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 242.0, "cy": 84.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=182, count=8, h=46, snowy=True)
    _snow_ground(G, pal, rng, top=182)
    # snowy trail curved across the lower half
    G.poly([(0, 244), (118, 226), (236, 250), (300, 238), (300, 284), (0, 284)], fill=(214, 224, 240))
    for x in range(20, 300, 36):
        G.ellipse(x, 258 + (x % 24) // 3, x + 18, 262 + (x % 24) // 3, (232, 238, 248))
    # fatbike on the trail: two wide tires, frame and handlebar
    for cx, cy in ((104, 236), (196, 236)):
        G.ellipse(cx - 26, cy - 26, cx + 26, cy + 26, (26, 30, 42))
        G.ellipse(cx - 17, cy - 17, cx + 17, cy + 17, (76, 96, 128))
        G.ellipse(cx - 9, cy - 9, cx + 9, cy + 9, (176, 198, 226))
    G.line([(104, 236), (136, 196)], (220, 72, 92), width=4.0)
    G.line([(136, 196), (180, 198)], (220, 72, 92), width=4.0)
    G.line([(180, 198), (196, 236)], (220, 72, 92), width=4.0)
    G.line([(136, 196), (156, 230), (180, 198)], (220, 72, 92), width=3.0)
    G.line([(180, 198), (174, 178)], C["wood_dark"], width=3.0)
    G.rect(160, 174, 188, 180, C["wood_dark"])
    G.rect(126, 188, 142, 194, C["shadow"])
    slots = [
        {"kind": "husky", "x": 62.0, "y": 276.0, "scale": 0.9},
        {"kind": "owl", "x": 238.0, "y": 270.0, "scale": 0.88},
        {"kind": "puppies", "x": 154.0, "y": 278.0, "scale": 0.86},
        {"kind": "puppy_extra", "x": 180.0, "y": 282.0, "scale": 0.78},
        {"kind": "cat", "x": 268.0, "y": 282.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 126, "y": 264, "tone": "brown"}, {"x": 210, "y": 264, "tone": "can_green", "can": True},
    ], anchors)


def _scene_winter_market(G, pal, rng, plan, anchors) -> None:
    """Winter market with two glowing stalls, awnings and string lights."""
    S._gradient(G, pal["sky"], 0, 176)
    S._stars(G, pal, rng, horizon=160, count=95)
    _orb(G, pal, 250.0, 82.0, 20.0, plan["face"], False)
    anchors["face"] = {"cx": 250.0, "cy": 82.0, "r": 20.0, "day": False}
    _pine_row(G, pal, rng, y=182, count=8, h=46)
    # snowy street
    G.rect(0, 184, 300, 284, (222, 230, 242))
    for x in range(12, 300, 44):
        G.ellipse(x, 198, x + 30, 204, (240, 244, 252))
    # two stalls with striped awnings
    for x0, x1, top, c1, c2 in ((22, 118, 148, (206, 64, 82), (244, 238, 226)),
                                (160, 262, 136, (46, 128, 176), (244, 238, 226))):
        G.rect(x0, top + 24, x1, 230, C["wood"])
        for y in range(top + 30, 230, 8):
            G.rect(x0, y, x1, y + 1.0, C["plank"])
        for i in range(6):
            ax = x0 - 8 + i * ((x1 - x0 + 16) // 6)
            G.poly([(ax, top + 26), (ax + (x1 - x0 + 16) // 6, top + 26),
                    (ax + (x1 - x0 + 16) // 12, top)], fill=c1 if i % 2 else c2)
        G.rect(x0 + 12, top + 42, x1 - 12, top + 74, (255, 208, 120))
        G.rect(x0, 228, x1, 236, C["wood_dark"])
    anchors["window"] = (34, 190, 106, 222)
    # string lights between stalls and posts
    for i in range(12):
        x = 14 + i * 24
        y = 92 + (8 if i % 2 else 0)
        G.rect(x - 1, y, x + 2, y + 3, (255, 224, 130) if i % 2 else (255, 150, 178))
    G.rect(138, 116, 142, 236, C["wood_dark"])
    slots = [
        {"kind": "cat", "x": 52.0, "y": 262.0},
        {"kind": "owl", "x": 92.0, "y": 252.0, "scale": 0.86},
        {"kind": "puppies", "x": 176.0, "y": 264.0, "scale": 0.92},
        {"kind": "puppy_extra", "x": 202.0, "y": 276.0, "scale": 0.84},
        {"kind": "husky", "x": 258.0, "y": 268.0, "scale": 0.88},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 70, "y": 234, "tone": "can_green", "can": True}, {"x": 114, "y": 236, "tone": "brown"},
        {"x": 236, "y": 238, "tone": "brown"}, {"x": 152, "y": 280, "tone": "green"},
    ], anchors)


def _scene_sauna_tram(G, pal, rng, plan, anchors) -> None:
    """Old wooden tram sauna on snowy rails at night, warm windows glowing."""
    S._gradient(G, pal["sky"], 0, 176)
    S._stars(G, pal, rng, horizon=160, count=95)
    _orb(G, pal, 52.0, 84.0, 21.0, plan["face"], False)
    anchors["face"] = {"cx": 52.0, "cy": 84.0, "r": 21.0, "day": False}
    _pine_row(G, pal, rng, y=182, count=8, h=44, snowy=True)
    _snow_ground(G, pal, rng, top=180)
    # rails in the snow
    G.line([(0, 256), (300, 244)], (60, 66, 86), width=3.0)
    G.line([(0, 268), (300, 256)], (60, 66, 86), width=3.0)
    for x in range(10, 300, 22):
        y = 262 - int(x * 12 / 300)
        G.rect(x, y - 4, x + 5, y + 12, C["wood_dark"])
    # tram body
    G.rect(28, 118, 272, 240, C["wood"])
    for y in range(128, 240, 7):
        G.rect(28, y, 272, y + 1.0, C["plank"])
    G.rect(20, 110, 280, 128, (72, 54, 46))
    G.rect(20, 110, 280, 114, C["roof_light"])
    # three warm windows
    for x0 in (48, 112, 176):
        G.rect(x0, 140, x0 + 48, 190, C["frame"])
        G.rect(x0 + 4, 144, x0 + 44, 186, C["window"])
        G.line([(x0 + 24, 144), (x0 + 24, 186)], C["frame"], width=1.5)
    anchors["window"] = (48, 140, 224, 190)
    # headlight on the right and a trolley pole
    G.disc(268, 150, 8, (255, 232, 150))
    G.disc(268, 150, 4, (255, 250, 220))
    G.line([(150, 110), (176, 72)], C["wood_dark"], width=2.5)
    anchors["smoke"] = (150.0, 66.0)
    # small stop sign on the left
    G.rect(6, 196, 10, 254, C["wood_dark"])
    G.rect(0, 188, 20, 198, C["bubble"])
    slots = [
        {"kind": "husky", "x": 76.0, "y": 268.0, "scale": 0.86},
        {"kind": "owl", "x": 132.0, "y": 258.0, "scale": 0.84},
        {"kind": "puppies", "x": 192.0, "y": 268.0, "scale": 0.86},
        {"kind": "puppy_extra", "x": 220.0, "y": 276.0, "scale": 0.78},
        {"kind": "cat", "x": 36.0, "y": 268.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 96, "y": 252, "tone": "brown"}, {"x": 168, "y": 256, "tone": "can_green", "can": True},
        {"x": 246, "y": 250, "tone": "green"},
    ], anchors)


def _scene_lake_swing(G, pal, rng, plan, anchors) -> None:
    """Lakeside wooden swing hanging from a pine under the midnight sun."""
    S._gradient(G, pal["sky"], 0, 174)
    _orb(G, pal, 150.0, 96.0, 26.0, plan["face"], True)
    anchors["face"] = {"cx": 150.0, "cy": 96.0, "r": 26.0, "day": True}
    for (x0, x1, y0, h) in ((16, 76, 56, 6), (206, 268, 48, 6)):
        G.ellipse(x0, y0, x1, y0 + h, pal["cloud"])
        G.ellipse(x0 + 6, y0 - 2, x1 - 8, y0 + h - 2, pal["cloud_hi"])
    _pine_row(G, pal, rng, y=176, count=8, h=46)
    _water(G, pal, rng, top=174, bottom=244)
    # grass shore in the foreground
    G.rect(0, 238, 300, 284, C["wood_dark"])
    G.rect(0, 238, 300, 250, (54, 104, 70))
    for x in range(8, 300, 18):
        G.line([(x, 248), (x + 4, 236)], (80, 140, 88), width=1.3)
    # big pine on the left with a branch for the swing
    G.rect(42, 120, 54, 264, C["wood_dark"])
    G.poly([(20, 168), (48, 108), (78, 168)], fill=(30, 62, 54))
    G.poly([(26, 138), (48, 88), (72, 138)], fill=(38, 78, 64))
    G.line([(48, 138), (186, 132)], C["wood_dark"], width=5.0)
    # swing ropes and wooden seat
    G.line([(128, 134), (124, 226)], (210, 196, 150), width=1.8)
    G.line([(174, 134), (178, 226)], (210, 196, 150), width=1.8)
    G.rect(114, 224, 188, 234, C["wood"])
    G.rect(114, 224, 188, 227, C["wood_light"])
    anchors["steam"] = (150.0, 176.0)
    slots = [
        {"kind": "husky", "x": 104.0, "y": 274.0, "scale": 0.9},
        {"kind": "cat", "x": 196.0, "y": 270.0},
        {"kind": "owl", "x": 242.0, "y": 260.0, "scale": 0.88},
        {"kind": "puppies", "x": 152.0, "y": 278.0, "scale": 0.84},
        {"kind": "puppy_extra", "x": 276.0, "y": 280.0, "scale": 0.76},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 86, "y": 270, "tone": "brown"}, {"x": 214, "y": 274, "tone": "can_green", "can": True},
        {"x": 140, "y": 282, "tone": "green"},
    ], anchors)


def _scene_jalka_kylpy(G, pal, rng, plan, anchors) -> None:
    """Sauna inside: owl drinking in a leg-bath tub, cat asleep on the lauteet,
    moon puking in the window and steam rising off the sauna rocks."""
    G.rect(0, 0, 300, 284, C["wood"])
    for y in range(0, 284, 9):
        G.rect(0, y, 300, y + 1.4, C["plank"])
        G.rect(0, y + 1.4, 300, y + 3.0, _mix(C["wood"], C["wood_light"], 0.22))
    G.rect(0, 246, 300, 284, C["wood_dark"])
    for x in range(0, 300, 24):
        G.rect(x, 246, x + 1.4, 284, C["plank"])
    # window with night sky and the puking moon (upper right)
    wx0, wy0, wx1, wy1 = 190, 24, 284, 118
    G.rect(wx0 - 6, wy0 - 6, wx1 + 6, wy1 + 6, C["wood_dark"])
    G.rect(wx0, wy0, wx1, wy1, (20, 28, 60))
    G.rect(wx0 + 2, wy0 + 2, wx1 - 2, wy1 - 2, (26, 36, 78))
    for _ in range(11):
        sx = rng.uniform(wx0 + 6, wx1 - 6)
        sy = rng.uniform(wy0 + 5, wy1 - 8)
        G.rect(sx, sy, sx + 1.6, sy + 1.6, (226, 230, 250))
    G.rect((wx0 + wx1) / 2 - 1.6, wy0, (wx0 + wx1) / 2 + 1.6, wy1, C["wood_dark"])
    G.rect(wx0, (wy0 + wy1) / 2 - 1.6, wx1, (wy0 + wy1) / 2 + 1.6, C["wood_dark"])
    cx, cy, r = 237.0, 60.0, 19.0
    _orb(G, pal, cx, cy, r, plan["face"], False)
    anchors["face"] = {"cx": cx, "cy": cy, "r": r, "day": False}
    anchors["window"] = (wx0, wy0, wx1, wy1)
    # queasy open mouth and a green puke stream down the window
    G.ellipse(cx - 1, cy + 2, cx + 9, cy + 11, (34, 22, 40))
    G.ellipse(cx + 1.4, cy + 4, cx + 7.2, cy + 9.2, (70, 34, 46))
    stream = [(cx + 5, cy + 9), (cx + 11, cy + 17), (cx + 3, cy + 26), (cx + 9, cy + 35)]
    for i in range(len(stream) - 1):
        G.line([stream[i], stream[i + 1]], (170, 220, 78), width=6.0 - i * 0.6)
        G.line([stream[i], stream[i + 1]], (222, 246, 144), width=2.2)
    for (px, py, pr) in ((cx + 10, cy + 15, 3.4), (cx + 2, cy + 24, 3.0),
                         (cx + 9, cy + 34, 3.8), (cx + 15, cy + 41, 2.6),
                         (cx - 1, cy + 41, 2.4), (cx + 6, cy + 47, 2.8)):
        G.disc(px, py, pr, (194, 232, 102))
        G.disc(px - 0.8, py - 0.8, pr * 0.45, (244, 252, 190))
    # green puddle on the window sill
    G.ellipse(cx - 8, cy + 53, cx + 24, cy + 58, (150, 200, 74))
    G.ellipse(cx - 4, cy + 54, cx + 18, cy + 56.5, (196, 232, 106))
    # lauteet (two-level benches) on the left wall
    for (x0, y0, x1, y1) in ((12, 160, 152, 172), (18, 186, 146, 197)):
        G.rect(x0, y0, x1, y1, C["wood_light"])
        G.rect(x0, y1 - 3, x1, y1, C["wood_dark"])
        for lx in (x0 + 10, x1 - 16):
            G.rect(lx, y1, lx + 6, y1 + 28, C["wood_dark"])
    for yy in (164, 168, 190, 194):
        G.rect(14, yy, 150, yy + 1, _mix(C["wood_light"], C["plank"], 0.5))
    # napping grey cat curled on the top bench (right side, clear of the steam)
    bx, by = 108.0, 160.0
    G.ellipse(bx - 24, by - 13, bx + 26, by + 7, (88, 92, 108))
    G.ellipse(bx - 20, by - 12, bx + 22, by + 3, (122, 126, 144))
    G.disc(bx - 18, by - 3, 10.5, (112, 116, 134))
    G.poly([(bx - 27, by - 9), (bx - 23, by - 21), (bx - 16, by - 11)], fill=(112, 116, 134))
    G.poly([(bx - 12, by - 11), (bx - 6, by - 21), (bx - 3, by - 8)], fill=(112, 116, 134))
    G.poly([(bx - 25, by - 11), (bx - 23, by - 17), (bx - 19, by - 11)], fill=(240, 170, 178))
    G.poly([(bx - 9, by - 12), (bx - 6, by - 17), (bx - 4, by - 10)], fill=(240, 170, 178))
    G.line([(bx - 23, by - 2), (bx - 20, by)], (40, 34, 48), width=1.4)
    G.line([(bx - 16, by - 1), (bx - 13, by - 3)], (40, 34, 48), width=1.4)
    G.disc(bx - 18, by + 2, 1.5, (240, 170, 178))
    G.line([(bx + 21, by - 2), (bx + 30, by + 1), (bx + 24, by + 5)], (92, 96, 112), width=3.2)
    G.ellipse(bx - 8, by + 1, bx + 6, by + 7, (132, 136, 154))
    anchors["characters"].append({"kind": "cat", "box": (bx - 30, by - 24, bx + 32, by + 8), "phase": 0.0})
    # sauna stove with glowing rocks (bottom left) and steam rising
    G.rect(28, 222, 96, 266, C["stone_dark"])
    G.rect(32, 226, 92, 262, C["stone"])
    for i in range(6):
        sx = 38 + i * 9
        G.disc(sx, 222 - (i % 2) * 3, 7.5, C["stone_dark"])
        G.disc(sx - 0.8, 220.5 - (i % 2) * 3, 6.0, (232, 116, 54) if i % 2 else (250, 172, 80))
        G.disc(sx - 1.6, 219.0 - (i % 2) * 3, 2.2, (255, 226, 140))
    G.rect(48, 240, 76, 254, C["shadow"])
    G.rect(52, 242, 72, 252, (240, 120, 50))
    anchors["fire"] = {"cx": 62.0, "cy": 228.0, "r": 42.0}
    anchors["steam"] = (62.0, 202.0)
    for i in range(11):
        px = 38 + (i * 3) % 15 + rng.uniform(-2, 2)
        py = 198 - i * 10 + rng.uniform(-2, 2)
        rr = 4.0 + (i % 3) * 1.2
        G.disc(px, py, rr + 1.2, (176, 160, 152))
        G.disc(px - 0.8, py - 0.8, rr, (234, 226, 222))
    # owl in the wooden leg-bath tub, bottle at its wing, legs in the water
    ox, ob = 204.0, 220.0
    G.ellipse(172, 226, 240, 232, (176, 138, 82))
    S._owl(G, ox, ob, rng, int(plan.get("level") or 2), asleep=False, scale=1.25)
    S.draw_bottle(G, 236, 214, h=19.0, tone="brown")
    G.line([(226, 196), (238, 204)], (150, 100, 52), width=3.4)
    G.ellipse(172, 226, 240, 258, (58, 122, 158))
    G.ellipse(176, 228, 236, 253, (86, 158, 190))
    for i in range(5):
        rx = 182 + i * 9
        G.line([(rx, 238 + (i % 2) * 3), (rx + 6, 238 + (i % 2) * 3)], (176, 216, 228), width=1.2)
    for lx, fx in ((196.0, 194.0), (212.0, 216.0)):
        G.line([(lx, 222), (fx, 242)], (226, 132, 48), width=4.2)
        G.line([(lx - 0.6, 222), (fx - 0.6, 241)], (250, 170, 72), width=1.4)
        for toe in (-5.0, 0.0, 5.0):
            G.ellipse(fx + toe - 3, 241, fx + toe + 3, 248, (236, 140, 52))
            G.ellipse(fx + toe - 2, 242, fx + toe + 2, 246, (252, 180, 84))
    for (rx, ry) in ((192, 245), (222, 249), (206, 236)):
        G.ellipse(rx - 10, ry - 2.4, rx + 10, ry + 2.4, (120, 184, 208))
    G.rect(166, 232, 250, 270, (150, 104, 58))
    G.rect(166, 232, 250, 238, (198, 154, 92))
    for x in range(172, 250, 9):
        G.rect(x, 235, x + 1.4, 270, (104, 70, 42))
    for yy in (245, 260):
        G.rect(166, yy, 250, yy + 3, (150, 154, 168))
        G.rect(168, yy + 0.7, 248, yy + 1.4, (208, 212, 224))
    G.rect(160, 242, 170, 247, (120, 82, 48))
    G.rect(246, 242, 256, 247, (120, 82, 48))
    anchors["characters"].append({"kind": "owl", "box": (178, 174, 232, 250), "phase": 1.1})
    anchors["owl_tub"] = (166, 222, 250, 270)
    _bottles(G, [{"x": 262, "y": 268, "tone": "green"}], anchors)


def _scene_pixel_paradise(G, pal, rng, plan, anchors) -> None:
    """Pixel paradise dance floor: giant speakers, checker light floor, disco ball,
    owl DJ scratching turntables, moon with lasers and the whole pack dancing."""
    S._gradient(G, pal["sky"], 0, 190)
    S._stars(G, pal, rng, horizon=176, count=95)
    cx, cy, r = 246.0, 62.0, 22.0
    _orb(G, pal, cx, cy, r, plan["face"], False)
    anchors["face"] = {"cx": cx, "cy": cy, "r": r, "day": False}
    # laser beams from the disco ball and the moon side
    for i, col in enumerate(((90, 230, 255), (255, 110, 210), (255, 230, 120))):
        G.line([(38, 62), (150 + i * 34, 178)], _mix(col, (24, 18, 48), 0.35), width=1.8)
        G.line([(260, 86), (80 + i * 40, 180)], _mix(col, (24, 18, 48), 0.45), width=1.4)
    # pine skyline and a small sauna cabin on the left
    _pine_row(G, pal, rng, y=180, x0=60, x1=250, count=6, h=34)
    _mini_cabin(G, pal, rng, x=52, y=128, w=64, h=42)
    # disco ball hanging at top left
    G.rect(36, 0, 38, 38, (190, 196, 214))
    G.disc(37, 52, 15.5, (62, 66, 96))
    G.disc(37, 52, 13.5, (188, 196, 226))
    for ox, oy, cr in ((-6, -5, 2.4), (4, -7, 2.0), (7, 2, 2.6), (-3, 5, 2.2),
                       (-9, 3, 1.7), (2, 8, 1.8)):
        G.disc(37 + ox, 52 + oy, cr, (250, 252, 255))
    for a in range(0, 360, 45):
        rad = math.radians(a)
        G.line([(37 + math.cos(rad) * 13, 52 + math.sin(rad) * 13),
                (37 + math.cos(rad) * 16, 52 + math.sin(rad) * 16)], (255, 244, 182), width=1.2)
    # checker pixel dance floor with perspective
    G.rect(0, 186, 300, 284, (18, 16, 42))
    rows = [(190, 197), (197, 205), (205, 215), (215, 227), (227, 241), (241, 258), (258, 278), (278, 286)]
    for ri, (y0, y1) in enumerate(rows):
        cols = 10
        tw = 300.0 / cols
        for ci in range(cols):
            x0, x1 = ci * tw, (ci + 1) * tw
            on = (ri + ci) % 2 == 0
            base_c = ((236, 86, 190) if (ri + ci) % 4 < 2 else (64, 218, 240)) if on else (38, 34, 84)
            col = _mix(base_c, (20, 16, 44), 0.34 + 0.03 * ri)
            G.rect(x0, y0, x1, y1, col)
            G.rect(x0, y0, x1, y0 + 1.0, _mix(col, (255, 255, 255), 0.22))
        # bright floor rim
    G.line([(0, 190), (300, 190)], (255, 150, 224), width=2.0)
    G.line([(0, 190), (300, 190)], (76, 232, 250), width=1.0)
    # giant speakers left and right
    for sx, flip in ((4.0, 1.0), (262.0, -1.0)):
        G.rect(sx, 142, sx + 34, 236, (28, 24, 40))
        G.rect(sx + 2, 144, sx + 32, 234, (44, 38, 64))
        for wy, wr in ((168, 12.5), (208, 15.0)):
            G.disc(sx + 17, wy, wr, (18, 16, 30))
            G.disc(sx + 17, wy, wr - 3.0, (82, 74, 118))
            G.disc(sx + 17, wy, wr - 6.0, (28, 24, 46))
            G.disc(sx + 17 + flip * -5, wy - 4, 2.6, (160, 148, 204))
        G.rect(sx + 5, 148, sx + 29, 153, (255, 116, 210))
        G.rect(sx + 8, 150, sx + 26, 151.4, (255, 224, 240))
    anchors["boom"] = True
    # stage riser and DJ booth (owl DJ scratching two turntables)
    G.rect(108, 190, 210, 204, (54, 40, 82))
    G.rect(106, 188, 212, 193, (120, 82, 166))
    G.rect(122, 170, 196, 190, (40, 34, 60))
    G.rect(126, 173, 192, 188, (70, 56, 96))
    ox, ob = 158.0, 176.0
    S._owl(G, ox, ob, rng, int(plan.get("level") or 2), asleep=False, scale=0.86)
    # headphones on the owl
    G.line([(ox - 16, ob - 30), (ox - 18, ob - 40), (ox, ob - 45), (ox + 18, ob - 40),
            (ox + 16, ob - 30)], (30, 28, 44), width=3.2)
    G.rect(ox - 23, ob - 40, ox - 15, ob - 28, (255, 110, 190))
    G.rect(ox + 15, ob - 40, ox + 23, ob - 28, (255, 110, 190))
    # turntables and mixer on the booth top
    for dx in (128.0, 168.0):
        G.rect(dx, 180, dx + 26, 190, (34, 30, 52))
        G.disc(dx + 13, 180, 12.5, (14, 14, 24))
        G.disc(dx + 13, 180, 10.5, (26, 26, 40))
        G.disc(dx + 13, 180, 4.0, (255, 196, 84) if dx < 150 else (86, 226, 250))
        G.line([(dx + 13, 180), (dx + 22, 174)], (220, 224, 240), width=1.8)
        G.disc(dx + 13, 180, 1.2, (240, 240, 250))
    G.rect(155, 179, 165, 190, (56, 48, 86))
    G.rect(157, 181, 159, 188, (255, 96, 150))
    G.rect(161, 181, 163, 188, (96, 232, 255))
    # owl wing on the left record (scratching)
    G.line([(ox - 14, ob - 14), (134, 177)], (154, 102, 54), width=4.0)
    anchors["characters"].append({"kind": "owl", "box": (ox - 26, ob - 48, ox + 26, ob + 4), "phase": 0.4})
    # equalizer lights under the booth front
    for i in range(12):
        hh = 4 + ((i * 5 + 3) % 8)
        col = (255, 110, 206) if i % 2 else (90, 230, 250)
        G.rect(128 + i * 5, 200 - hh, 131 + i * 5, 200, col)
    # dancers on the floor: husky, cat and the dog pack (all with raised paws)
    floor_plan = dict(plan)
    floor_plan["cast"] = [c for c in (plan.get("cast") or ["husky", "cat", "puppies"])
                          if c != "owl"] or ["husky", "cat", "puppies"]
    slots = [
        {"kind": "husky", "x": 78.0, "y": 268.0},
        {"kind": "cat", "x": 148.0, "y": 268.0},
        {"kind": "puppies", "x": 226.0, "y": 278.0, "scale": 0.82},
        {"kind": "puppy_extra", "x": 254.0, "y": 282.0, "scale": 0.78},
    ]
    _drawn_cast(G, pal, rng, floor_plan, slots, anchors)
    # sparkle confetti on the dance floor
    for _ in range(26):
        px = rng.uniform(8, 288)
        py = rng.uniform(130, 278)
        col = rng.choice([(255, 120, 210), (94, 232, 250), (255, 228, 128), (250, 248, 255)])
        G.rect(px, py, px + 1.8, py + 1.8, col)
    _bottles(G, [
        {"x": 30, "y": 280, "tone": "green"}, {"x": 286, "y": 276, "tone": "brown"},
        {"x": 102, "y": 282, "tone": "can_green", "can": True},
        {"x": 202, "y": 283, "tone": "can_green", "can": True},
    ], anchors)


def _scene_comet_sauna(G, pal, rng, plan, anchors) -> None:
    """Comet sauna: a log sauna riding a glowing comet through deep space, with a
    ringed planet moon, a hot spring pool, storm clouds and floating sauna gear."""
    S._gradient(G, pal["sky"], 0, 214)
    # layered nebula clouds behind the stars
    for (cx, cy, rx, ry, col) in ((58, 74, 96, 46, (30, 16, 62)), (196, 120, 112, 46, (18, 36, 74)),
                                  (118, 46, 76, 32, (44, 22, 80)), (264, 150, 76, 42, (30, 20, 72))):
        for i in range(4):
            G.ellipse(cx - rx + i * 8, cy - ry * 0.62 + i * 4, cx + rx - i * 8, cy + ry * 0.62 - i * 4,
                      _mix(col, pal["sky"][1], 0.20 + 0.22 * i))
    # small spiral galaxy, top left
    for (rx, ry, col) in ((21, 7.5, (62, 50, 118)), (15, 5.4, (92, 78, 156)),
                          (9, 3.4, (146, 128, 206)), (4.2, 2.0, (232, 222, 250))):
        G.ellipse(40 - rx, 66 - ry, 40 + rx, 66 + ry, col)
    S._stars(G, pal, rng, horizon=206, count=180)
    # ringed planet with the drinking face, top right
    pcx, pcy, pr = 236.0, 70.0, 27.0
    G.ellipse(pcx - 48, pcy - 14, pcx + 48, pcy + 14, (58, 98, 152))
    G.ellipse(pcx - 46, pcy - 11.5, pcx + 46, pcy + 11.5, (132, 200, 228))
    G.ellipse(pcx - 34, pcy - 7.5, pcx + 34, pcy + 7.5, (14, 10, 42))
    G.ellipse(pcx - 42, pcy - 9.6, pcx + 42, pcy + 9.6, (96, 162, 206))
    for i in range(10):
        gx = pcx - 40 + i * 8.8
        gy = pcy - 3.0 + 6.0 * (abs(i - 4.5) / 4.5) ** 1.4
        G.rect(gx, gy, gx + 1.3, gy + 1.3, (214, 242, 250))
    pp = dict(pal)
    pp.update({"moon": (128, 220, 218), "moon_shade": (72, 146, 178),
               "moon_light": (196, 246, 240), "moon_deep": (46, 100, 140),
               "moon_crater": (60, 124, 158), "moon_glow": (100, 170, 200),
               "moon_glow2": (70, 112, 160)})
    _orb(G, pp, pcx, pcy, pr, plan["face"], False)
    anchors["face"] = {"cx": pcx, "cy": pcy, "r": pr, "day": False}
    # dark space storm clouds (lightning bolts come from here in the loop)
    for (x0, x1, y0, h, col, hi) in ((198, 302, 112, 13, (24, 18, 54), (52, 44, 96)),
                                     (210, 292, 104, 12, (32, 24, 66), (66, 56, 112)),
                                     (222, 270, 98, 10, (24, 18, 54), (52, 44, 96)),
                                     (0, 66, 96, 12, (24, 18, 54), (52, 44, 96)),
                                     (4, 56, 88, 11, (32, 24, 66), (66, 56, 112))):
        G.ellipse(x0 + 4, y0 + 1, x1, y0 + h + 2, col)
        G.ellipse(x0, y0 + 2, x0 + 16, y0 + h, col)
        G.ellipse(x1 - 16, y0 + 1, x1, y0 + h - 1, col)
        G.ellipse(x0 + 8, y0 - 1, x1 - 8, y0 + h - 2, col)
        G.rect(x0 + 8, y0, x1 - 12, y0 + 1.2, hi)
    anchors["lightning"] = ((238.0, 122.0, 46.0), (34.0, 108.0, 40.0))
    # comet tail sweeping up and left behind the cabin
    for (x0, y0, x1, y1, wd, col) in ((62, 150, 0, 50, 22, (34, 46, 104)),
                                      (54, 160, 0, 66, 16, (40, 92, 146)),
                                      (46, 172, 0, 88, 12, (62, 150, 194)),
                                      (36, 186, 0, 118, 8, (102, 208, 224)),
                                      (28, 196, 0, 148, 5, (168, 238, 242))):
        G.line([(x0, y0), (x1, y1)], _mix(col, pal["sky"][1], 0.12), width=wd)
    for i in range(26):
        f = i / 25.0
        px = 56.0 * (1 - f) - 6 + rng.uniform(-6, 6)
        py = 152.0 + (60.0 - 152.0) * f + rng.uniform(-16, 16)
        col = rng.choice([(150, 226, 240), (104, 196, 232), (160, 140, 236),
                          (236, 248, 255), (86, 224, 190)])
        s = rng.uniform(1.0, 2.6)
        G.rect(px, py, px + s, py + s, col)
    # the comet: a snow covered ice mountain across the bottom, glowing rim
    surf = [(0, 182), (74, 180), (104, 190), (140, 206), (176, 224), (212, 238),
            (250, 248), (300, 254)]
    G.poly([(p[0], p[1] - 5) for p in surf] + list(reversed(surf)), fill=(104, 190, 224))
    G.poly(surf + [(300, 284), (0, 284)], fill=(202, 224, 242))
    G.poly([(p[0], p[1] + 12) for p in surf] + [(300, 284), (0, 284)], fill=(160, 188, 220))
    G.poly([(p[0], p[1] + 26) for p in surf] + [(300, 284), (0, 284)], fill=(106, 136, 184))
    G.rect(0, 266, 300, 284, (44, 68, 116))
    for i in range(9):
        fx0 = 14 + i * 33 + rng.uniform(-8, 8)
        fy0 = 260 + rng.uniform(-2, 12)
        G.line([(fx0, fy0), (fx0 + 9, fy0 + 5), (fx0 + 14, fy0 + 12)],
               rng.choice([(84, 204, 224), (60, 160, 204), (120, 226, 232)]),
               width=1.5)
    G.line(surf, (232, 248, 255), width=2.0)
    G.line([(p[0], p[1] + 3.4) for p in surf], (120, 214, 234), width=1.4)
    for i in range(8):
        sx = 8 + i * 37 + rng.uniform(-8, 8)
        sy = 196 + (i * 17) % 44
        G.ellipse(sx, sy, sx + rng.uniform(10, 22), sy + rng.uniform(2, 4), (238, 246, 252))
    anchors["comet"] = {"x0": 62.0, "y0": 150.0, "x1": -8.0, "y1": 52.0}
    # the sauna cabin on the plateau
    win = _mini_cabin(G, pal, rng, x=16, y=142, w=58, h=36)
    anchors["window"] = win
    anchors["smoke"] = (52.0, 128.0)
    # glowing cosmic hot spring pool on the comet slope
    G.ellipse(180, 216, 272, 258, fill=(96, 156, 196))
    G.ellipse(182, 219, 270, 255, fill=(150, 216, 234))
    G.ellipse(186, 222, 266, 250, fill=(24, 92, 124))
    G.ellipse(192, 226, 260, 244, fill=(36, 132, 154))
    G.ellipse(200, 228, 252, 240, fill=(70, 190, 192))
    G.ellipse(210, 231, 242, 237, fill=(130, 232, 222))
    G.line([(196, 234), (216, 232), (240, 234), (256, 232)], (190, 244, 238), width=1.2)
    anchors["pool"] = {"cx": 226.0, "cy": 236.0, "r": 46.0}
    anchors["water"] = (186, 222, 266, 250)
    anchors["steam"] = (226.0, 220.0)
    # the animal friends: husky on the comet, pack by the pool, owl at the edge,
    # cat on the cabin roof
    slots = [
        {"kind": "husky", "x": 112.0, "y": 284.0},
        {"kind": "owl", "x": 272.0, "y": 270.0, "scale": 0.84},
        {"kind": "puppies", "x": 214.0, "y": 282.0, "scale": 0.86},
        {"kind": "puppy_extra", "x": 244.0, "y": 284.0, "scale": 0.80},
        {"kind": "cat", "x": 45.0, "y": 127.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    _bottles(G, [
        {"x": 166, "y": 240, "tone": "brown"}, {"x": 178, "y": 250, "tone": "can_green", "can": True},
        {"x": 286, "y": 272, "tone": "brown"},
    ], anchors)


def _scene_doom_punk(G, pal, rng, plan, anchors) -> None:
    """DOS-era PC punk stage: a beige CRT computer, PC tower, keyboard and a
    big speaker on the snow beside the log cabin, under a red doom horizon."""
    S._gradient(G, pal["sky"], 0, 190)
    S._stars(G, pal, rng, horizon=158, count=85)
    # low red ember glow of a dark electronic horizon
    for i, col in enumerate(((40, 16, 36), (62, 22, 40), (96, 30, 42), (140, 44, 44))):
        G.rect(0, 148 + i * 10, 300, 150 + i * 10, col)
    G.disc(238, 190, 58, (60, 20, 38))
    G.disc(238, 190, 44, (102, 32, 42))
    G.disc(238, 190, 30, (152, 50, 44))
    # far dark keep on the horizon, left of the monitor
    keep = (22, 22, 30)
    G.rect(26, 132, 36, 186, keep)
    G.rect(22, 126, 40, 133, keep)
    G.rect(32, 146, 60, 186, keep)
    G.rect(30, 140, 62, 147, keep)
    G.rect(56, 124, 68, 186, keep)
    G.rect(54, 118, 70, 125, keep)
    for tx0, ty0 in ((29, 136), (59, 130)):
        for k in range(3):
            G.poly([(tx0 - 3 + k * 3, ty0), (tx0 - 2 + k * 3, ty0 - 4),
                    (tx0 - 1 + k * 3, ty0)], fill=keep)
    for wy in (150, 164, 176):
        G.rect(61, wy, 63, wy + 4, (255, 170, 70))
    G.rect(44, 156, 46, 161, (255, 170, 70))
    _orb(G, pal, 246.0, 62.0, 19.0, plan["face"], False)
    anchors["face"] = {"cx": 246.0, "cy": 62.0, "r": 19.0, "day": False}
    _pine_row(G, pal, rng, y=188, x0=-8, x1=308, count=8, h=40)
    _snow_ground(G, pal, rng, top=188)
    # dark path in front of the stage
    G.poly([(74, 284), (96, 238), (206, 238), (232, 284)], fill=(76, 68, 90))
    # snow hill and the sauna cabin on the left, above the husky
    G.poly([(0, 180), (0, 150), (28, 140), (64, 145), (88, 166), (88, 190), (0, 190)],
           fill=(226, 232, 246))
    G.line([(0, 150), (28, 140), (64, 145), (88, 166)], (250, 252, 255), width=1.6)
    G.rect(0, 168, 20, 188, (210, 220, 238))
    win = _mini_cabin(G, pal, rng, x=16, y=112, w=52, h=34)
    anchors["window"] = win
    anchors["smoke"] = (48.0, 100.0)
    # desk
    G.rect(86, 198, 210, 205, C["wood_light"])
    G.rect(86, 198, 210, 200, C["wood_hi"])
    G.rect(90, 205, 96, 242, C["wood_dark"])
    G.rect(198, 205, 204, 242, C["wood_dark"])
    G.rect(92, 226, 98, 236, C["wood"])
    beige = (206, 198, 174)
    beige_d = (158, 150, 128)
    edge = (40, 34, 38)
    # small PC speaker box on the desk (left)
    G.rect(92, 172, 108, 198, edge)
    G.rect(93, 173, 107, 197, beige)
    G.disc(100, 185, 5.6, edge)
    G.disc(100, 185, 4.2, (66, 60, 62))
    G.disc(100, 185, 1.8, beige_d)
    G.rect(95, 175, 105, 176.4, beige_d)
    # CRT monitor
    G.rect(112, 134, 172, 196, edge)
    G.rect(114, 136, 170, 194, beige)
    G.rect(120, 140, 164, 182, edge)
    scr = (10, 22, 16)
    G.rect(121, 141, 163, 181, scr)
    for yy in range(144, 180, 3):
        G.rect(121, yy, 163, yy + 0.8, (18, 38, 28))
    for ln, yy in ((9, 146), (12, 152), (7, 158), (10, 164)):
        for i in range(ln):
            if rng.random() < 0.78:
                G.rect(125 + i * 3.0, yy, 126.6 + i * 3.0, yy + 2.0, (96, 236, 140))
    # prompt line and amber block cursor
    for i in range(4):
        G.rect(125 + i * 3.0, 172, 126.6 + i * 3.0, 174, (255, 190, 86))
    G.rect(138, 171, 142, 175, (255, 208, 110))
    # monitor stand and vents
    G.rect(132, 196, 152, 200, beige_d)
    G.rect(128, 198, 156, 202, edge)
    for i in range(3):
        G.line([(150, 187 + i * 2.2), (162, 187 + i * 2.2)], beige_d, width=0.8)
    # PC tower right of the monitor
    G.rect(174, 148, 204, 198, edge)
    G.rect(176, 150, 202, 196, beige)
    G.rect(178, 152, 200, 154, beige_d)
    G.rect(179, 158, 197, 163, (58, 52, 54))
    G.rect(180, 159.2, 196, 161.8, (24, 22, 26))
    G.rect(186, 160.2, 195, 161.2, (200, 196, 186))
    G.rect(191, 166, 194, 169, (240, 80, 72))
    G.rect(179, 172, 188, 174, (236, 196, 110))
    for i in range(3):
        G.line([(179, 180 + i * 3), (195, 180 + i * 3)], beige_d, width=1.0)
    G.rect(180, 190, 198, 194, beige_d)
    # keyboard on the desk
    G.rect(116, 201, 170, 211, edge)
    G.rect(118, 202, 168, 209, beige)
    for r_i in range(2):
        for c_i in range(14):
            G.rect(120 + c_i * 3.4, 203.0 + r_i * 3.0, 122.0 + c_i * 3.4,
                   204.6 + r_i * 3.0, (88, 82, 80))
    # big speaker cabinet on the snow, front right
    G.rect(208, 190, 260, 250, (24, 22, 30))
    G.rect(211, 193, 257, 247, (44, 40, 54))
    G.disc(234, 210, 14.5, (16, 14, 22))
    G.disc(234, 210, 11.5, (64, 58, 82))
    G.disc(234, 210, 8.0, (28, 26, 40))
    G.disc(234, 210, 4.0, (255, 150, 70))
    G.disc(234, 210, 1.6, (255, 226, 170))
    G.disc(234, 234, 7.5, (16, 14, 22))
    G.disc(234, 234, 5.2, (70, 64, 92))
    G.disc(234, 234, 2.2, (236, 190, 96))
    G.rect(213, 195, 222, 197, (255, 96, 84))
    G.rect(246, 195, 255, 197, (96, 232, 150))
    anchors["speaker"] = (234.0, 212.0, 14.5)
    anchors["crt"] = (121, 141, 163, 181)
    # floppy disks on the snow and a loose cable
    for fx, fy, tag in ((98, 232, (56, 96, 190)), (112, 236, (208, 70, 74)),
                        (128, 238, (40, 44, 52))):
        G.rect(fx, fy, fx + 12, fy + 10, tag)
        G.rect(fx + 1, fy + 1, fx + 11, fy + 4, (206, 200, 186))
        G.rect(fx + 5, fy + 1.5, fx + 9, fy + 3.5, (60, 54, 60))
    G.line([(108, 232), (160, 241), (216, 238)], (30, 26, 36), width=1.2)
    # the animal friends: husky pogos at left, owl by the speaker, pack right, cat on the monitor
    slots = [
        {"kind": "husky", "x": 64.0, "y": 260.0},
        {"kind": "owl", "x": 190.0, "y": 262.0, "scale": 0.84},
        {"kind": "puppies", "x": 236.0, "y": 274.0, "scale": 0.88},
        {"kind": "puppy_extra", "x": 266.0, "y": 284.0, "scale": 0.84},
        {"kind": "cat", "x": 140.0, "y": 136.0},
    ]
    _drawn_cast(G, pal, rng, plan, slots, anchors)
    anchors["snow"] = (0, 196, 300, 284)
    _bottles(G, [
        {"x": 30, "y": 254, "tone": "green"}, {"x": 44, "y": 254, "tone": "brown"},
        {"x": 58, "y": 254, "tone": "can_green", "can": True},
        {"x": 20, "y": 282, "tone": "brown"}, {"x": 104, "y": 282, "tone": "green", "lie": True},
        {"x": 176, "y": 282, "tone": "can_green", "can": True},
        {"x": 270, "y": 250, "tone": "brown"}, {"x": 284, "y": 282, "tone": "can_green", "can": True},
    ], anchors)


_SCENES = {
    "night_sauna": _scene_night_sauna, "day_lake": _scene_day_lake,
    "sauna_inside": _scene_sauna_inside, "last_call_bar": _scene_last_call_bar,
    "cat_roof": _scene_cat_roof, "ice_fishing": _scene_ice_fishing,
    "campfire": _scene_campfire, "bus_stop_snow": _scene_bus_stop_snow,
    "aurora_sky": _scene_aurora_sky, "sauna_stove": _scene_sauna_stove,
    "snow_fight": _scene_snow_fight,
    "moon_canoe": _scene_moon_canoe, "sauna_picnic": _scene_sauna_picnic,
    "snow_sled": _scene_snow_sled, "night_hot_tub": _scene_night_hot_tub,
    "ice_swim": _scene_ice_swim, "ice_rink": _scene_ice_rink,
    "sauna_ferry": _scene_sauna_ferry, "snow_castle": _scene_snow_castle,
    "frozen_falls": _scene_frozen_falls, "sauna_tent": _scene_sauna_tent,
    "moon_bike": _scene_moon_bike, "winter_market": _scene_winter_market,
    "sauna_tram": _scene_sauna_tram, "lake_swing": _scene_lake_swing,
    "jalka_kylpy": _scene_jalka_kylpy, "pixel_paradise": _scene_pixel_paradise,
    "doom_punk": _scene_doom_punk,
    "comet_sauna": _scene_comet_sauna,
}


# ---------------------------------------------------------------------------
# Text, signs and bubbles (shared by the still PNG and the animation engine)
# ---------------------------------------------------------------------------

def sign_box(spec: dict) -> tuple[int, int, int, int]:
    """Pixel box of a sign on the 300 grid: (x0, y0, x1, y1)."""
    text = str(spec.get("text") or "").upper()
    cell = int(spec.get("cell") or 1)
    width = len(text) * 6 * cell - cell
    x = int(round(float(spec.get("x") or 150) - width / 2.0))
    y = int(round(float(spec.get("y") or 140) - 3.5 * cell))
    return x - 4, y - 3, x + width + 4, y + 7 * cell + 3


def draw_sign_boards(G, plan: dict) -> None:
    for spec in plan.get("signs") or []:
        x0, y0, x1, y1 = sign_box(spec)
        style = spec.get("style") or "wood"
        if style == "neon":
            G.rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1, (34, 18, 40))
            G.rect(x0, y0, x1, y1, (20, 12, 28))
        elif style == "board":
            G.rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1, C["shadow"])
            G.rect(x0, y0, x1, y1, C["bubble"])
        else:
            G.rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1, C["wood_dark"])
            G.rect(x0, y0, x1, y1, C["wood_light"])


def draw_texts(G, pal: dict, plan: dict, cover: bool, day: bool) -> None:
    """Draw signs, bubbles, top title block, funny line and caption on the still PNG."""
    for spec in plan.get("signs") or []:
        x0, y0, x1, y1 = sign_box(spec)
        cell = int(spec.get("cell") or 1)
        style = spec.get("style") or "wood"
        color = (255, 214, 112) if style == "neon" else C["bubble_line"]
        if style == "neon":
            color = (255, 120, 186)
        elif style == "wood":
            color = C["wood_dark"]
        text = str(spec.get("text") or "").upper()
        width = len(text) * 6 * cell - cell
        S.draw_text(G, text, float(spec.get("x") or 150), float(spec.get("y") or 140),
                    cell, color, shadow=C["shadow"] if style != "board" else None, spacing=1)
    for bub in plan.get("bubbles") or []:
        S.draw_bubble(G, bub["text"], bub["x"], bub["y"], (bub.get("tx", bub["x"]), bub.get("ty", bub["y"])),
                      tail=True)
    S.draw_title_block(G, pal, cover, day)
    if cover and plan.get("funny"):
        draw_funny_board(G, plan["funny"])
        draw_funny_text(G, plan["funny"])
    _draw_caption(G, plan.get("caption") or "SLAVE ART", pal)


def draw_funny_board(G, funny: str) -> None:
    text = " ".join(str(funny or "").upper().split())
    cell = 1 if len(text) <= 24 else 1
    width = len(text) * 6 * cell - cell
    x0 = max(6, int(150 - width / 2.0 - 5))
    x1 = min(294, x0 + width + 10)
    G.rect(x0, 254, x1, 276, C["shadow"])
    G.rect(x0 + 1, 255, x1 - 1, 275, C["band_line"])


def draw_funny_text(G, funny: str) -> None:
    text = " ".join(str(funny or "").upper().split())
    if not text:
        return
    maxw = 276
    cell = 1
    while len(text) * 6 * cell - cell > maxw and cell > 1:
        cell -= 1
    S.draw_text(G, text, 150, 262, cell, C["gold"], shadow=C["shadow"], spacing=1)


def _draw_caption(G, caption: str, pal: dict) -> None:
    text = " ".join(str(caption or "SLAVE ART").upper().split())
    band = G.n(S.CAP_BAND)
    maxw = int(282 * G.k)
    chosen = None
    for cd, sp in ((2, 1), (2, 0), (1, 1), (1, 0)):
        cl = S._cell(G, cd)
        if S._text_w(text, cl, sp) <= maxw:
            chosen = (cl, sp)
            break
    if chosen is None:
        cl, sp = S._cell(G, 2), 0
        lines = S._wrap_two(text, cl, sp, maxw)
        lh = 7 * cl + max(1, cl // 2)
        band_h = G.L - band
        top = band + max(1, (band_h - lh * len(lines)) // 2)
        for i, line in enumerate(lines):
            S.draw_text(G, line, 150, (top + i * lh) / G.k, cl, C["cream"], shadow=C["shadow"], spacing=sp)
        return
    cl, sp = chosen
    top = band + max(1, (G.L - band - 7 * cl) // 2)
    S.draw_text(G, text, 150, top / G.k, cl, C["cream"], shadow=C["shadow"], spacing=sp)


# ---------------------------------------------------------------------------
# Public build (still PNG with text, or clean plate without text for loops)
# ---------------------------------------------------------------------------

def _style_pass(G, pal, rng, plan, anchors) -> None:
    """Small detail pass shared by every scene: warm window glow, grass tufts,
    air sparkles and music notes, all in the original cover texture."""
    day = bool(plan.get("day"))
    # warm dithered glow around the lit cabin window
    win = anchors.get("window")
    if win:
        wx0, wy0, wx1, wy1 = [float(v) for v in win]
        glow = (255, 186, 92) if not day else (255, 236, 170)
        for ring in range(1, 5):
            pad = ring * 2.2
            step = 2.4
            x = wx0 - pad
            while x <= wx1 + pad:
                y = wy0 - pad
                while y <= wy1 + pad:
                    if wx0 - pad <= x <= wx1 + pad and wy0 - pad <= y <= wy1 + pad and not (
                            wx0 - pad + step <= x <= wx1 + pad - step
                            and wy0 - pad + step <= y <= wy1 + pad - step):
                        if int(x // step + y // step) % 2 == 0 and rng.random() < 0.75 - ring * 0.12:
                            G.rect(x, y, x + 1.3, y + 1.3, _mix(glow, pal["ground"][0], 0.25 + ring * 0.12))
                    y += step
                x += step
    # extra grass / snow flecks and tufts along the foreground (outdoor scenes only)
    scene_key = plan.get("scene_key") or "night_sauna"
    outdoor = scene_key not in (
        "sauna_inside", "sauna_stove", "jalka_kylpy", "last_call_bar",
        "pixel_paradise", "comet_sauna", "doom_punk", "day_lake",
        "sauna_ferry", "ice_swim", "ice_rink", "moon_canoe", "frozen_falls",
        "lake_swing")
    if outdoor:
        hi = pal.get("grass_hi") or (200, 210, 230)
        dark = pal.get("grass_dark") or (80, 90, 110)
        for _ in range(140):
            x, y = rng.uniform(2, 296), rng.uniform(206, 282)
            G.rect(x, y, x + rng.uniform(1.0, 2.0), y + 1.0,
                   hi if rng.random() < 0.45 else dark)
        for _ in range(34):
            x, y = rng.uniform(4, 294), rng.uniform(244, 283)
            col = hi if rng.random() < 0.5 else dark
            G.line([(x, y), (x - 1.4, y - 4.0)], col, width=1.0)
            G.line([(x, y), (x + 1.4, y - 3.2)], col, width=1.0)
    # drifting air sparkles and a few music notes near the cabin
    for _ in range(8 if plan.get("level", 2) >= 2 else 5):
        sx, sy = rng.uniform(16, 284), rng.uniform(58, 228)
        col = rng.choice([(255, 214, 130), (150, 214, 240), (250, 226, 166)])
        S.draw_sparkle(G, sx, sy, rng.uniform(1.2, 2.2), col)
    if anchors.get("boom") or plan.get("scene_key") in ("night_sauna", "cat_roof", "day_lake"):
        cols = S.C["note"]
        for i in range(3):
            S.draw_note(G, 128 + i * 13 + rng.uniform(-4, 4), 150 - i * 12 + rng.uniform(-4, 4),
                        cols[i % len(cols)], scale=rng.uniform(0.8, 1.15))


def layout_for(seed: int, scene_key: str = "", day: bool = False) -> dict:
    """Pick one layout family from the seed: mirror, camera pan and tilt.

    Two pictures of one scene must not be the same picture. The family is
    chosen by the seed only, so every new piece starts from a different
    layout: mirrored or not, camera left/centre/right, horizon high or low.
    """
    rng = random.Random(int(seed) * 7919 + 13)
    flip = rng.random() < 0.5
    pan = rng.choice((-20.0, -12.0, -5.0, 0.0, 5.0, 12.0, 20.0))
    tilt = rng.choice((-34.0, -24.0, -14.0, -6.0, 6.0, 14.0, 24.0))
    zoom = rng.choice((0.80, 0.88, 0.96, 1.0, 1.06, 1.14, 1.22))
    return {"flip": bool(flip), "ox": float(pan), "oy": float(tilt),
            "sx": float(zoom), "sy": float(zoom),
            "family": (("mirror" if flip else "plain") + ":" + str(int(pan)) + ":"
                       + str(int(tilt)) + ":" + str(round(zoom, 2)))}


def apply_layout_to_anchors(anchors: dict, G) -> None:
    """Move the recorded cast boxes and the face into the drawn layout."""
    for char in anchors.get("characters") or []:
        box = char.get("box")
        if not box:
            continue
        x0, y0 = G.t(float(box[0]), float(box[1]))
        x1, y1 = G.t(float(box[2]), float(box[3]))
        char["box"] = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    face = anchors.get("face")
    if isinstance(face, dict) and face.get("cx") is not None:
        face["cx"], face["cy"] = G.t(float(face.get("cx") or 248.0),
                                     float(face.get("cy") or 74.0))


def build_scene(plan_data: dict, prompt: str, title: str, seed: int,
                cover: bool = False, with_text: bool = True,
                logical: int = 300, start_text: int = 0) -> tuple:
    """Draw one art. Returns (PIL image, anchors, pal)."""
    scene_key = plan_data.get("scene_key") or "night_sauna"
    pal = palette_for(scene_key, bool(plan_data.get("day")))
    G = S.Grid(logical)
    rng = random.Random(int(seed))
    lay = layout_for(seed, scene_key, bool(plan_data.get("day")))
    G.flip, G.ox, G.oy = lay["flip"], lay["ox"], lay["oy"]
    G.sx, G.sy = lay.get("sx", 1.0), lay.get("sy", 1.0)
    plan_data["layout"] = lay["family"]
    anchors: dict = {"characters": [], "bottles": []}
    _SCENES.get(scene_key, _scene_night_sauna)(G, pal, rng, plan_data, anchors)
    _style_pass(G, pal, rng, plan_data, anchors)
    if lay["flip"] or lay["ox"] or lay["oy"] or lay.get("sx", 1.0) != 1.0:
        apply_layout_to_anchors(anchors, G)
    place_bubbles(plan_data, anchors)
    # The frame elements and every word stay upright and in place.
    with G.text_layer():
        _band(G)
        draw_sign_boards(G, plan_data)
        if cover and plan_data.get("funny"):
            draw_funny_board(G, plan_data["funny"])
    if with_text:
        draw_texts(G, pal, plan_data, cover, bool(plan_data.get("day")))
    anchors["scene_key"] = scene_key
    anchors["palette"] = pal
    return G.img, anchors, pal


def description_for(plan_data: dict, title: str, cover: bool) -> str:
    scene_key = plan_data.get("scene_key") or "night_sauna"
    day = bool(plan_data.get("day"))
    style = "Day Sauna Radio" if day else "Night Sauna Radio"
    head = (f"{'Night Sauna Radio' if cover else style}-style pixel "
            f"{'cover art' if cover else 'art'} for {str(title).title()}")
    bits = [f"{SCENE_LABELS.get(scene_key, scene_key)} scene"]
    cast = plan_data.get("cast") or []
    names = {"husky": "white husky", "owl": "brown owl", "puppies": "little dog pack", "cat": "grey cat"}
    if cast:
        bits.append("with " + ", ".join(names.get(c, c) for c in cast))
    level_word = {1: "calm", 2: "tipsy", 3: "wasted"}.get(int(plan_data.get("level") or 2), "tipsy")
    bits.append(f"{level_word} drinking mood")
    bits.append(f"a big {'sun' if day else 'moon'} with a face")
    if plan_data.get("funny"):
        bits.append(f'funny line "{plan_data["funny"]}"')
    desc = head + ": " + "; ".join(bits) + "."
    if len(desc) > 240:
        desc = desc[:237].rstrip() + "..."
    return desc
