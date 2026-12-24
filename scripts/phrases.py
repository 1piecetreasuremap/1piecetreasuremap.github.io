"""Our own opening lines (owner, 2026-12-24: "I don't want any two captions to be the same ... We want always something new").
The cloud writes new ones every morning (data/captions.json "lines"); these are used when those run out. captions.py never uses
one twice while another is left, and logs every line in data/caption_log.json.

Market Watch: {up} {ub} {un} = today's biggest riser, before, now; {down} {db} {dn} = biggest faller; {gain} {loss} = dollars;
{rich} {rn} = the most expensive card on the list. Reveals: {name} {set} {date}. Trackers: {set} {shown} {total} {left}. Products: {name}.
No questions, no calls to action, no hashtags, never starting with a card name."""

MARKET = """Quiet market, then {up} happened: {ub} to {un}.
One night, {gain} more. That's {up} for you.
You could grab {up} for {ub} yesterday. Today it's {un}.
Good day for {up}. Bad day for {down}.
Ouch. {loss} gone from {down} in a single day.
The binder page with {up} on it just got better.
Somewhere a {down} owner is refreshing the page and sighing. {dn} now.
Today's winner: {up}. Today's wallet damage: {down}.
Prices never sleep, and {up} sure didn't last night. {un}.
If {up} is in your bulk box, congratulations: {un}.
The elevator went up with {up} and down with {down}.
File this under things nobody saw coming: {up} at {un}.
The waiting game paid off. {down} slid from {db} to {dn}.
Heavy hitter on the list today: {rich} at {rn}.
Patience looks smart today. {down} is down to {dn}.
From forgotten to {un}: {up} had a day.
Green for {up}, red for {down}, and plenty in between.
Not a fun day to be holding {down}: {db} to {dn}.
Yesterday's price on {up} was {ub}. Say goodbye to it.
Gravity found {down}. {db} down to {dn}.
Blink and you missed it: {up} added {gain} overnight.
Sellers of {up} are smiling. Buyers of {down} are too.
Two very different moods today: {up} at {un}, {down} at {dn}.
Some cards whisper. {up} shouted its way to {un}.
A sleepy {ub} card woke up as a {un} card. That's {up}.
The number of the day is {un}, and it belongs to {up}.
Plot twist in the price list: {down} dropped {loss}.
Old cards, new prices. {up} leads the way at {un}.
Red numbers aren't bad news for everyone. {down} is {dn} now.
Top of the chart today: {up}. Bottom of it: {down}.
Even {rich} made the list today, sitting at {rn}.
Someone's trade binder just gained {gain}, thanks to {up}.
The rollercoaster stops here today: {up} up top, {down} down low.
Chaos in the price list again, with {up} leading it at {un}.
Overnight glow-up: {up}, {ub} to {un}.
Rough landing for {down}, which lost {loss} since yesterday.
Collectors of {up} woke up a little richer: {un} each.
A tale of two cards: {up} climbed to {un} while {down} sank to {dn}.
Hold on to your sleeves. {up} just touched {un}.
Discount season came early for {down}: {db} yesterday, {dn} today.
Forget the weather, here's the real forecast: {up} hot, {down} freezing.
Small card, big jump: {up} is {un} now.
Not every hero wears a cape. {up} wears a {un} price tag.
Bad news for late buyers: {up} is already at {un}.
Good news for late buyers: {down} is only {dn} now.
The quietest card in the binder made the most noise today: {up}.
Dust off the old boxes, {up} is worth {un}.
Whoever sold {up} yesterday is having a long day.
Whoever sold {down} yesterday is having a great one.
The floor gave out under {down}: {dn}.
Two cards, two directions, one wild day: {up} and {down}.
Watching {down} fall from {db} to {dn} was not on today's plan.
If prices had a soundtrack, {up} would get the drop.
Sharp turn for {down}, right off the {db} road.
Every binder has one card like {up}. Today it paid off.
The list opens with {up} and closes with {down}.
Momentum belongs to {up} right now.
Cheaper than yesterday, and by a lot: {down} at {dn}.
Someone out there bought {up} for {ub}. Respect.
Big mood swing in the market: {up} up {gain}, {down} down {loss}.
The kind of jump that makes you check your boxes: {up} at {un}.
It took one day for {down} to lose {loss}.
Keep an eye on the red side too, {down} is at {dn}.
The spotlight moved to {up} today.
Numbers don't have feelings, but {down} owners do.
A little drama at the top, a lot at the bottom. {down} lost {loss}.
Card shops will need a new sticker for {up}: {un}.
Straight up like a rocket, that's {up} at {un}.
Straight down like an anchor, that's {down} at {dn}.
Three words for {up} today: up, up, up.
Even the expensive end moved: {rich} sits at {rn}.
Deck builders win today, {down} got cheaper by {loss}.
A new day, a new number next to {up}: {un}.
Fortune favors the hoarders. {up} went from {ub} to {un}.
One card stole the show and it was {up}.
The biggest slide of the day belongs to {down}.
Trade tables just changed: {up} asks for {un} now.
Tough crowd for {down} today, {db} turned into {dn}.
The market picked a favorite and it's {up}.
Hidden in a long box near you: {up}, now {un}.
Wild swings, small cardboard. {up} is up {gain}.
Under the radar at {ub}, on everyone's list at {un}: {up}.
Yesterday's {db} is today's {dn}. Sorry, {down}.
Pour one out for {down}. {loss} lighter since yesterday.
Lucky day for anyone sleeving up {up}.
Behold the power of one day: {ub} became {un} for {up}.
A clean {gain} jump puts {up} in first place.
Top shelf today: {rich}, {rn}.
Turns out {up} had one more trick left.
Cold shower for {down}, sunny day for {up}.
Market says yes to {up} and no to {down}.""".split("\n")

TITLES = """This {ub} {game} Card Is {un} Now 😳
{game} Cards That Blew Up Overnight 📈
From {ub} to {un} in ONE Day | {game} Prices
The {game} Card Everyone Forgot Hit {un}
{loss} GONE Overnight | {game} Prices 📉
This {game} Card Woke Up Today 👀
One {game} Card Is Flying, One Is Falling FAST
{game} Prices Went Crazy Today 🔥
A {un} {game} Card Hiding in Your Bulk Box
{game} Cards Getting Cheaper Today 👀
{game} Cards Nobody Expected to Move
The Worst {game} Card to Hold Today 💀
Your Old {game} Cards Just Changed Price
This {game} Card Fell to {dn} Overnight 😬
Today's Wildest {game} Price Jump 🚀
{game} Winners and Losers of the Day ⚔️
That Dusty {game} Card Is Worth {un} Now
{gain} More in One Night | {game} Cards 💰
The {game} Market Did NOT Sleep Last Night
The {game} Prices Everyone Missed Today 👀""".split("\n")

REVEAL = """Fresh off the reveal: {name} 👀
{set} just got more interesting.
Say hello to {name}.
Another piece of {set} is out in the open.
New art, new effect, same excitement: {name}.
The {set} reveals keep coming, and this one has some art on it.
Make room in the binder for {name}.
First look at {name} 🔥
{set} isn't done surprising people.
Look who just walked into {set}: {name}.
Brand new {game}, straight from the reveal table.
This is {name}, and it looks fantastic up close.
Save a deck slot. {name} is coming.
The curtain is up on {name} 🎭
Today's {game} news comes with a picture.
{date} just got a little further away. {name} looks that good.
A new face in {set}.
Zoom in on this one: {name}.
{name} has entered the duel.
One more secret out of {set}.
Hot off the press: {name} 📰
Deck builders, meet {name}.
{set} keeps cooking 🍳
Nobody had {name} on the list this morning. Now everybody does.
Straight into the wishlist it goes: {name}.
The art team did not hold back on {name} 🎨
{name} just walked out of the shadows.
A closer look at {name}, straight from {set}.
Some reveals are nice. {name} is a statement.
Put {name} on the big screen.
The {game} family got bigger today. Welcome, {name}.
{name} is here and the sleeves are nervous.
Pause everything, there's a new {game} card.
{set} opened the door and {name} came through.
Pretty sure {name} was drawn to be stared at.
The newest arrival from {set}: {name} 🛬
Fresh ink: {name} 🖋️
Coming {date}: {name}.
{date} is the day {name} lands 📅
Turn the brightness up for {name} ✨
A quiet reveal with a loud card: {name}.
{set} sent a postcard, and {name} is on it.
Look at the details on {name} 🔍
Your next binder page might start with {name}.
New card day, courtesy of {set}.
{name} showed up and the room got quiet.
Straight out of {set}, still warm.
Hello world, says {name}.
Sleeves ready. {name} is on the way.
The {set} lineup has a new name in it: {name}.
{name} knows how to make an entrance 🚪
There's new, and then there's {name}.
Fan art? No, that's the real {name}.
Mark this one in {set}: {name}.
The reveal pile grows, with {name} on top.
Another day, another gem from {set} 💎
Drumroll for {name} 🥁
Off the printing press and into your feed: {name}.
{set} looks better with {name} in it.
Name to remember before {date}: {name}.""".split("\n")

TRACKER = """{shown} down, {left} to go in {set}.
{set} is filling up fast 🗺️
The {set} puzzle has {shown} pieces on the table now.
Only {left} secrets left in {set} 🤫
Every known card of {set}, all in one place.
The {set} checklist just got longer: {shown} of {total}.
Here's how much of {set} is out in the open.
{left} empty spots left on the {set} map.
Counting down {set}, one reveal at a time.
From blank page to {shown} cards: {set} so far.
All of {set} up to this minute 👇
The fog over {set} is lifting: {shown} cards visible.
Half the fun of {set} is watching this list grow.
{set} status: {shown} known, {left} still hiding.
Set size {total}. Seen so far {shown}. The suspense is real.
A few more names off the mystery list for {set}.
{set} is slowly showing its whole hand 🃏
{left} blanks to fill before {set} is complete.
Page by page, {set} is coming together.
The {set} roll call is up to {shown}.
Mystery meter for {set}: {left} cards.
If {set} were a movie, this would be the cast list 🎬
Collectors, the {set} wall just got a fresh coat of paint.
{shown} faces, {left} silhouettes. That's {set} today.
Sneak peek season continues for {set}.
Another update, another look at {set} from top to bottom.
{set} at a glance, hidden slots included.
The gaps in {set} are getting smaller.
What we know about {set} fits in these pictures.
Progress bar for {set}: {shown} out of {total} ⏳
Card by card, {set} steps into the light.
Fresh map of {set}, straight from the latest reveals.
The guessing game for {set} is down to {left}.
Scroll through {set} the way it looks right now.
Your {set} cheat sheet, updated.
{set} still has {left} surprises in the box 🎁
Somewhere between teaser and full set: {set}, {shown} cards in.
The big picture of {set}, literally.
{total} slots in {set}, and {shown} of them have a face.
One look and you're caught up on {set}.""".split("\n")

PRODUCT = """New on the shelf soon: {name} 📦
Start saving. {name} is on the way.
Mark the calendar for {name} 📅
Something new just showed up on the release list: {name}.
Sealed collectors, this one's for you: {name}.
The next box to look forward to: {name}.
Another reason to clear some shelf space: {name}.
{name} is official now 🔔
Release list update, and it's a good one: {name}.
Future you is going to want {name}.
There goes the budget. {name} is coming.
Coming to a card shop near you: {name}.
Just announced: {name} 👀
The wishlist grows again with {name}.""".split("\n")

NOTES = """TCGplayer market prices. A guide, not buying advice.
Prices from TCGplayer. Just a guide, not buying advice.
Numbers: TCGplayer market price. Not buying advice.
Market prices by TCGplayer, for reference only. Not buying advice.
Based on TCGplayer market prices. Not a tip to buy or sell.
TCGplayer market prices, and they change daily. Not buying advice.""".split("\n")

HEADINGS = """Going up|Going down
On the rise|On the slide
Winners|Losers
Climbing|Dropping
Hot today|Cold today
Good day for|Rough day for
More expensive|Cheaper
Up since yesterday|Down since yesterday
Gaining|Losing""".split("\n")
