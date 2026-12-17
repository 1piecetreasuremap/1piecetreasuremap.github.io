---
name: ygo-combo-analysis
description: Analyze Yu-Gi-Oh card combos by pulling actual card text from the official database (db.yugioh-card.com) and deriving turn 1 lines step by step. Use when user asks about Yu-Gi-Oh card effects, deck combos, first-turn lines, archetype breakdowns, or mentions cards/archetypes like Magistus, Sky Striker, Branded, Kashtira, Spright, etc. Also triggers on "遊戲王"、"combo"、"先手"、"卡組分析".
---

# Yu-Gi-Oh Combo Analysis

Core principle: **LLM memory of Yu-Gi-Oh card effects is unreliable** (cards get errata'd, new cards released, similar names confuse). Always pull actual text before reasoning.

## Step 0: Never trust memory

If the user names a specific card, do NOT describe its effect from memory. Pull it from the database first. If you write "I think this card does X" or start describing effects without having fetched them, you are about to make things up.

## Step 1: Fetch card data

Use the bundled `ygodb.py` script (lives next to this skill) to pull from db.yugioh-card.com.

```bash
# Single card (you need the cid — get it from user's URL or search first)
python3 .claude/skills/ygo-combo-analysis/ygodb.py --cid 20732

# Find cid by name
python3 .claude/skills/ygo-combo-analysis/ygodb.py --search "Spenta"

# Bulk fetch an entire archetype into markdown (best for combo work)
python3 .claude/skills/ygo-combo-analysis/ygodb.py --bulk "Magistus" --output /tmp/magistus.md
```

The bulk markdown includes: attribute, level/rank/link rating, link arrows, ATK/DEF, type, spell/trap type, full effect text, printings, official URL.

If the user provides a db.yugioh-card.com URL, use WebFetch directly instead of the script.

## Step 2: Read the effect text mechanically

For every card, identify these 5 bits before reasoning:

| Check | Common trap |
|---|---|
| **Cost vs Effect** | Discard/banish as cost can't be negated by "negate effect" cards |
| **"You can" (optional) vs mandatory** | Optional triggers can be intentionally skipped to preserve resources |
| **Timing**: When / If / Quick Effect | "When" misses timing; "If" doesn't; Quick Effect works opponent's turn |
| **HOPT scope**: "each effect" vs "effect" | "each" = each individual effect HOPT; "effect" = whole card HOPT |
| **Target restrictions**: level / attribute / type | e.g. "except a Level 4 monster" — easy to miss |

## Step 3: Track state like debugging code

Write down state after every step. Don't rely on memory mid-combo.

```
Field: <monsters, S/T zone>
Hand:  <cards>
GY:    <cards>
Banished: <cards>
Extra: <cards remaining>
HOPT used: [Card1 effect①, Card2]
Normal Summon: [available / used]
Link Zone / EMZ: <state>
```

## Step 4: Identify the archetype's core mechanic

Every archetype has ONE central action. Combos revolve around it.

| Archetype | Core mechanic |
|---|---|
| Magistus | Monster ↔ Equip Spell swap |
| Sky Striker | Empty main monster zone unlocks effects |
| Branded | Banish from GY as Fusion material |
| Kashtira | Banish opp cards face-down, lock zones |
| Spright | Level 2 / Rank 2 / Link 2 chaining |
| Tearlaments | Mill-to-GY + GY Fusion |

When a new card enters the archetype, ask: what does it contribute to the core mechanic?

## Step 5: Find the engine cards

Only 2-3 cards drive the real combo. The rest are support/extenders. Look for:
- **Searchers that don't consume Normal Summon** (hand-discard triggers, "add to hand → SS self")
- **Free-SS on trigger** (e.g. Crowley Gifted)
- **One-card combo starters** (SS + search + Fusion/Synchro material in one effect)

Once engine is identified, every other card is evaluated by whether it extends the engine or provides disruption.

## Step 6: Reverse-engineer from target board

Decide the goal board first, then derive steps backward:

1. **How many disruptions?** (First turn usually 2-3: negate + remove + pop)
2. **Which categories?** (Monster effect negate? Destruction? Attack reaction? Banish?)
3. **What pieces go where?** (Field, S/T, GY as material reserves)
4. Derive the steps that produce those pieces.

Then verify from the top: do those steps work with the stated hand?

## Step 7: Stress-test against hand traps

For every combo, ask: "If opponent uses **Ash Blossom** / **Maxx 'C'** / **Nibiru** / **Infinite Impermanence** at the first-search / first-SS / 5th-SS / key-effect points, does the combo survive?"

Good combos have branching — multiple entry points that don't all die to one hand trap.

## Step 8: Double-check the cited rule

When combos rely on subtle rules interactions (e.g., "Monster Card while in S/T zone retains its card type"), state the rule explicitly and point the user to where it's written (card text or official ruling). Magistus specifically abuses this rule via Zoroa Calamity's passive.

## Output format

When presenting a combo to the user:

1. **Starting hand** (exact cards)
2. **Numbered steps**, each with:
   - Action taken (with effect reference)
   - State after
3. **Final board** — table of pieces and what each does
4. **Disruption list** — what opponent cannot do
5. **Extension notes** — what a 3rd/4th card enables
6. **Brittle points** — which hand traps break this line

Every step's legality must trace back to verified card text. If a step relies on a card you haven't fetched, STOP and fetch it first.

## Anti-patterns (learned from failure)

- ❌ "I think Rilliona searches a monster..." — fetched Rilliona, she searches Spell/Trap
- ❌ "Ninaruru is Level 6..." — she's a Rank 4 Xyz
- ❌ Writing combos before fetching half the Extra Deck targets
- ❌ Forgetting that equipping from Extra Deck consumes the Extra monster
- ❌ Ignoring HOPT: using the same effect twice in one combo
- ❌ Assuming "You can" effects MUST trigger — they're optional
- ❌ Claiming turn-1 combos that require opponent monsters (e.g. Omega's banish effect)

## The one-line summary

> Fetch → Parse → Identify engine → Reverse-engineer board → Track state → Verify each step → Stress-test hand traps
