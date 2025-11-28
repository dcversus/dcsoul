"""RPG Scenario Templates and Progression System

Comprehensive scenario templates for different RPG game types with
pre-defined structures, quests, and progression paths."""

from enum import Enum
from typing import TYPE_CHECKING, Any, Optional, Union, cast

if TYPE_CHECKING:
    from typing_extensions import TypeAlias


# Proper recursive type definition for RPG data
RPGDataValue: "TypeAlias" = Union[
    str, int, float, bool, None, list["RPGDataValue"], dict[str, "RPGDataValue"]
]


class ScenarioType(Enum):
    """Available scenario types for RPG games."""

    FANTASY_ADVENTURE = "fantasy_adventure"
    MYSTERY_INVESTIGATION = "mystery_investigation"
    SCI_FI_EXPLORATION = "sci_fi_exploration"
    SURVIVAL_HORROR = "survival_horror"
    URBAN_FANTASY = "urban_fantasy"
    POST_APOCALYPTIC = "post_apocalyptic"
    STEAMPUNK_ADVENTURE = "steampunk_adventure"
    DUNGEON_CRAWL = "dungeon_crawl"


class DifficultyLevel(Enum):
    """Game difficulty levels with specific modifiers."""

    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"
    EXPERT = "expert"


# Scenario Template Definitions
SCENARIO_TEMPLATES = {
    ScenarioType.FANTASY_ADVENTURE: {
        "description": "Classic fantasy adventure with magic, quests, and mythical creatures",
        "starting_locations": [
            "village_square",
            "tavern",
            "mage_tower",
            "forest_entrance",
        ],
        "character_classes": ["warrior", "mage", "rogue", "cleric", "ranger"],
        "main_quest_types": [
            "rescue_princess",
            "defeat_dragon",
            "find_artifact",
            "save_kingdom",
        ],
        "hidden_context_template": {
            "main_quest": "The kingdom is in peril and only a true hero can save it",
            "secrets": [
                "The dragon guards an ancient artifact",
                "The princess has magic powers",
            ],
            "npc_motivations": {
                "wizard": "Seeks to restore balance to the realm",
                "merchant": "Knows secret paths through the mountains",
                "village_elder": "Hides knowledge of ancient prophecies",
            },
            "future_events": [
                "Dragon will awaken when hero reaches level 5",
                "Hidden passage revealed after solving village mystery",
                "Betrayal from trusted ally at climax",
            ],
        },
        "world_data_template": {
            "locations": {
                "village_square": {
                    "description": "A bustling village square with merchants and villagers",
                    "exits": ["tavern", "blacksmith", "temple", "gates"],
                    "npcs": ["village_elder", "merchant", "guards"],
                    "items": ["sword", "potion", "map_fragment"],
                },
                "tavern": {
                    "description": "A cozy tavern with hearth and ale",
                    "exits": ["village_square", "inn_rooms", "back_alley"],
                    "npcs": ["tavern_keeper", "mysterious_stranger", "bards"],
                    "items": ["ale", "rumors", "quest_info"],
                },
                "dark_forest": {
                    "description": "An ancient forest filled with danger and mystery",
                    "exits": ["village_gates", "ruins", "cave_entrance"],
                    "npcs": ["forest_spirit", "bandits", "lost_traveler"],
                    "items": ["herbs", "ancient_coins", "magic_crystal"],
                },
            },
            "characters": {
                "wizard": {
                    "personality": "Wise and cryptic",
                    "dialogue_style": "Speaks in riddles and prophecies",
                    "quest_giver": True,
                    "abilities": ["magic_spells", "prophecy", "item_enchantment"],
                },
                "dragon": {
                    "personality": "Ancient and powerful",
                    "dialogue_style": "Speaks with authority and menace",
                    "quest_giver": False,
                    "abilities": ["fire_breath", "flight", "ancient_knowledge"],
                },
            },
            "items": {
                "magic_sword": {
                    "description": "A sword imbued with ancient magic",
                    "properties": ["+5 attack", "glows in dark", "detects evil"],
                    "rarity": "legendary",
                },
                "healing_potion": {
                    "description": "A red liquid that restores health",
                    "properties": ["restores 50 HP", "instant effect"],
                    "rarity": "common",
                },
            },
        },
    },
    ScenarioType.MYSTERY_INVESTIGATION: {
        "description": "Investigate crimes and solve puzzles in a noir-style mystery",
        "starting_locations": [
            "crime_scene",
            "detective_office",
            "police_station",
            "witness_home",
        ],
        "character_classes": [
            "detective",
            "reporter",
            "forensic_expert",
            "private_investigator",
        ],
        "main_quest_types": [
            "solve_murder",
            "find_missing_person",
            "uncover_conspiracy",
            "catch_spy",
        ],
        "hidden_context_template": {
            "main_quest": "A complex crime needs to be solved before it's too late",
            "secrets": [
                "The victim knew the killer",
                "Evidence is being hidden",
                "Police corruption involved",
            ],
            "npc_motivations": {
                "chief_inspector": "Trying to cover up department corruption",
                "witness": "Afraid to testify due to threats",
                "suspect": "Has an airtight alibi that's actually fake",
            },
            "future_events": [
                "Key witness will be attacked if not protected",
                "Evidence disappears after 3 days",
                "Real culprit tries to frame protagonist",
            ],
        },
    },
    ScenarioType.SCI_FI_EXPLORATION: {
        "description": "Explore distant planets and futuristic technology",
        "starting_locations": [
            "space_station",
            "planet_surface",
            "research_lab",
            "bridge",
        ],
        "character_classes": [
            "space_marine",
            "scientist",
            "engineer",
            "pilot",
            "xenolinguist",
        ],
        "main_quest_types": [
            "discover_new_species",
            "prevent_alien_invasion",
            "find_lost_ship",
            "solve_mystery",
        ],
        "hidden_context_template": {
            "main_quest": "Humanity's future depends on successful space exploration",
            "secrets": [
                "Aliens have been watching Earth",
                "The corporation is experimenting",
                "The ship is haunted",
            ],
            "npc_motivations": {
                "captain": "Wants to make first contact at any cost",
                "science_officer": "Hides dangerous research results",
                "engineer": "Knows the ship has critical flaws",
            },
        },
    },
    ScenarioType.SURVIVAL_HORROR: {
        "description": "Survive against supernatural threats and limited resources",
        "starting_locations": [
            "abandoned_hospital",
            "haunted_mansion",
            "underground_bunker",
            "crash_site",
        ],
        "character_classes": [
            "survivor",
            "medic",
            "engineer",
            "soldier",
            "occult_expert",
        ],
        "main_quest_types": [
            "escape_cursed_place",
            "survive_night",
            "find_cure",
            "defeat_monster",
        ],
        "hidden_context_template": {
            "main_quest": "Survive the nightmare and escape with your life",
            "secrets": [
                "The curse can be broken",
                "Not everyone is who they seem",
                "There's a hidden escape route",
            ],
            "npc_motivations": {
                "mysterious_helper": "Actually the source of the horror",
                "fellow_survivor": "Will sacrifice others to survive",
                "scientist": "Created the monster accidentally",
            },
        },
    },
    ScenarioType.DUNGEON_CRAWL: {
        "description": "Classic dungeon exploration with traps, monsters, and treasure",
        "starting_locations": [
            "dungeon_entrance",
            "first_level",
            "treasure_room",
            "monster_lair",
        ],
        "character_classes": ["fighter", "thief", "cleric", "wizard", "barbarian"],
        "main_quest_types": [
            "defeat_boss",
            "find_treasure",
            "rescue_captive",
            "retrieve_artifact",
        ],
        "hidden_context_template": {
            "main_quest": "Conquer the dungeon and claim its legendary treasure",
            "secrets": [
                "The boss has a weakness",
                "Secret walls hide treasure rooms",
                "Some monsters can be befriended",
            ],
            "npc_motivations": {
                "dungeon_master": "Tests heroes to find worthy successor",
                "ghost_guide": "Seeks revenge on the dungeon's master",
                "merchant": "Sells overpriced but useful items",
            },
        },
    },
}

# Difficulty Modifiers
DIFFICULTY_MODIFIERS = {
    DifficultyLevel.EASY: {
        "health_bonus": 50,
        "mana_bonus": 25,
        "stat_bonus": 2,
        "enemy_damage_reduction": 0.5,
        "treasure_multiplier": 0.8,
        "hint_frequency": "high",
        "death_penalty": "minimal",
    },
    DifficultyLevel.NORMAL: {
        "health_bonus": 0,
        "mana_bonus": 0,
        "stat_bonus": 0,
        "enemy_damage_reduction": 1.0,
        "treasure_multiplier": 1.0,
        "hint_frequency": "medium",
        "death_penalty": "moderate",
    },
    DifficultyLevel.HARD: {
        "health_bonus": -25,
        "mana_bonus": -15,
        "stat_bonus": -1,
        "enemy_damage_reduction": 1.5,
        "treasure_multiplier": 1.5,
        "hint_frequency": "low",
        "death_penalty": "severe",
    },
    DifficultyLevel.EXPERT: {
        "health_bonus": -50,
        "mana_bonus": -30,
        "stat_bonus": -2,
        "enemy_damage_reduction": 2.0,
        "treasure_multiplier": 2.0,
        "hint_frequency": "none",
        "death_penalty": "permanent",
    },
}

# Character Class Templates
CHARACTER_TEMPLATES = {
    "warrior": {
        "base_stats": {
            "strength": 15,
            "constitution": 14,
            "dexterity": 10,
            "intelligence": 8,
            "wisdom": 10,
            "charisma": 10,
        },
        "starting_equipment": ["sword", "shield", "leather_armor"],
        "special_abilities": ["power_attack", "shield_bash", "intimidate"],
        "health_points": 120,
        "mana_points": 20,
        "description": "A skilled fighter trained in combat and tactics",
    },
    "mage": {
        "base_stats": {
            "strength": 8,
            "constitution": 10,
            "dexterity": 10,
            "intelligence": 16,
            "wisdom": 14,
            "charisma": 10,
        },
        "starting_equipment": ["wand", "spellbook", "robe"],
        "special_abilities": ["fireball", "heal", "detect_magic"],
        "health_points": 70,
        "mana_points": 100,
        "description": "A scholar of the arcane arts with powerful magical abilities",
    },
    "rogue": {
        "base_stats": {
            "strength": 10,
            "constitution": 12,
            "dexterity": 16,
            "intelligence": 12,
            "wisdom": 10,
            "charisma": 12,
        },
        "starting_equipment": ["dagger", "lockpick", "leather_armor"],
        "special_abilities": ["stealth", "pick_lock", "backstab"],
        "health_points": 90,
        "mana_points": 30,
        "description": "A stealthy individual skilled in infiltration and subterfuge",
    },
    "cleric": {
        "base_stats": {
            "strength": 12,
            "constitution": 12,
            "dexterity": 8,
            "intelligence": 10,
            "wisdom": 16,
            "charisma": 12,
        },
        "starting_equipment": ["mace", "holy_symbol", "chain_mail"],
        "special_abilities": ["heal", "turn_undead", "bless"],
        "health_points": 100,
        "mana_points": 60,
        "description": "A holy warrior dedicated to healing and protecting others",
    },
}


def safe_int_from_rpg_value(value: RPGDataValue, default: int = 0) -> int:
    """Safely convert an RPGDataValue to int with type checking."""
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        return int(value)
    elif isinstance(value, str):
        try:
            return int(float(value))
        except ValueError:
            return default
    else:
        return default


def get_scenario_template(scenario_type: str) -> dict[str, RPGDataValue]:
    """Get scenario template by type string."""
    try:
        scenario_enum = ScenarioType(scenario_type)
        # Cast to the expected type - templates may have more specific types
        return cast(
            "dict[str, RPGDataValue]",
            SCENARIO_TEMPLATES.get(
                scenario_enum, SCENARIO_TEMPLATES[ScenarioType.FANTASY_ADVENTURE]
            ),
        )
    except ValueError:
        return cast(
            "dict[str, RPGDataValue]",
            SCENARIO_TEMPLATES[ScenarioType.FANTASY_ADVENTURE],
        )


def get_difficulty_modifiers(difficulty: str) -> dict[str, RPGDataValue]:
    """Get difficulty modifiers by difficulty string."""
    try:
        diff_enum = DifficultyLevel(difficulty)
        # Cast to the expected type - modifiers may have more specific types
        return cast(
            "dict[str, RPGDataValue]",
            DIFFICULTY_MODIFIERS.get(
                diff_enum, DIFFICULTY_MODIFIERS[DifficultyLevel.NORMAL]
            ),
        )
    except ValueError:
        return cast(
            "dict[str, RPGDataValue]", DIFFICULTY_MODIFIERS[DifficultyLevel.NORMAL]
        )


def get_character_template(character_class: str) -> dict[str, RPGDataValue]:
    """Get character template by class string."""
    # Cast to the expected type - templates may have more specific types
    return cast(
        "dict[str, RPGDataValue]",
        CHARACTER_TEMPLATES.get(
            character_class.lower(), CHARACTER_TEMPLATES["warrior"]
        ),
    )


def generate_game_data(
    scenario: str,
    difficulty: str,
    name: str,
    custom_modifiers: Optional[dict[str, RPGDataValue]] = None,
) -> dict[str, Any]:
    """Generate complete game data from templates and difficulty settings."""

    # Get base templates
    scenario_template = get_scenario_template(scenario)
    difficulty_mods = get_difficulty_modifiers(difficulty)

    # Start with scenario template
    hidden_template = scenario_template.get("hidden_context_template", {})
    world_template = scenario_template.get("world_data_template", {})

    # Ensure templates are dicts before copying
    hidden_copy = hidden_template.copy() if isinstance(hidden_template, dict) else {}
    world_copy = world_template.copy() if isinstance(world_template, dict) else {}

    game_data = {
        "scenario_type": scenario,
        "difficulty": difficulty,
        "game_name": name,
        "hidden_context": hidden_copy,
        "game_state": {
            "plot_stage": "beginning",
            "time_of_day": "morning",
            "weather": "clear",
            "difficulty_modifiers": difficulty_mods,
            "custom_modifiers": custom_modifiers or {},
        },
        "world_data": world_copy,
    }

    # Apply difficulty modifiers
    if "starting_locations" in scenario_template:
        starting_locations = scenario_template["starting_locations"]
        if isinstance(starting_locations, list) and starting_locations:
            first_location = starting_locations[0]
            if isinstance(first_location, str):
                game_data["starting_location"] = first_location

    return game_data


def generate_character_data(
    _character_name: str, character_class: str, scenario: str, difficulty: str
) -> dict[str, Any]:
    """Generate character data with class templates and difficulty modifiers."""

    # Get templates
    char_template = get_character_template(character_class)
    difficulty_mods = get_difficulty_modifiers(difficulty)

    # Apply difficulty modifiers to base stats
    base_stats = char_template["base_stats"]
    if isinstance(base_stats, dict):
        stats = base_stats.copy()
        stat_bonus = difficulty_mods.get("stat_bonus", 0)
        if isinstance(stat_bonus, (int, float)) and stat_bonus != 0:
            for stat_key, stat_val in stats.items():
                if isinstance(stat_val, (int, float)):
                    stats[stat_key] = max(1, stat_val + int(stat_bonus))
    else:
        stats = {}

    # Apply health/mana bonuses
    health_bonus = difficulty_mods.get("health_bonus", 0)
    mana_bonus = difficulty_mods.get("mana_bonus", 0)

    return {
        "character_class": character_class,
        "character_description": char_template["description"],
        "stats": stats,
        "inventory": {
            "items": [
                {
                    "id": "gold",
                    "name": "Gold Coins",
                    "quantity": 10
                    + (
                        safe_int_from_rpg_value(
                            difficulty_mods.get("treasure_multiplier", 1), 1
                        )
                        * 5
                    ),
                }
            ],
            "equipment": {
                f"slot_{i}": item
                for i, item in enumerate(
                    char_template.get("starting_equipment", [])
                    if isinstance(char_template.get("starting_equipment"), list)
                    else []
                )
            },
            "currency": {
                "gold": 10
                + (
                    safe_int_from_rpg_value(
                        difficulty_mods.get("treasure_multiplier", 1), 1
                    )
                    * 5
                )
            },
        },
        "health_points": max(
            1,
            safe_int_from_rpg_value(char_template.get("health_points", 0), 0)
            + safe_int_from_rpg_value(health_bonus, 0),
        ),
        "mana_points": max(
            1,
            safe_int_from_rpg_value(char_template.get("mana_points", 0), 0)
            + safe_int_from_rpg_value(mana_bonus, 0),
        ),
        "special_abilities": char_template["special_abilities"],
        "starting_location": (
            starting_locations[0]
            if isinstance(
                starting_locations := get_scenario_template(scenario).get(
                    "starting_locations", ["starting_area"]
                ),
                list,
            )
            and len(starting_locations) > 0
            else "starting_area"
        ),
    }


# List all available scenarios for UI/help purposes
def get_available_scenarios() -> list[dict[str, Union[str, RPGDataValue]]]:
    """Get list of all available scenarios with descriptions."""
    return [
        {
            "type": scenario.value,
            "name": scenario.value.replace("_", " ").title(),
            "description": str(template["description"]),
        }
        for scenario, template in SCENARIO_TEMPLATES.items()
    ]


def get_available_character_classes() -> list[dict[str, Union[str, RPGDataValue]]]:
    """Get list of all available character classes with descriptions."""
    return [
        {
            "class": class_name,
            "name": class_name.replace("_", " ").title(),
            "description": str(template["description"]),
        }
        for class_name, template in CHARACTER_TEMPLATES.items()
    ]
