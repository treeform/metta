# Overcogged

A fully cooperative cog assembly game. Cog agents work together to gather
elements, convert them into hearts at hubs, and deliver hearts to junctions.

## Core Loop

1. Start with miner gear equipped (default)
2. Pick up carbon from a carbon extractor (requires miner gear)
3. Deposit carbon into a hub (3 deposits required)
4. Wait for the hub to finish converting (20 ticks)
5. Swap to scrambler gear at a scrambler station
6. Pick up the heart from the hub (requires scrambler gear)
7. Deliver the heart to the junction

## Interaction Model

All stations and objects are solid -- agents interact by walking into them.
The interaction fires but the agent stays in its current cell. What happens
depends on what the agent is carrying and which gear is equipped.

## Gear System

Agents have two inventory slots:

- **Gear slot** (capacity 1): holds either miner or scrambler (mutually exclusive)
- **Carry slot** (capacity 1): holds either an element or a heart

Gear determines what you can carry:

- **Miner**: allows picking up elements (carbon, etc.) from extractors
- **Scrambler**: allows picking up hearts from hubs

Agents start with miner gear. Swap gear at the corresponding station.

## Objects

### Carbon Extractor

Infinite element dispenser. Walk into it to pick up 1 carbon. Requires miner
gear and an empty carry slot.

### Hub

Conversion station. Accepts up to 3 carbon deposits. Once full, an automatic
conversion timer decrements each tick. After 20 ticks, the carbon converts to
a heart. Walk into a hub with scrambler gear and empty carry to pick up the heart.

### Miner Station

Walk into it to equip miner gear (swaps out scrambler if equipped). No effect
if already holding miner.

### Scrambler Station

Walk into it to equip scrambler gear (swaps out miner if equipped). No effect
if already holding scrambler.

### Chest

Temporary storage surface. Deposit any carried item onto an empty chest, or
pick up an item from a chest when empty-handed. Chests enable indirect item
passing between agents.

### Junction

Delivery point. Walk into it carrying a heart to score a delivery. The heart
is consumed and a reward is logged.

### Wall

Blocks movement. No interaction.

## Resources

| Resource  | Slot  | Role                    |
| --------- | ----- | ----------------------- |
| carbon    | carry | Element ingredient      |
| heart     | carry | Converted output        |
| miner     | gear  | Enables element pickup  |
| scrambler | gear  | Enables heart pickup    |
| energy    | hub   | Conversion countdown    |
| missing   | hub   | Ingredients still needed|

## Scoring

Agents are rewarded for each successful delivery to the junction. All agents
share the same goal -- pure cooperation.

## Map

The default map is inspired by Overcooked Level 1-1: a rectangular kitchen with
the junction (serving window) at the top, hubs (cooking stations) on the sides,
element extractors at the bottom, and a miner/scrambler station pair at the top.
Two rows of chests create parallel corridors for agent navigation.

For larger teams (5+ agents), a procedural map generator scales the kitchen
size and station count.

## Variants

### recipes

Adds three alternative elements (oxygen, germanium, silicon) with their own
extractors. All elements cook into heart when 3 are deposited in a hub. Hubs
display which recipe (element type) they currently accept. Recipes follow a
pre-generated random schedule, changing every 50 ticks.

### tips

Adds a bonus reward channel for deliveries. Each successful delivery earns an
additional 0.5x reward on top of the base reward, incentivizing higher
throughput.

### burn

Converted hearts left in hubs too long will burn. Once a heart appears in a
hub, a burn timer (laser) increments each tick. After 40 ticks, the heart
converts to a burned item (decoder). Burned hubs cannot convert until an
empty-handed agent clears the burned item by walking into the hub.

### short_cook

Halves the conversion time from 20 ticks to 10.

### long_cook

Doubles the conversion time from 20 ticks to 40.

### fast_burn (requires burn)

Halves the burn time from 40 ticks to 20.

### cramped_kitchen

Overrides the map with a smaller 10x10 kitchen and ~60% chest fill.

### full (requires recipes, burn)

Combines recipes and burn into a single variant.

## Emergent Behaviors (Expected)

- Division of labor: miner cogs gather elements, scrambler cogs deliver hearts
- Pipeline coordination: keeping hubs continuously fed and hearts flowing
- Chest passing: agents place items on chests for others to pick up
- Gear management: coordinating who has which gear and when to swap
- Burn management: prioritizing heart pickup before hubs burn
