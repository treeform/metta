# Territories

A cooperative-competitive survival game inspired by [jpiabrantes/territories](https://github.com/jpiabrantes/territories).

## Core Loop

Agents harvest crops for food, mine stone for combat advantage, fight over
territory, and reproduce. Territory emerges from agents defending resource-rich
areas rather than from explicit wall-building.

## Mechanics

### Food & Metabolism
- Agents need food to survive (metabolism drains 1 food every 10 ticks)
- Starvation kills eggs -- agents without food lose their reproductive potential

### Crops
- Crop objects scattered across the map hold food
- Any agent can harvest (no gear required, unlike Hunger)
- Crops are replenished by seasonal food drops

### Seasons (per year = 1000 ticks)
- **Summer** (0-249): Heavy crop growth -- stockpile season
- **Fall** (250-499): Moderate growth, eggs drop
- **Winter** (500-749): Near-zero growth -- territory defense critical
- **Spring** (750-999): Recovery growth, eggs hatch into kids

### Stone
- Finite stone deposits scattered on the map (non-renewable)
- Mine 5 stone per interaction, carry up to 10
- Stone = weapon power (attacker) + armor (defender) in combat
- Creates arms-race dynamic: mine vs farm tradeoff

### Combat
- Switch to swords vibe to enter attack mode
- Moving into another agent while in swords mode triggers attack
- Defender pays 5 food base cost; stone modifies damage
- Successful attack: steal food, freeze target for 20 ticks
- Stone advantage: `damage = max(attacker_stone - defender_stone, 0)`

### Reproduction
- Eggs drop in fall (1 per agent)
- Eggs hatch into kids in spring (if agent has food)
- Starving agents lose eggs
- Kids = fitness metric (primary reward signal)

## Emergent Behaviors (Expected)
- Territorial clustering around crop-rich areas
- Arms races over stone deposits
- Seasonal strategy shifts (farm summer, defend winter)
- Raiding parties targeting food-rich agents during winter
