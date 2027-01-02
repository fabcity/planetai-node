# The Place door
<!-- checked: v0.94.0 -->

Place is the ground around the node as a small GIS, built like a layer cake: the sky at the top, the ground at the
bottom, and between them a map drawn from data the node keeps on its own disk and geometry it computes itself. It is
one of the five doors of the earlier page, at `/?layout=doors#place`, and the new page has
[its own Place](dashboard.md#place-on-the-new-page). Nothing from inside the house is listed or drawn here.

These packs feed the ground. The `place` pack fetches everything within 1,500 m of the node from OpenStreetMap into
PostGIS. Every month it summarises what stands inside `PLACE_RADIUS_M` (1,000 m): buildings and the ground they cover,
shops, schools, clinics, kilometres of road, the share of green, the walk to the nearest of each. With credentials,
`earth-engine` adds Google Open Buildings footprints and the yearly building count since 2016; `earth` adds the
AlphaEarth year compare, `terrain` the Copernicus DEM, and `surface-heat` the ground's heat from Landsat and MODIS. The
`hydro` pack adds the rivers and basins, the `energy` pack the power grid, the `supply` pack where the water comes
from, and the `index` pack the city's row on the Fab City Index.

## Turn it on

The place pack runs code, so it needs the switch once. If Set up › Packs loads only some packs, keep `place` among
them first, or the commands below install libraries for a pack that never polls:

```bash
planetai config set PACKS_ALLOW_CODE 1   # or Set up › Packs, which asks once before saving a key that runs code here
planetai packs install                    # builds every loaded pack's libraries into the image, once
planetai restart
planetai run place verify                 # PostGIS, OpenStreetMap, Earth Engine, Open Buildings: each step named
planetai run place basemap                # the street map, kept on the node's disk
```

The first poll fetches the 1,500 m from the Overpass API; later polls recompute from what is stored, and every
`PLACE_REFRESH_DAYS` (30) it fetches again. `planetai run place refresh` forces one, and counts the satellite's buildings again as well. Every command and
setting is in [the place pack](packs-reference.md#place).

## The head

The head gives the cell's id, resolution, edge and area, and the node's position for a
screen with the token. Under it is a line to ask the node about this place (press `/` to get there; `UI_ASK=off` removes it) and
**Tools**. Below that are the layers on the left and the screen beside them.

## The layers

On the left is a list of what the node can show about the ground around the house.
The sky is at the top of the list and the ground at the bottom. Its headings, in order, are results, microclimate,
flows, built, animals, plants, soil, water, ground and frame, and each says how many of its rows are on, or none yet.
The list opens with a line that says what a press does. A row is one line with a switch, a name and a word for where
it comes from. The switch is filled, with its knob to the right, when the row is on, and hollow, with its knob to the
left, when it is off. A row that cannot switch has a dotted mark where the switch would be. That is a row this node
does not hold yet, with its source beside it, such as canopy, soil, terrain, geology, the flows log, or samples of soil
and water, and also a row that is not here or needs the live map. A row that waits for the token has a dashed mark. Under a row that is on, a slider marked opacity sets how strongly it is drawn.
Press a row to switch it on or off. The line under the screen then says what the row draws and where it comes from,
and if the row cannot draw, why: **token-only**, **not here**, **live map**, or **zoom in** and **zoom out**. Six rows
start on: this house's outdoor kit, the public stations, the species, the cell the node stands in, the street map
and the images. Once the hydro pack has fetched them (`planetai run hydro fetch`), two more rows wait under water:
Rivers draws them wider with each order and Basins the level-12 basins, the node's own brighter, and a tap on a
river gives its flow, the ground it drains and how far it runs to the sea. Once the terrain pack has fetched the low points (`planetai run terrain fetch`), **Water gathers** waits there too, off at first. With the supply pack on, **Water supply**
waits under built, off at first: the water works round the node and the origins of the sources the keeper stated.
On a house the works' points go only to the keeper, so a screen without the token draws none. A printed sheet draws the
mapped works on a community node and nothing of the supply on a house, and never a point the keeper typed. A tap on a work gives its
kind, its name and who runs it. With the energy pack on, **Power grid**
waits under built: the grid's plants, sized by what they can make, its substations and cable heads, and seven
cells, the one the node stands in and the six around it, with how many MW are made in each. Its line counts the plants
and substations on the grid and says how far the nearest one is. The points and the cells need the screen's token.
Nothing from inside the house is listed or drawn on Place, and neither are the rooms.

## The screen

In the middle is the map, on a black screen that stays black on the light page and the dark one. It
opens on the satellite where the node holds it, and a switch at the bottom right changes the base. The satellite is
Sentinel-2 at 10 m, so from Block scale in the street map takes over, with a drone flight on top where somebody flew
one. Zoomed out, a pin
marks each drone flight the node holds. The hour is a pill at the top, the node's last reading, or the wind's hour when
the wind is on. The scale rungs, street, block, cell, village and district, are at the bottom left and the credit at the
foot. A cell that may leave the machine is dotted. On the right edge are **Map only**, **Full screen**, back to the
node's cell and **Download**. The keys on the screen are 36 px with a mouse and 44 px on a touch screen. On a narrow
screen the rungs show only their number. Narrower still, the base switch moves above them and the hour above the zoom.

## Drawing

With the token, the keys on the screen's left edge are **Select** (V), **Marker** (M), **Line** (L),
**Area** (A), **Note** (N), **Image** (I) and **Undo** (⌘Z or Ctrl+Z). They stand under the word Draw, and each shows
its icon, its name and its letter, and Undo's is Ctrl+Z off a Mac. On a screen narrower than 760 px the names fold away and the letter sits in the
key's corner. Each press on the map adds a point, and a marker
or a note is done with one. A line ends on a double press, an area when you press its first corner again. Enter adds a
point at the map's centre, and Enter again without moving finishes the shape, so the keyboard alone can draw. Backspace
takes a point back, Esc drops the shape. The readout beside the keys is a small chip with the tool, the open map, a dot
in the colour and the length or the surface as you draw, then the node's own measure once it is kept. Press the chip
for the six colours and a line on what to do, and press it again or Esc to fold them. With Select, press a drawing
for its label, note, colour and image, and the colours open by themselves. Press a
point and then its new place to move it, or use the arrows, with `.` for the next point. An image stays on this node,
the map only says which one.

## Your maps

**Your maps** sit at the top of the left column. Every drawing goes into one, kept on this node, and each drawing,
change, download and share is a row in the ledger on Data. **Download** gives the screen as a PNG with its credit and a
scale bar, and the open map as GeoJSON for QGIS, KML for Google Earth, or DXF for CAD in metres, in the node's UTM zone.
**Everything on the screen** gives the PNG and each map on the screen in all three. **Share** sends a map to the node
upstream. The first press says what goes, every drawing at its exact place with its labels, notes and measures, and
who can see it upstream. Upstream the node is the map's owner, and who drew each drawing stays here. The second press sends it. If a drawing touches the cell the house stands in, a shared map stops sending until
you press Share again. **Stop sharing** ends it, and this node asks the node upstream to delete the map.

The notes of a map also come as a spreadsheet, with each one's number, day, words and how far it is from the middle of
your cell. The page has no button for it yet, so you ask by the address, `/place/maps/<the map's number>/notes.csv`,
with the act token or the admin token. It holds no coordinates, and a note that touches the cell your house
stands in comes with its words and no place.

**A photo on a shared map** goes up as words. The node upstream gets what took it, its note, the words you gave it on
Data › Images and the day it was taken, and the picture stays here, with where it was taken and who took it. The node
upstream can ask for the picture. The ask reaches this node within the hour and sits at the top of your maps, with who
asked and for which drawing. **Send** gives them the picture once, **No** keeps it here, and both go in the ledger.
Unshare the map, take the image off the drawing or delete the photo, and the node upstream deletes its copy.

On a node that takes maps from others, a child's drawing with a photo says what the photo is, and **Ask for the photo**
asks for it. It comes when somebody there presses Send, and only the people with this node's token can see it.

To answer an issue from Now, open the drawing's form, choose the issue, say what you did in your own words and press
**Tie it**. The rain garden you drew then counts as what you did about it, as Done does on Now.

## Print the place, or save it as a PDF

At the foot of Place a block says what the report is and opens it: **Open the report** for the light sheet and
**Dark version** for the black one. **Report, to print or save as PDF**, the last line in **Download**, opens the place
as a sheet to print, with the pages of the report after it. **Place report** in Tools opens the same. The sheet is what the screen showed when you pressed it: the scale in view, the
layers that are on, the satellite or the streets, and the maps on the screen. To print the node's cells, go to Cell
scale first, with the token.

The map sits in a black frame with a grid in metres, labelled from 0 m along its left and bottom edges, a scale bar
under it and a north arrow. Beside it are the node's name and the scale, each layer that is on under its part of the
layer list with where it comes from, your maps on the screen with their colours, the centre and id of the node's res-8
cell, the sheet's width, the grid's step and the credits.

The pages after the sheet are A4 upright, and each has a head line with the place's name and its page number. The
name is `PLACE_NAME`, or the node's name while that is empty.

After the reading's pages comes What is coming: one row a day from the forecast, with the highest hour of fine dust,
the hottest hour as it feels, the day's rain with its hours, and the highest waves. A day with hours over the WHO line
for fine dust or over the node's heat line says how many, and under the table a sentence says what each column and its
line mean. It is a forecast from weather and air models, and the page says so. A node with no forecast has no such
page. The rest follow.

On a community node set to `SHARE_LEVEL=open` a reader with no token gets the whole report: the picture, the reading
and these pages. A house gives the picture and the reading only to a screen holding its token.

1. The place in figures. These are the rows under the map on Place, with the yearly figures, Rivers, Water supply and the city's Fab
   City Index row. Where the Index has read the city, a line gives the address of the city's own Index report.
2. What the node holds about its place. Each row of the layer list stands under its heading as held, held in part, not
   yet, or withheld without the token, with where it comes from and, for an empty row, the command that fills it.
3. What changed, year on year. The satellite then and now, the hectares that changed and the buildings the satellite
   counts, a picture a year (a bar a year until `timelapse --outline` has run). A node with no satellite years has no such page, and the pages are counted without it.
4. Sources and how to cite. Every credit the sheet and the pages owe, with its licence, then a line to cite the report
   by, with the node's name, its res-8 cell, the PLANETAI version and the date. When the map comes from OpenStreetMap,
   a line says that it is a Produced Work under the ODbL, so it carries the credit and nothing more.

Each figure keeps its word, live, partial, model or cached, as it has on Place.

You can also ask for it. Type "make me the place report" in Ask, on a screen holding the token, and the answer has a
button, **Open the Place report**, that opens it. Ask for it on Screen and it opens on Screen. You still press Print.

### The reading, and ways to improve the place

On a screen holding the token, two pages come before the figures.

**A reading of this place** says what kind of place this is, under five headings: the region it belongs to, what the
land allows, what people here need, how the place behaves, and the life of the street. Each sentence rests on a figure
the node holds, such as the basin the rain leaves by, how much of the grid's power is burned, the green ground within
a kilometre, or the buildings the satellite counts against the ones on the public map.

**Ways to improve it** lists four to six things worth doing here. Each has its reason, with the figures, a first step
that a household, a neighbourhood council or a lab can start this month, and the nearest lab when the node knows one. Under its title
each carries a layer of the Fab City Full Stack and one of its key actions: map and research, experiment, or rethink.
The page ends with what the reading cannot see and what fills each gap. A node that holds little is given four things
to map first.

Under each title a line says who wrote the page and when, and the block at the foot of Place says the same in one line. Every node writes its own reading from rules, with no model
and no network. When Set up › Model has a model on your own network, the report's bar shows **Write a fuller reading**
to a screen holding the admin token. Press it and the node asks that model, which takes a few minutes. The node keeps
the text only if every figure in it is one the node holds. If not, it says why, and its own reading stands. The node
does not send this to a model outside your network, and the small model on the node itself does not write it.

With the supply pack on, the reading can say where the water comes from: that it is piped by the first source, from works
some kilometres away and in which basin, or that it comes by truck, from a well, from a spring, from rain kept off the
roof or bought bottled. When the first source fails at times or often, a second line says so. It names what fills the
gap only when the second source is of a different kind. The reading then offers a way to improve the place, "Count the
days the tap is dry": keep a tally on one street for a month, with each dry day, each truck bought and what it paid.

Distances in the reading are whole kilometres, and what comes from the public map covers a kilometre round the node,
so nothing in it is closer than the res-8 cell. A report opened without the token has no reading. The sources page
credits the sources behind the figures in it.

**Paper** draws the map in the light palette, and the sheet starts there. **Screen** draws it black, as Place does.
Changing it goes back to the map for a moment to draw it again. **Print or save as PDF** opens the browser's print with
A4 already set, landscape for the sheet and upright for the pages, and Save as PDF there gives you a file. Nothing is sent anywhere. The browser makes the PDF on
your own machine. **Back to Place** returns to the map.

The house is blurred on the sheet, even with the token. Your outdoor kit, the model points and any image taken inside
the house's res-10 cell, about 130 m across, are drawn as that cell, filled, never at their points. The rings are left
off, because they are drawn around the house. Your drawings stay as you drew them. No text on the sheet is closer than
the res-8 cell the node publishes, on the sheet or on any page, and no page lists the species found here. Without the
token there is no map of the house, and the sheet says so where the map would be. The pages then carry what the screen
shows without the token: the layer list with its sources and the yearly figures.

## The PDF a community node prints

A community node can print its Place report to a PDF every morning, so a link in the weekly message opens the same
file for everyone. It holds the report's sheet and pages as a stranger's screen draws them, because the printer opens the report with no token, the way any
reader of the node does.

Turn it on with `planetai printer on`. It starts a container, `printer`, that prints at 06:00 node time and at start
when nothing was printed today. `PRINT_AT` changes the time ([Configuration](configuration.md)). The node serves
the newest file at `/place/report.pdf`, and the foot of Place and Set up › System link to it. The weekly message
links it when it was printed in the last 8 days. Until the first print the address answers `404`.

Before it saves a file, the printer reads the text of the report. If the text speaks about a house (`this house`,
`the house`, `your house`, `household`, `indoor`, or `rumah ini`, `rumah tangga`, `dalam ruangan`), it does not print.
A place name such as "Guest House" on the map does not stop it. A print that fails or is stopped leaves the last good
PDF in place and writes the reason to `out/reports/place-report.json`.

Only a community node at `SHARE_LEVEL=open` prints. A house node refuses, and has no `/place/report.pdf`.

| Command | What it does |
| --- | --- |
| `planetai printer` | Says whether the printer is on, when it last printed and how many pages, and why the last try failed. |
| `planetai printer on` | Builds and starts the printer. |
| `planetai printer off` | Stops it. The files in `out/reports` stay, and the node keeps serving the newest PDF. |
| `planetai printer now` | Asks for a print at once and waits up to 300 seconds for the answer. |

`planetai doctor` has a line for it while the printer is on, and turns amber when no PDF is under two days old. The
files are `place-report.pdf`, `place-report.prev.pdf` (the one before) and `place-report.json`, all in `out/reports`.

## Folding

The layers fold by the arrow on their edge, or `[`, into a strip with their name. `\` or **Map only**
folds them and the screen takes the window, and **Full screen** or F takes the whole display. This browser remembers
the fold. On a phone the keys run along the bottom of the screen.

## What you selected

Under the screen one line says what is in view. Press a station, an image, a place to make or a cell and the line
gives its facts, and with the token how far it is from the node and which cell it is in. A station of this house says
it counts toward the cell; a public one is shown and never counted. Below it is the list around the house, nearest
first, with the distance in metres measured by the node (`GET /geo/measure`, and `GET /nearby` for public stations).

## The cells it covers

The node stands in one resolution-8 cell, its home. How many more it has depends on what the node is for. A sensor of
yours counts as this node's own only inside them.

A private node, for a home or a business, has its own cell and whichever of the six touching it you claim, seven at
most.

A community node covers nineteen cells at least, its own and the two rings round it. One that holds fewer takes the rest
when it starts, without asking anybody, and writes one line in the ledger on Data. It grows from there to 500 cells at
most, one cell at a time or by a limit you draw ([Maps and cells](api.md#maps-and-cells)), and never goes below
nineteen. Its cells stay joined in one piece, and a person chooses them, never an agent.

The node fetches the map of each cell one at a time, nearest first, one a poll, so nineteen take about an hour and a half
at the default five minutes a poll. The page works while they come. A cell that fails is tried again an
hour later. If only the satellite doesn't answer, the cell still gets its map, and its satellite buildings come with the
next monthly refresh.

At Cell scale, with the token, the Node cell row draws the cells. Home and the held cells have a solid line, a claimed
cell a dashed one, and an open one, which only a private node has, a grey dotted one. Press a cell and the line under
the screen says its state, with **Claim this cell** on an open one and **Release it** on one that is claimed or held.
Home is always the node's and has neither, and a community node at nineteen refuses a release and says why. A claimed
cell is held once one of the node's own sensors has a reading in it in the last 24 hours, and goes back to claimed after
a day with none. The node works this out each time it is asked and never stores it. A kit in a cell you claim counts
from its next poll, and stops at its next poll after you release the cell.

The line under the screen also says how many are held, home among them. Each claim and release is a row in the ledger on
Data.

The first time a node reads its cells, it claims each neighbour where one of its sensors stood within 500 m of it, the
old line, so no sensor that counted before stops counting.

## The territory

On a community node the map opens on its territory, the seven resolution-7 cells around it, drawn as the 49
resolution-8 cells inside them. They differ from the cells it covers, which show at Cell scale. Its own cell is
filled in blue. A home that sends to it fills the cell it stands in,
never its point. A cell with a public station has a solid outline, and one with a radio the mesh gateway hears a
dashed one. A cell where one of the node's own sensors was heard in the last 24 hours is a light blue, and every
other cell is not read yet. When one cell holds more than one of these, the first in that order is drawn.

Under the screen a line counts them, "The territory: 49 cells, 6 read", with one swatch for each kind of cell. A
home or a station outside those seven resolution-7 cells is neither drawn nor listed there; the map's marks and
Data › Sensors name it. A private node's map has none of this.

## The tools

**Tools**, beside the ask line, opens a menu of what the node can do with this place. **Rings and
distance** draws the 2, 5 and 15 km rings from the node's point. **From the house** measures from the node's point to
any point you press. **Pull** asks the node what it holds about an area: press cells at the scale in view, press one
again to drop it, or choose one of your drawn areas, then press **Pull**, up to 500 resolution-8 cells. The answer
comes under the screen. First the node's own sensors, read only in its home and held cells, then the neighbouring
nodes' sensors, which no node sends yet, then one block for each pack that answers for an area. Hydro gives the rivers
and basins it keeps. Eyes, with `SPECIES_MATCH=on`, gives how many open records GBIF holds of each species there, and
sends GBIF the area's outline. Forecast, with `FORECAST_OPENMETEO=1`, gives the next 24 hours at the area's centre,
and sends Open-Meteo only that point. A block with nothing says why, and a pack that is off says so. **Place report** opens the sheet to print, as
Download's last line does. The four that run come first, and the rest carry a dotted **not yet**. Choosing one closes the
menu, and so do Esc and a press outside it. A screen without a token reads "Tools run on this node with a token.
Unlock this screen in Set up." in the menu. On a phone the layers open from a bar under the screen as a sheet, and Esc
closes it.

## What changed

Under the screen, across the whole page, is what changed year on year. The satellite then and now sit side by side,
large, with the hectares that changed between them. Under them is a Sentinel-2 picture of the node's cell for each of
the last ten years. The buildings that were not there in 2016 are in orange, and under each year is the number of
buildings the satellite counts around the node. The orange comes from Open Buildings, whose record ends in 2023, so
the two latest pictures have none. `planetai run earth-engine timelapse --outline` draws the pictures with the Earth
Engine key; until a node has run it, the count is drawn as a bar a year. On a phone the two pictures stack and the years slide sideways. Below that, **The place in figures** runs across the page, three to a row on a wide screen: land
and coast, the place's row on the Fab City Index, the Index cells, the rivers, and what is not here yet.

**Rivers** is there once the hydro pack has fetched them, with the screen's token. It says how far the nearest river
is, how much water it carries on average and how far it still runs to the sea, and the same for the largest river in
the square. **on the map ↑** turns on the Rivers and Basins rows and takes the map out to District scale, where the
nearest river is in view. Before the fetch the row says `planetai run hydro fetch`. The same seven figures are in
Data › Models and satellite, under "Rivers within 25 km".

**Where water gathers** follows Rivers, once the terrain pack has fetched. It says how many low points the node's
cells hold, from the shape of the ground at 30 m, and how much ground drains to the largest, for example "3 places in this
cell; the largest drains 3.2 ha". The ground model sees the street, not the yard, and the row says so. **on the map ↑**
turns on the **Water gathers** layer, which is off until then, and takes the map out to Cell scale. Each low point is
a ring sized by the ground that drains to it; the six largest are labelled on the map. Its label is a few words: "2 of 3 days" while the point is short of the 3 confirmed days an alert needs, "line 38 mm" once it has a line, or
"4 days, no line yet" when days with more rain stayed dry. When the forecast reaches a line, that point is drawn in red, its label reads "41 mm forecast · line 38 mm", and the row carries a mark. A label east of the middle of the map sits to the left of its point. A tap gives the whole of it: the hectares, the cubic metres that would arrive if all the
forecast's rain ran off, the days and the line in a sentence, and how deep the hollow is. The row ends with the same in one sentence: how many of the points have a line, or that none has its 3 days yet, or the rain forecast and the line it reaches. With no low point the row says nowhere in the cell gathers much water, and before the
fetch it says `planetai run terrain fetch`. The row and the layer's words are in English, Bahasa Indonesia and Spanish,
by the node's language, and the layer carries the Copernicus notice.

**Water supply** follows Where water gathers, once the supply pack is on. It names the first source the keeper stated and its kind, and
for that source says how well it holds, how far its origin is and whether the origin is in the basin that holds the
middle of the node's cell, in another basin the node holds, or outside them. The origin is the point the keeper typed,
or a mapped water work, pumping station, reservoir, dam, well or water tower of the name the keeper wrote; a tank or a
pipeline is never one. Where several works share the name, the one nearest the middle of the cell is taken. The other
sources are listed after it by name and kind. An entry that did not parse is shown with its problem, to the keeper
only. With nothing stated the row says **not stated**. The keeper also sees `set SUPPLY_SOURCES on Set up`; a reader
with no token, and the report, see only **not stated**. The row counts the works drawn if the map has any. **on the map
↑** turns the layer on and takes the map out to the first source's origin when the answer carries its point, else to
the nearest work with a point, else to the cell. The sources are set under [`supply`](packs-reference.md#supply).

**Fab City Index** is a row in that band, under land and coast. It names the place this node belongs to, which
`planetai place` chooses, with the label the Index gives its score (**Partial** or **Simulated**), and then the Index's own
number for it: the FCI, or, while no cell of the place is measured, a range. Under it come up to three of the place's
indicators, each with its year, its unit and its source line, cut before any link, because two of Barcelona's are both
called "Residual municipal waste per person" and only the source tells them apart. An indicator the Index sent without a
value is left out, and a figure it sent as empty is drawn as a dash. The small line says when the Index's file was read,
in this node's time zone, how many sources the registry files for the place, and links to the place on index.fab.city.
A read that failed says `last read` with the date of the file the node still holds, and when it tried. The numbers come
from the Index's own file for the place, which the `index` pack reads once a day and keeps on the node, so the page asks
the node and never index.fab.city. The node does not recompute them, and a range stays a range and is never drawn as a
score of 0. A portal's numbers are `partial` here, and `cached` when the last read failed; `live` is kept for what this
node measured. The count of sources is the registry's entries that name the place, and says nothing about whether this
node reads them. With no place chosen, or the pack not loaded, the row says **not chosen**, asks you to run
`planetai place` on the node, and links to how the Index counts a place (index.fab.city/method). With a slug the Index
does not track, a typo in Set up for one, the row says **not an Index place** with the slug and the same command. With a
place chosen and nothing read yet it shows the place's name, **not read** and **not read yet**. The row is the same at
every sharing level, and `GET /index/place` is where its source and registry details are.

## What needs the token

The grid, the rings and every distance are the node's own answers from `GET /geo/*`, and the plan is
`GET /place/geojson`; all of them need a token at every sharing level, because together they place the house. Without
the token, the house's marks say **withheld** where they would stand, the rows that need it say **token-only**, and the
map opens on the published cell. The street map comes from `/ground/*` once `planetai run place basemap` has run; until
then Set up lists **The map of this place** under what is left to finish.

## Bring the map in again

When the public map has changed, the node can fetch it again: the buildings and roads around you, and the street tiles
if a newer build is out. It takes a few minutes, one run at a time and at most every ten minutes, and it says how many
buildings, roads and names changed. If a part fails, the node keeps what it had of that part. The page has no button for it yet,
so you ask by the address, with the act token or the admin token:

```bash
curl -fsS -X POST -H "Authorization: Bearer $(grep '^ADMIN_TOKEN=' ~/planetai/.env | cut -d= -f2)" \
  localhost:8080/place/redraw
```

Ask the same address without `-X POST` to see how it went. If you want one wider view, such as your whole island, set
`GROUND_WIDE_KM` and `GROUND_WIDE_NAME` in Set up first, both of them.

## Save your cell as a picture or a drawing

The node can draw its own cells and give you the file. `/frame/cell.png` is a picture, over the satellite when the node
has one, and `/frame/cell.svg` is a drawing in lines and areas that you can open and change. The page has no button for
it yet, so you ask by the address, with the act token or the admin token:

```bash
curl -fsS -H "Authorization: Bearer $(grep '^ADMIN_TOKEN=' ~/planetai/.env | cut -d= -f2)" \
  -o cell.png localhost:8080/frame/cell.png
```

The file has the outline of your cells and what the node holds inside them: buildings, green, roads, water, contour
lines and streams, with the credits of the data under the drawing. Everything stops at the edge of the cells and is
measured from the middle of your own cell. Your house has no mark of its own, it is drawn like any other building, but
if it is the only building in the cell then whoever sees the file has found it. The node writes no coordinates in the
file, no cell id, no street names, no name of its own or of the place, and none of your readings.

The credits are printed as they were written. If the heights come from a file of your own, the credit under the drawing
is the text you put in `TERRAIN_DEM_LICENCE`, and that can name a place or a person. Read it before you send a file.

If the node has no buildings, green or roads for the whole of your own cell, it leaves them out and a line under the
drawing says so. The place pack fetches them up to 1,500 m around the node. A node that fetched them before this update
has to fetch once more. It does that by itself the next time it reads the place, or you can ask for it now:

```bash
planetai run place refresh
```

Do it before you share a drawing without buildings.

Somebody who knows these streets can still recognise them, a neighbour will, and a stranger with a good map can go
looking for the same crossings. The hexagon also comes from a public grid where the exact outline changes a little from
one region to the next. Measuring one cell tells the region you are in, to some tens of kilometres. Several cells
together tell much more, with three it is already a few kilometres and with seven it can be the very cells, and the SVG
also shows which one is yours because everything in it is measured from there. Look at the file before you send it to
anybody.

`/place/geojson` is a different thing. It is the whole plan with its coordinates, it is not cut, and it stays closed to
strangers at every sharing level.

## The kilometre, cell by cell

The node can also say what each small part of its kilometre holds: how many buildings, how much roof, green, road and
water, the named places, and how many of the other cells have less. Cells are about 190 m on a side, or 70 m, numbered
from the middle outwards. It takes the admin or act token. The new page draws it at `/?layout=next#place`, see
[Place, on the new page](dashboard.md#place-on-the-new-page). To ask for it yourself:

```
curl -H "Authorization: Bearer $ADMIN_TOKEN" "localhost:8080/place/kilometre?cells=small"
```

See [GET /place/kilometre](api.md#get-placekilometre).

The whole kilometre comes as shapes too, to draw the plan: buildings, the ones only the satellite sees, roads and
paths, green, water and the named places, in metres from the middle of the node's cell with no coordinate. See
[GET /place/kilometre/plan](api.md#get-placekilometreplan).

Any one cell can be saved as a drawing, `.svg` or `.png`, with a scale bar and the credits:

```
curl -OJ -H "Authorization: Bearer $ADMIN_TOKEN" localhost:8080/place/kilometre/small/1.svg
```

## Images and species

**The Image key** (token only) adds a picture. Press the map, or Enter for its centre, and a marker holds the image you
choose from Data › Images or take as **A new photo**. With nothing pressed it also offers **A new photo** on its own.
A new photo opens a dialog with the file, what took it (phone, fixed camera, microscope, drone, balloon or kite), a
note and your name, and whether the image model on this node describes it. The image lands where its own GPS says it
was taken, else in the node's cell; the node strips EXIF and GPS from the file and keeps it.

**Species confirmed here** is the list under the species row: a table of what somebody here confirmed in an image,
how often, where, and GBIF's open records by others in the cell the node stands in and the six around it, token only.
That count stays on those seven, however many cells the node covers.

## When the map is thin

Zeroes mean unmapped, not absent. Node #1 in September 2026 held 2,904 buildings, 540 road segments and 37 mapped
places within its kilometre, and no school, which is OpenStreetMap's coverage of the Bukit, not the Bukit.
`planetai run place gaps` writes `out/place-gaps.md`, a briefing for a mapping afternoon at the lab: the untyped
buildings, the categories with nothing, the named places without hours, the unnamed streets. StreetComplete, Every
Door and iD over Bing or Esri imagery fix the map, never Google's. `planetai run place refresh` brings the edits to
the node within minutes.

The same counts answer at `GET /place/gaps`, for the household only.

## Where this leads

The settings and commands behind this door are in [the place pack](packs-reference.md#place). What leaves the
machine, and at which sharing level, is in [Sharing](sharing.md); the answers the screen draws come from `/geo/*` and
`/place/geojson` in [the API](api.md). The other four doors and Set up are on [the dashboard](dashboard.md).
