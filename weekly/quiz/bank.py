"""The quiz cards (owner, 2026-12-24/25: a quiz every Saturday, both games, made on GitHub with that day's prices).
Every zoom was looked at by eye. One Piece: ONLY pictures without the SAMPLE stamp = Romance Dawn (checked 2026-12-25: every newer set is stamped).
More weeks: add lines to R3 (card id, group, name, clue word, zoom x, y, how close). The watchdog warns when under 4 weeks are left."""
LOB, MRD, SRL, PSV, DCR, IOC, RD = 23050, 23052, 23053, 23054, 23055, 23056, 3188
SETS = {LOB: ("LEGEND OF BLUE EYES WHITE DRAGON", "Legend of Blue Eyes"), MRD: ("METAL RAIDERS", "Metal Raiders"), SRL: ("SPELL RULER", "Spell Ruler"),
        PSV: ("PHARAOH'S SERVANT", "Pharaoh's Servant")}
# ---------- Yu-Gi-Oh!: 25th Anniversary prints of the classic sets ----------
YGO = {
 LOB: {486054: "Blue-Eyes White Dragon", 486055: "Dark Magician", 486144: "Red-Eyes Black Dragon", 486045: "Gaia The Fierce Knight", 486043: "Flame Swordsman",
       486202: "Exodia the Forbidden One", 486196: "Monster Reborn", 486197: "Pot of Greed", 486118: "Raigeki", 486115: "Dark Hole", 486046: "Celtic Guardian",
       486132: "Mystical Elf", 486139: "Curse of Dragon", 486128: "Trap Hole", 486186: "Man-Eater Bug"},
 MRD: {486240: "Summoned Skull", 486304: "Time Wizard", 486310: "Kuriboh", 486237: "Gate Guardian", 486247: "Harpie Lady", 486472: "Mirror Force",
       486299: "Change of Heart", 486444: "Barrel Dragon", 486479: "Thousand Dragon", 486478: "Heavy Storm", 486314: "Catapult Turtle",
       486435: "Twin-Headed Thunder Dragon", 486257: "Black Skull Dragon", 486446: "Solemn Judgment", 486447: "Magic Jammer"},
 SRL: {486574: "Toon World", 486524: "Relinquished", 486495: "Blue-Eyes Toon Dragon", 486571: "Toon Mermaid", 486572: "Toon Summoned Skull",
       486542: "Mystical Space Typhoon", 486558: "Megamorph", 486531: "Snatch Steal", 486501: "Spellbinding Circle", 486543: "Giant Trunade"},
 PSV: {486603: "Jinzo", 486703: "Buster Blader", 486616: "Call of the Haunted", 486678: "Premature Burial", 486769: "Thousand-Eyes Restrict",
       486754: "The Legendary Fisherman", 486780: "Goblin Attack Force", 486787: "Gearfried the Iron Knight", 486671: "Magical Hats"}}
# ---------- One Piece ----------
# crew: subtype TCGplayer must show, on screen, voice, "ONE OF THEM ..." line, its cards, who is surely never one of them
OP_NAMES = {454512: "Roronoa Zoro", 454513: "Roronoa Zoro", 454516: "Usopp", 454529: "Sanji", 454530: "Sanji", 454544: "Franky", 454545: "Brook",
  454588: "Crocodile", 454589: "Crocodile", 454594: "Crocodile", 454585: "Donquixote Doflamingo", 454586: "Donquixote Doflamingo", 454602: "Donquixote Doflamingo",
  454603: "Donquixote Doflamingo", 454608: "Boa Hancock", 454609: "Boa Hancock", 454622: "King", 454623: "King", 454637: "Jack", 454638: "Jack", 454627: "Kaido",
  454644: "Who's Who", 454646: "Black Maria", 454553: "Ashura Doji", 454570: "Denjiro", 454577: "Raizo", 454560: "Kawamatsu", 454614: "Mr. 1", 454611: "Miss Doublefinger",
  454546: "Marco", 454664: "Shanks", 454665: "Shanks", 454667: "Yamato", 454669: "Yamato", 454607: "Perona", 454606: "Bellamy", 454520: "Cavendish", 454542: "Bartolomeo",
  454522: "Carrot", 454613: "Monet", 454592: "Vergo", 454563: "Killer", 454551: "Kouzuki Oden", 454552: "Kouzuki Oden", 454567: "Shinobu", 454652: "X Drake"}
CREWS = [
 dict(sub="Straw Hat Crew", o1="THE STRAW HAT CREW", q=["ONE OF THEM IS", "NOT A STRAW HAT"], say="Three of these sail with the Straw Hats. One doesn't.", who="the Straw Hats",
      cards=[454512, 454516, 454529, 454544, 454545], odd=[454546, 454664, 454520, 454542, 454522, 454563, 454667]),
 dict(sub="Animal Kingdom Pirates", o1="THE ANIMAL KINGDOM PIRATES", q=["ONE OF THEM IS", "NOT KAIDO'S CREW"], say="Three of these fly Kaido's flag. One doesn't.", who="Kaido's crew",
      cards=[454622, 454637, 454627, 454644, 454646], odd=[454546, 454563, 454606, 454608, 454588, 454664]),
 dict(sub="The Akazaya Nine", o1="THE AKAZAYA NINE", q=["ONE OF THEM IS NOT", "IN THE AKAZAYA NINE"], say="Three of these belong to the nine samurai of Wano. One doesn't.", who="the Akazaya Nine",
      cards=[454553, 454570, 454577, 454560], odd=[454667, 454512, 454622, 454567]),
 dict(sub="The Seven Warlords of the Sea", o1="THE SEVEN WARLORDS OF THE SEA", q=["ONE OF THEM IS", "NOT A WARLORD"], say="Three of these pirates are Warlords. One isn't.", who="the Warlords",
      cards=[454594, 454585, 454609], odd=[454546, 454622, 454520, 454606]),
 dict(sub="Baroque Works", o1="BAROQUE WORKS", q=["ONE OF THEM IS NOT", "IN BAROQUE WORKS"], say="Three of these come from Baroque Works. One doesn't.", who="the Baroque Works agents",
      cards=[454588, 454614, 454611], odd=[454606, 454592, 454613]),
]
ODD_LINE = {454546: "SAILED WITH WHITEBEARD", 454664: "ONE OF THE FOUR EMPERORS", 454520: "BEAUTIFUL PIRATES", 454542: "BARTO CLUB", 454522: "ONE OF THE MINKS", 454563: "KID PIRATES",
  454667: "FROM THE LAND OF WANO", 454606: "BELLAMY PIRATES", 454608: "ONE OF THE SEVEN WARLORDS", 454588: "BAROQUE WORKS", 454512: "STRAW HAT CREW", 454622: "ANIMAL KINGDOM PIRATES",
  454567: "FROM THE LAND OF WANO", 454592: "DONQUIXOTE PIRATES", 454613: "DONQUIXOTE PIRATES"}
ODD_SUB = {454546: "Whitebeard", 454664: "Four Emperors", 454520: "Beautiful", 454542: "Barto", 454522: "Minks", 454563: "Kid Pirates", 454667: "Wano", 454606: "Dressrosa",
  454608: "Warlords", 454588: "Baroque", 454512: "Straw Hat", 454622: "Animal Kingdom", 454567: "Wano", 454592: "Donquixote", 454613: "Donquixote"}
OP_ALT = [454513, 454530, 454552, 454586, 454603, 454589, 454594, 454609, 454623, 454627, 454638, 454665, 454669]  # clean alternate arts, for the price round
# ---------- round 3, in this order: card, group, clue word, zoom x, y, how close ----------
def _y(i, g, h, u, v, k=5.6):
    return (i, g, h, round(.1 + .8 * u, 3), round(.17 + .56 * v, 3), k)
R3 = {"ygo": [_y(486055, LOB, "staff", .72, .73), _y(486304, MRD, "dial", .53, .6, 7), _y(486197, LOB, "grin", .52, .6), _y(486603, PSV, "mask", .45, .17, 8),
  _y(486054, LOB, "tail", .30, .17), _y(486300, MRD, "foot", .35, .78), _y(486566, SRL, "tooth", .4, .27), _y(486045, LOB, "lance", .1, .68), _y(487112, IOC, "smile", .42, .5),
  _y(486196, LOB, "gem", .5, .37), _y(486144, LOB, "jaw", .25, .66), _y(486046, LOB, "helmet", .5, .13), _y(486479, MRD, "beard", .72, .78), _y(486524, SRL, "eye", .41, .47),
  _y(486247, MRD, "wing", .33, .17), _y(486703, PSV, "sword", .24, .27), _y(486202, LOB, "row of teeth", .5, .54, 9), _y(486571, SRL, "arrow", .72, .33),
  _y(486275, MRD, "moon", .84, .22), _y(486780, PSV, "headband", .7, .5), _y(486240, MRD, "horn", .36, .15), _y(486444, MRD, "cannon", .2, .16),
  _y(486314, MRD, "shell", .33, .42), _y(486132, LOB, "crown", .5, .2), _y(486574, SRL, "tower", .5, .32), _y(487277, DCR, "hand", .22, .13), _y(486043, LOB, "hat", .42, .2),
  _y(486495, SRL, "eye", .28, .38), _y(486237, MRD, "emblem", .5, .42), _y(486299, MRD, "wing", .85, .35)],
 "op": [(454588, RD, "scar", .5, .085, 9), (454606, RD, "fist", .35, .66, 4.6), (454667, RD, "horn", .42, .09, 5.6), (454567, RD, "mouth", .5, .39, 6.5), (454622, RD, "flame", .36, .07, 8),
  (454608, RD, "skull", .22, .5, 5.6), (454512, RD, "sword", .24, .27, 5.6), (454546, RD, "smirk", .45, .3, 5), (454607, RD, "sock", .2, .3, 5.6), (454664, RD, "sword guard", .86, .43, 5),
  (454545, RD, "hat", .5, .09, 6), (454638, RD, "braid", .25, .45, 5.6), (454585, RD, "coat", .15, .35, 5), (454544, RD, "jaw", .38, .36, 5), (454646, RD, "earring", .42, .27, 6.5),
  (454522, RD, "ear", .53, .14, 5.6), (454613, RD, "wing", .25, .3, 5.6), (454627, RD, "eye", .47, .12, 8), (454520, RD, "hat", .5, .17, 5.6), (454614, RD, "symbol", .47, .42, 6),
  (454577, RD, "hand", .72, .2, 5.6), (454592, RD, "beard", .43, .17, 6.5), (454516, RD, "eye", .36, .22, 6), (454644, RD, "glove", .35, .12, 5.6), (454563, RD, "blade", .2, .2, 5.6),
  (454652, RD, "mask", .5, .2, 7), (454551, RD, "fist", .19, .09, 6.5), (454542, RD, "grin", .44, .25, 7)]}
NAMES = {**{i: n for s in YGO.values() for i, n in s.items()}, **OP_NAMES, 486300: "Baby Dragon", 486566: "Hungry Burger", 487112: "Ojama Yellow", 486275: "Magician of Faith", 487277: "Vampire Lord"}
