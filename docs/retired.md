# Routes the new page does not call

Each route here was called by the earlier page of a node and is called by neither the new page nor Set up. All of them
stay on the node and answer as before. For one more release the earlier page, at `/?layout=doors`, still draws them.

`tools/check_routes_used.py` reads this list. A line starts with the path, then says what the route did on the page and
what stands in its place.

- `/aggregates`: hourly means of the last day for every sensor. The new page reads each series from `/series`.
- `/calibrate`: what a cheap sensor reads beside a reference one. The new page does not show it.
- `/captures/{cid}`: changed the words on a picture, or deleted it. The new page adds pictures and does not change or delete them.
- `/captures/{cid}/describe`: asked the image model to describe one picture. The new page does not ask.
- `/captures/{cid}/file`: the picture itself, for the table of images. The new page does not show the pictures.
- `/cells`: the Fab City Index cells this node can compute. The new page does not list them.
- `/energy`: the plants around the node and the home's own power. The new page does not show them.
- `/geo/cell`: the facts of one H3 cell. The new page draws the node's cells from `/place/cells` and `/geo/grid`.
- `/geo/planet`: the world grid under the map of nodes. The new page does not draw a world map.
- `/ground/wind`: the wind moving over the map. The new page's map does not draw wind.
- `/history`: every reading of one metric, for the yearly count of buildings. The new page does not show the yearly count.
- `/hydro`: the rivers and basins around the node. The new page does not show them as a row of figures.
- `/learned`: what the node has learned, with its cases. The new page does not list it.
- `/learned/search`: searched what the node has learned. The new page has no search of it.
- `/nearby`: other people's stations around the node and how far each is. The new page does not list the distances.
- `/offers`: what a home would lend or give. The new page does not list offers.
- `/place/maps/{map_id:int}.{ext}`: downloaded a map file with exact coordinates. The new page downloads a map's notes as CSV.
- `/place/maps/{map_id}`: renamed, shared or deleted a map. The new page makes maps and draws on them.
- `/place/marks/{mark_id}/ask`: asked a child node for the file of a photo. The new page does not ask.
- `/place/marks/{mark_id}/photo`: the photo a child node sent. The new page does not show it.
- `/place/photos/asks`: the photo requests waiting for this node. The new page does not list them.
- `/place/photos/asks/{ask_id}`: answered one photo request with send or no. The new page does not answer them.
- `/place/reading`: the written reading of the place. The new page does not show it.
- `/predict`: a model's guess for the coming days. The new page shows the forecast from `/forecast`.
- `/rho`: the house score drawn from the Index. The new page does not show it.
- `/smoke`: the record of smoke days. The new page does not show it.
- `/species`: the species somebody at the node has confirmed. The new page does not list them.
- `/supply`: what is made and grown around the node. The new page does not show it.
- `/terrain/low`: the low ground that fills first in heavy rain. The new page does not show it.
- `/things/{tid}`: changed or removed one thing on the list at home. The new page does not edit the list.
- `/warn`: how the warnings have turned out. The new page does not show that record.
- `/weekly`: the weekly report of the sensors you pick. The new page links to it on the earlier page.
