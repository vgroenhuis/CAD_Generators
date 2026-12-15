# build123d Sandbox

A collection of Tkinter GUI applications for generating 3D models using [build123d](https://github.com/gumyr/build123d). Each app runs as an independent, standalone script and can also be launched from a central main menu.

## Features

- **Ring Generator App** – Parametric ring designer (OD, ID, thickness)
- **Pneumatic Cylinder App** – Parametric pneumatic cylinder with an X-ring seal
- **Powerbank Holder App** – Generates the two mounting walls for a LynXP robot powerbank holder, with wall thickness, hole spacing, and hole count all auto-derived to land on a 10 mm baseplate grid
- **AprilTag Cube App** – Cube with AprilTag tag16h5 codes (ID 0-29) on five faces and a label on the bottom face, which the camera never sees: either the same tag on all five faces (give several IDs to get one cube per ID, in the smallest square grid with 2 mm spacing, still as just one "white" and one "black" body so a slicer assigns each filament once for all cubes), five different tags given as a comma-separated list (the four sides counterclockwise as seen from above, +X, +Y, -X, -Y, then the top), or the world-frame cube (tag 29 on all five faces with the side tags turned, label "World frame 29" (with the tag ID), with the axes). With the same tag on all faces, the side tags are turned a quarter turn each by default (top edge up on +X, left on +Y, down on -X, right on -Y, seen from outside): a detector reports which way a tag is turned, so for an upright cube it can tell which side it sees, and the cube's heading, while each cube needs just one ID. Alternatively the bottom face carries a tag as well (then six different tags, the sixth on the bottom). The label is inlaid flush in black; by default it is the tag ID, "World frame 29" on the world-frame cube, or with five different tags each side's ID along the matching bottom edge and the top ID in the centre, so you can see which face has which ID; a typed label is centred, and long labels are split over two lines (`|` forces a break) as long as the strokes stay printable. By default a red half disc (a dot, radius 2 mm, editable) sits in the middle of the bottom edge of the +X face and a green one on the +Y face, inlaid flush in the white margin below the tag, so the cube keeps its size; each dot is on the axis it names. Also by default red (+X) and green (+Y) arrows are inlaid in the bottom face from its centre to its edges, and the bottom label moves to the half of the face they leave free (towards -Y), so they never overlap (not with a tag on the bottom face or with the IDs along the edges, which leave no room). Optionally the bottom edges themselves are red (+X face) and green (+Y face) strips inlaid flush in the same margin (ends cut at 45 degrees; height and depth can be set, 1 mm each), and red (+X) and green (+Y) arrows are added on the floor beside the cube to show the world frame. Exported as a STEP file with one body per colour ("white" and "black", plus "red" and "green" with the red/green dots, edges and/or axes, so two or four bodies) for multimaterial printing. Also usable headless: `python apriltag_cube_app/apriltag_cube_model.py --id 3 --size 40 --depth 0.7 --out cube.step` (`--id 0,1,2,3,4` for five tags on one cube, `--bottom-tag` for a tag on the bottom too (`--id 0,1,2,3,4,5`), `--world-frame` for the world-frame cube, `--label "My|cube"` for another label, `--cubes 0,1,2,3` for a grid of cubes, `--rotate-sides` to turn the side tags, `--edge-colours` for the red/green bottom edges (`--edge-height`, `--edge-depth` in mm), `--edge-dots` for the red/green dots (`--dot-radius` in mm), `--bottom-axes` for the red/green arrows on the bottom face, `--axes` for the arrows on the floor)
- **Calibration Plate App** – Two-colour camera calibration plate (default 300 x 320 x 10 mm): a checkerboard on the top face and a Kalibr-style AprilGrid (tag36h11) on the bottom face. Square/tag counts are derived from the plate size; exports a STEP file with "white" and "black" bodies plus Kalibr target YAML files. Also usable headless: `python calibration_plate_app/calibration_plate_model.py --out plate.step`
- **Sanding Disc Rack App** – Wall rack for round sanding discs (default 150 mm) that hangs on Multiboard via Multiconnect slots. Discs stand on edge in trays; each grit gets a compartment between movable dividers that drop into grooves every 5 mm, so compartments can be resized as stacks shrink or grow. Enter grits with their disc counts (e.g. `P120:50`): the planner sizes the compartments, places the dividers and works out how many trays are needed. Exports the tray, divider, one sliding label clip per grit (clip and raised text as separate bodies, for two-colour printing), an assembly and an optional Multiconnect slot test piece as STEP files. Also usable headless: `python sanding_rack_app/sanding_rack_model.py --out-dir rack --slot-test`
- **Orifice App** – Pneumatic tube connector with an orifice (flow restriction) between two tube sockets. Each socket has its own inner diameter, wall thickness and depth; the orifice has a diameter and length; both conical shoulders between the sockets and the orifice have the same angle to the axis (default 30°, 90° is a flat step). The sockets can taper towards the orifice (default 2° per side, 0 = straight; the given inner diameter is at the opening, and the page shows the diameter at the opening and at the bottom of each socket). Optionally a series of orifice diameters (min to max in steps) is made at once: one connection per diameter, joined into a single part by a thin wall on the build plate. Also usable headless: `python orifice_app/orifice_model.py --series --d-min 0.4 --d-max 1.2 --step 0.2 --taper 2 --out orifices.step`
- **Pneumatic Components** (web overview page `pneumatic.html`, linking to the Orifice, Blind Plug, Connector and Pneumatic Cylinder generators) – Blind plug (`blind-plug.html`): a solid pin with the tube's outer diameter, chamfered tip, 45° collar and cylindrical head (presets for 4 and 6 mm tube, matching the lab's Blind1_4mm/Blind1_6mm parts), built in print orientation standing on its head, optionally several in a grid. Also usable headless: `python pneumatic_app/blind_plug_model.py --preset 6 --count 4 --out plugs.step`
  Connector (`connector.html`): the [printable pneumatic connectors](https://www.printables.com/model/148215-pneumatic-connectors) for 3 mm tube, 1-8 ports. Male part (hole diameter adjustable) with the clip set, and female part (3 mm tube from the male part, O-ring grooves for 3x1 mm O-rings that go in during a print pause at Z = 2 mm, back socket for a 4 mm tube); with the defaults both match the lab's October 2026 assembly. Any combination of male part, female part and clip set can be printed on one bed (each a separate body in the 3MF/STEP). An assembled view shows all parts with tubes and O-rings; a slider and an animation move the male part in and close the clips (they open up to where they touch the plate). Headless: `python pneumatic_app/connector_model.py --parts male,female,clips --ports 4 --out connector_4x.step`
  Pneumatic cylinder (`pneumatic-cylinder.html`), ported from the lab's OpenSCAD model (cylinder_curved.scad): a single-rod cylinder sealed by two X-rings (piston ring: its outer diameter is the bore; rod ring: its inner diameter is the rod), with a body (clevis flange with mounting hole at the bottom, slanted bottom air port, side block with the top air tube socket), a glued-on cap holding the rod ring, and a two-part piston (rod with rounded, holed end; bottom part with a square pin pressed into the rod). Straight by default; a bend radius curves the bore, rod and stroke along an arc to fit a curved space such as a finger. Print layout of the ticked parts (body, cap, piston), or an assembled view with a cut-away and a slider/animation for the stroke. The summary gives stroke, height, force per bar and the distance between the mounting holes. Headless: `python pneumatic_app/cylinder_model.py --radius 40 --out cylinder.step` (`--json finger1.json` reads the OpenSCAD-style `cylinder` struct, `--assembly` writes the assembled cylinder)
- **Cable Clip App** – Clip for a round cable (diameter) or a flat cable (width x height), fastened with one countersunk wood screw: a strap arches over the cable, with a countersunk screw tab on one side and a foot on the other. The channel is slightly lower than the cable so the screw clamps it; the tab and hole follow from the screw head. Clips are saved on their side (strap along the layer lines, no supports), as many as you like in one file. Also usable headless: `python cable_clip_app/cable_clip_model.py --diameter 6 --count 4 --out clips.step` (`--flat --width 10 --height 3` for a flat cable)
- **Game Tiles** (web page `game-tiles.html`) – Multicolour tiles with a relief pattern for board games and game prototypes, a body per kind of part, named after its colour and what it is (e.g. `white (bottom)`, `white (foam)`, `green (handle)`, `green (dot)`), for multimaterial printing: unrelated parts of one colour are separate bodies, so one can be given another filament in the slicer without the others, while parts of one kind (all the drops, all the cobbles) share a body; bodies of one colour start on the same filament slot. 42 types: terrain (earth, sand, a dune across the tile with a rippled windward slope and a steep slip face, grass, asphalt, cobblestone, wooden floor, bricks, a rocky mountain with a snowy top), elements (water, a sea of big 3D waves with foam on the highest crests, rain, a thunderstorm with a standing lightning bolt, ice, fire, lava) and objects (a humpback stone bridge carrying a dirt road across a river between grassy banks, with parapets and a pointed arch that prints without supports, the road running on to the next tile; a steel tied-arch bridge carrying a road across a river that fills 80% of the tile width (narrow grassy shores), with red arches on both sides of the deck, hangers and cross-braces (the deck spans the river with nothing under it, a long bridge for the slicer); a horizontal red laser from a steel emitter with a black lens, across the tile; an upright steel mirror standing along the diagonal; a holder for a real mirror, a laser-cut acrylic disc of 40 x 3 mm standing upright in a slotted cradle along the diagonal (pressed in, three crush ribs grip it, 0.32 mm high by default, adjustable on the page (Crush ribs; 0 for none), or glued), with an upright handle behind the disc's middle (8 x 12 mm (12 out from the disc, to pinch), its top 40 mm above the tile by default, level with the disc's top, so it hides no tags behind it, adjustable; 0 for none) to move it without touching the mirror or hiding the tags (the mirror side faces away from it); its top 10 mm in two 5 mm bands of colours of your choice (Handle top colour, blue by default, and the band below it, green by default; both the same for one 10 mm top) as a colour code to tell mirrors apart, e.g. by focal length; the mirror faces +X and +Y (the cradle runs along the diagonal from -X+Y to +X-Y), with a red (+X) and a green (+Y) half disc (2 mm radius, 1 mm deep) in the tile's side walls at the bottom edge, on the axes through the mirror's centre, as on an AprilTag cube with edge dots, to line it up with a cube; the page can show the disc in its slot (Show the mirror; preview only, not in the files), its centre 20 mm above the tile's top and its mid-plane through the tile's centre (tiles of at least 35 mm); a holder for a mirror with a mask in front of it, like the reticle of an EUV machine: the same cradle (longer, 45 mm, tiles of at least 40 mm square or 48 mm round or hexagonal) with the acrylic disc's slot widened at the front, so a 40 x 40 mm black plate (0.5 mm thick by default, 0.1 to 3 mm, a setting; the slot follows it) stands against the disc's face, held there by the slot's front wall (the rim, no crush ribs: the mask slides in and out with 0.2 mm play to the rim, a setting (Mask clearance), and left and right, as the slot is open at both ends of the cradle, the rim's top edge chamfered 1 mm to guide it in; the cradle is 10 mm high), the mask's bottom 5 mm above the tile so below it the disc's slot is whole and its own crush ribs clamp the disc also without a mask, the plate with square holes on a grid above the rim (5 x 4 cells by default, both settings, up to 15 x 13; the square cells are as large as fit, 6 mm for 5 x 4, with the middle row (with an even number of rows the one below the middle) centred on the mirror's centre, the beam height; bars between the holes, 0.7 mm by default, a setting, keep the plate in one piece), keyed so it goes in only one way round (a wrong way would misalign the grid): its top edge 2 mm high and 1.5 mm thicker at the front, and a ledge across its front (1 mm out, 0.7 mm high) 0.3 mm above the rim, so upside down or turned 90 degrees the top edge or the ledge would have to go down into the slot, and turned front to back the ledge hits the disc (also with the mask shifted 10 mm sideways); the masks print back face down, the keys up; so the mirror reflects a beam only where the mask has a hole; example masks with random patterns (each cell solid with a chance of 0.3 by default, a setting (Solid cell chance, 0 to 1), so most are open; in the centre row, where the beam hits, most pairs of neighbouring cells differ (one a hole, one solid: the row is drawn again until they do, or alternates if the chance hardly allows it), so the reflected dot flashes as the mask slides; 3 by default, a setting; the variation number gives others) are printed flat beside the tile, and the page can show the mirror with the first mask in front of it; a wafer holder, the target of the toy EUV machine: the mirror holder's cradle and slot (crush ribs, handle, axis dots), but along Y, so the wafer faces +X and a beam coming in along -X hits it square; the wafer is printed (face down, beside the tile): a white disc as large as the acrylic one (40 x 3 mm, so it fits the same slot), with a grid of 5 mm dies inlaid in grey on its front (0.5 mm lines, 0.4 mm deep, only complete dies within 18 mm of the centre, one centred at the beam height) and a 1 mm V notch at its top, and the page can show it standing in its slot (Show the wafer; 40 mm square tiles or larger); a housing for a real laser: a 6 x 12.2 mm laser module lying in a half-round cradle with a rib (0.7 mm thick, 0.4 mm deep) in its groove (1 x 0.5 mm) (room for its 7 mm control circuit), clamped by a cover with four M2 screws (M2 x 6-10 mm, their heads sunk in counterbores 4 mm wide and 2 mm deep in the cover's top, whose floors print without supports as the switch's ledge does: one layer of two bridges along Y, then one of two along X, leaving a square the size of the hole; a red line inlaid along its top, edge to edge, shows the beam's direction; at the front it goes down through the cover to the module), two on either side near the module's ends (2.2 mm holes in the cover, self-tapping into 1.9 mm pilot holes; the cover is printed beside the tile, upside down, and sits 0.5 mm above the cradle (Cover gap, a setting) so the screws press it onto the module; next to it a plain red Cherry MX keycap, 18 mm at the bottom and 7 mm high, printed top down with its stem up, no supports; the stem is 7.3 x 5.5 mm (0.3 mm smaller than the switch's 7.6 x 5.8 mm opening, a setting, so it doesn't rub on the housing), rectangular for strength, with a 0.5 mm chamfer where it meets the top, its long side along the switch's 7.6 mm side), the housing's upright front corners beside the cradle chamfered at 45 degrees, flush with the cradle's sides, a 10 x 11 mm tunnel under the laser (its top edges chamfered 2 mm at 45 degrees, so its ceiling is a 6 mm bridge resting on solid slopes, clear of the screws' pilot holes beside it) from the front face into the switch's cavity, so the contact wires go straight into the cell's holes, guided by two funnels (7 mm wide diamonds, 45 degree faces, 6 mm long) in a block on the cavity's floor, as wide as the cavity (flush with its side walls), a CR2032 cell in a slot (bent wires as contacts: one through the wall to the cell's minus side, one under the cell to its edge, plus; a window at the back to push it out; a plug printed beside the tile goes into the slot on top of the cell, flush with the top, so the cell stays in with the housing upside down and is pressed onto its contact wires: two crush ribs hold it (0.1 mm interference and 1 mm wide by default, both settings); to pull it out, a notch at each end leaves a 1.2 mm gap to the slot's end for a small flat screwdriver, with an undercut its tip hooks under to lever the plug up (two screwdrivers lift it evenly), or push the cell up through the window) and a Cherry MX switch on top (13.84 mm cutout, a bit under the standard 14 so the clips hold, its ledge printed as two bridges along Y and then two along X on them, modelled 1.2 mm thick at the front and back and 1.0 mm at the sides, as bridges sag and print thicker, about the switch's 1.5 mm), the beam along +X at the mirrors' height, 20 mm above the tile's top (40 mm square or rectangular tiles), with a red (+X) and a green (+Y) half disc in the tile's side walls at the bottom edge, on the axes through the tile's centre, as on an AprilTag cube and the mirror holder, so an app that recognises the cube knows the beam points along +X; the page can show it assembled (cover, plug and keycap in place, with the module, the cell and the switch; preview only); a laser demo set (group Sets): the toy EUV machine's pieces in one print of 212 x 126 mm, the mask holder (with its masks), the laser holder and the wafer holder (with its wafer) in the back row and five mirror holders in front, each mirror's handle in its own colour code (blue, red, green, orange, yellow; the mask holder's black, the wafer holder's dark grey), with the holders' settings (crush ribs, handle height, masks, laser) but not their handle colours, square or rectangular tiles, one set at a time and smooth, optionally (On AprilTag cubes) each holder in one piece with an all-white AprilTag cube, the block as high as the cube with the tile on top in a connector (cube + 0.6 mm stop + tile thickness, 44.6 mm by default, so the beam is as high as with that stack and both kinds work together; the tag on the cube's part at the bottom), as the AprilTag Cube page makes by default (tag16h5 on the four sides, turned a quarter turn more on each, no tag on top, the id and red +X / green +Y arrows on the bottom, the holder's red and green dots as the cube's edge dots): laser 0, wafer 1, reticle (mask) 2, mirrors 3 to 7 (blue, red, green, orange, yellow); sharp spikes, button, pit, arrow, start/finish, a light bulb on its screw socket, a gold key, a cartoon 100t weight on cracked earth, a fir tree standing on the grass (three tiers of foliage with flat undersides, 70 degrees from upright, on a thick trunk with roots joined to it; the trunk stops where the foliage begins, so those layers print in one colour), a sailing ship on the waves (hull sides flaring out at 27 degrees, mainsail and jib as upright plates on the deck; it sails along +X, or +Y on a tile longer in y), and a door, portal and star each lying flat or standing upright; the upright door's frame is as wide as the tile, and the upright portal is open down to the floor, so a game piece can walk through it). Shapes: square (default 40 mm), rectangle, hexagon (size across the flats), equilateral triangle and circle; thickness, colour depth, number of tiles and a variation number for the random details. Each type has small details (pebbles and dry cracks in earth, shells, crab holes and bird tracks in sand, clover in grass, edge lines on the road, moss between domed cobbles, knots in the wood, chipped bricks, lily pads and ripple rings on water, puddles in the rain, snow drifts and air bubbles in ice, charcoal round the fire, glowing cracks in about one lava rock in five (0.5 mm wide, jagged and branching, most opening onto the lava at the rock's edge), tread plate under the spikes, iron straps on the doors, screws round the button, rubble and a pair of eyes in the pit, a conveyor belt under the arrow, runes round the portal, gems in the upright portal, roots, pine cones and moss under the tree, a cabin and a wake for the ship). Natural surfaces (earth, sand, grass, cobbles, bricks, water, rain, ice, fire, lava, the pit, the portals, the tree, the ground under the weight, the cushion under the key, the floor under the light bulb and the sea under the ship, the sea, the dune, the mountain (in all directions) and the thunderstorm's ground, while the key, bulb, ship and lightning bolt themselves stay smooth) are rough in the 3MF file and preview: the mesh is subdivided and its vertices moved by smooth noise (cad_common/mesh_fuzz.py), heights only for terrain so tiles stay flat underneath and fit side by side, in all directions for the worn upright portal and the tree's trunk and foliage; the STEP file keeps the exact smooth shape. The roughness depth, bump size and hill height can be set per tile (empty: the type's own; any type can be made rough or hilly). The terrain (earth, sand, grass, cobbles, the tree's grass, the mountain's grassland) is also gently hilly in the 3MF file and preview, up to about 0.6 mm, fading out towards the edges so tiles still meet level. The bottom of every tile is a body of its own in a bottom colour of your choice (white by default, or the tile's own colour), up to a 0.2 mm layer just below the lowest visible point of the top (3.2 mm of a 4 mm tile with 0.6 mm colour depth), so scarce filaments are only used where they show. Each colour is set into the top face and most stand out in relief (raised stones, waves, drops, rocks, upright grass blades and flames, a standing door; sunk mortar, seams, cracks and pit); asphalt stays flat. No upper limit on the thickness (a tile as thick as it is wide is a cube). A special type, the connector, is a sleeve of the tile's shape that joins a tile rigidly on top of a part of the same shape (5.4 mm high, wall thickness and clearance editable, by default 1.2 and 0.1 mm): each goes in 2.4 mm and stops on a flat triangle in every inside corner (5 mm along each wall, 0.6 mm high, its open edge printed as a bridge; four flat stops in a round one). Bulges 0.5 mm deep on the inside of the walls, sloping at 45 degrees, clamp the tiles: in the lower half on two opposite edges, in the upper half on two others (a hexagon's third pair of edges has none, a triangle has one in both halves on every edge, a circle four a quarter turn apart). Old links to the earlier connector with a ledge open this one. Printed pattern up without supports. The 3MF is meshed to within 0.01 mm of the exact shape (in millimetres, not relative to each edge's size as elsewhere, so a 40 mm disc's rim has 141 facets, not 64) and puts every colour on its own filament slot; with a Bambu Lab printer chosen it is also a Bambu Studio project for it, which opens with the filament colours. Two more pages: `stored-tiles.html` lists the tiles kept in the server's disk cache (thumbnail, parameters, colours, the version (git commit) that made it, the date, download links, open in the generator; sortable by column), also those made by older versions, whose files are served as they were made, until a newer version of the same tile (all settings the same) replaces them and they are deleted; while the server is idle (no request for a minute) it makes every tile type as a 40 mm square with the default settings at the lowest CPU priority (`web_app/pregenerate.py`; `CAD_PREGENERATE=0` turns that off, `python -m web_app.pregenerate --list` shows what is missing), so that list is complete, and `colours.html` lists every filament colour the tiles use, with the types using it and tick boxes for the colours you have. Also usable headless: `python game_tiles_app/game_tile_model.py --type bricks --shape hexagon --count 4 --out tiles.step`
- **Sandbox App** – Minimal demo window used to test standalone/embedded launch behavior
- **Main Menu** – Launches any app as its own process from a central hub
- **3D Viewer** – Models are shown in the [OCP CAD Viewer](https://github.com/bernhard-42/vscode-ocp-cad-viewer) VS Code extension
- **Transition Adapter** (web page `transition-adapter.html`) – Joins two components, the same or different. Each side is set up on its own: the component is round, square, rectangular or hexagonal (size across flats, e.g. a nut or a hex bar); the adapter's side is a socket the component goes into (its outside size plus the tolerance on every side, with a wall around it) or a plug that goes into the component's opening (its size less the tolerance, on a shoulder the component's end rests against); depth, tolerance and wall/shoulder per side, and a lead-in chamfer (width and depth, 1 x 1 mm by default, 0 for none) that widens a socket's mouth or narrows a plug's tip, to make mounting easier. A through hole along the axis (2 mm by default, 0 for none) lets air out and in when tightly fitting parts are inserted or extracted, and lets a pin push a part out. The distance from one component's end to the other's can be positive (the adapter fills the gap, straight or tapered between different sizes; between a round and a rectangular or hexagonal side the taper is like a sheet-metal square-to-round transition, one smooth surface per side; between a hexagon and a rectangle flat faces), zero (the ends meet) or negative (they reach into each other, e.g. one sliding into the other's opening). The adapter never cuts into a component; the page warns when the two components would overlap, or when the adapter would fall apart into pieces. Saved in print orientation, side A down, as STEP or 3MF. Also usable headless: `python transition_adapter_app/transition_adapter_model.py --a-shape round --a-size 20 --a-kind socket --b-shape square --b-size 12 --b-kind plug --distance 5 --out adapter.step`
- **Screwdriver Handle** (web page `screwdriver-handle.html`) – A diamond-knurled handle (22 mm by default, its top 20 mm tapered to 12 mm for tight spaces) for 1/4" (6.35 mm) hex bits, printed upright: a hex socket for the bit (6.45 mm across flats, 8 mm deep, with small round reliefs (Ø0.4 mm, a setting) at its corners for the bit's sharp corners) with a closed hexagonal pocket (its flats touch the magnet; clearance a setting, 0 by default) for a round magnet (8 x 3 mm) 1 mm below its floor – pause the print at the height the page gives, drop the magnet in and resume – and up to three hexagonal storage holes for spare bits (6.8 mm across flats, ending 6 mm below the magnet so it doesn't hold the spare bits; their length follows from the handle's length – 76 mm, three 25 mm bits, for the default 100 mm), closed by a separate screw cap with a rounded thread and a knurled flange as large as the handle by default (a setting makes it larger, so it is easier to grab). Presets set up a standard 22 mm handle with three storage holes and a slim 14 mm handle with one storage hole and a 10 mm taper (both with a 6.5 mm socket). Everything prints without supports: the storage holes have pointed roofs, the cap's opening a shallow (20 degree) conical ceiling that keeps the holes' mouths easy to reach, and the handle and cap have no bottom chamfers, so their whole bottom faces hold on to the bed. The handle is the given length (100 mm by default). A cut view shows the inside, an assembled view the cap screwed on, and 1/4" PH1 bits (tip to ISO 8764-1) can be shown in the socket and a storage hole (only on the page, not in the files). Saved as STEP or 3MF (handle and cap as separate objects). Also usable headless: `python screwdriver_handle_app/screwdriver_handle_model.py --length 120 --out handle.step`
- **Tolerance Test** (web page `tolerance-test.html`) – A flat plate with a series of holes (through the plate) or pegs (standing on it) of one shape – round (diameter), hexagon (across flats) or square (side) – from a first size in steps (e.g. 5.0, 5.1, ... 5.9 mm; a negative step counts down), in rows of a chosen length; each size is engraved into the plate below its hole or peg, in a font whose strokes print, and filled flush by a second body (the labels, black) for a contrasting filament in a multicolour printer. Print it to find the size that fits a part, or an opening. Prints flat without supports. Saved as STEP or 3MF. Also usable headless: `python tolerance_test_app/tolerance_test_model.py --shape hexagon --start 6.3 --out test.step`
- **Bit Holder Handle** (web page `bit-holder-handle.html`, `screwdriver_handle_app/bit_holder_handle_model.py`) – A screwdriver handle for heavier work around a bought magnetic bit holder (a 10 x 35 mm steel tube on a 25 mm 1/4" hex shank, 60 mm in all): the Screwdriver Handle's diamond-knurled outside (22 x 120 mm by default, optional taper; the knurl runs from the bottom, which is as wide as its groove, up to a smooth collar at the top, starting and ending in a groove all round, so every diamond is whole) without bit storage or magnet, solid (print with 100% infill) apart from a two-step socket from the top: a round bore for the tube (10.25 mm, 25 mm deep, so the tube rests on its floor and 10 mm sticks out) and below it a hex socket for the shank (6.60 mm across flats, a tight fit with 100% infill, 26 mm deep so the tube takes the push; sharp corners by default, for the tightest fit, or optionally round reliefs at its corners, 0.4 mm by default). A flattened dome cap (as wide as the handle's bottom face, the knurl's grooves: 20.6 mm, 6 mm high by default; optional) is bolted on the bottom, for the palm, with a cheese head M4 bolt (16 mm under the head, head 8 x 3.1 mm by default, settings) through its middle, its head in a counterbore 0.6 mm wider, 0.3 mm below the dome's top, into a pilot hole in the handle (3.8 mm, the bolt cuts its own thread; about 5.6 mm for an M4 heat-set insert; a setting) with a 45 degree conical end. The cap prints dome up. Printed upright, socket up, everything without supports. The page can show it assembled (with the bolt), and the holder with a PH1 bit in it (not in the files). Saved as STEP or 3MF. Also usable headless: `python -m screwdriver_handle_app.bit_holder_handle_model --length 130 --out handle.step`
- **Box with Holes** (web page `hole-box.html`) – A box in two parts, a base and a lid, round, square, rectangular or hexagonal (vertical edges rounded), with given outside size, height and wall thickness, and zero or more identical holes in the lid's top (round, square or hexagonal) on a circle, in a line or in a grid, for panel-mount parts. The lid closes by snapping in (a ring under the lid with a 45 degree bead that clicks into a groove in the base's wall; the groove sits slightly low so it presses the lid down onto the rim without rattling, their upper flanks meeting exactly (an optional preload presses them further together); and a notch in the rim to lever it off with a flat screwdriver, on by default, optional), with M3 self-tapping screws (countersunk, into posts in the base's corners) or, on a round box, with a large rounded thread (pitch 3 mm) on a neck of the base. Optional text on the bottom, set into the base's underside and filled by a separate body in another colour (flush, mirrored so it reads right when the box is turned over). Both parts print without supports (the lid upside down). The page can show the box assembled (lid closed). Presets: a 60 x 30 x 20 mm rectangular box with three 8 mm holes in a line, 16 mm apart (snap-in lid; the page starts with it) and a round box for three panel-mount banana sockets (8 mm holes on a 12 mm radius, screw-on lid). The page can show the box cut open, and 4 mm banana sockets in 8 mm round holes in the assembled view. Saved as STEP or 3MF (base, lid and text as separate objects). Also usable headless: `python hole_box_app/hole_box_model.py --shape square --closure screws --text "LAB 3" --out box.step`
- **Bin Box** (web page `bin-box.html`, `bin_box_app/bin_box_model.py`) – An open box (no lid) divided into bins: width, depth and height outside (default 120 x 80 x 40 mm), outer wall, floor and inner wall thickness (1.6, 1.2 and 1.2 mm), m columns (along the width) by n rows (along the depth) of equal bins, rounded outside corners (3 mm; the bins' inside corners at least 1 mm). A thumb cut (optional, on by default): one U-shaped notch with a round bottom in the middle of the front wall (20 mm wide, 15 mm deep by default); inner walls it reaches (with an even number of columns the middle one), with the bins' rounded corners beside them, are cut down to the notch's height for half the notch's width behind the front wall and rise back to the top at 45 degrees (a chamfer), so nothing blocks the thumb. One solid, printed as it stands, no supports. Saved as STEP or 3MF. Also usable headless: `python bin_box_app/bin_box_model.py --columns 4 --rows 3 --out bins.step` Optionally with a lid (With a lid): a cap that slips over the box's top, its top as thick as the floor and its skirt as thick as the outer wall, 12 mm high and 0.2 mm wider than the box all round by default (both settings), printed top down beside the box's long side; the closed box is the floor's thickness higher. Optionally with artwork inlaid flush in the lid's top (Artwork on the lid; the lid is then white, the artwork a body per colour for multicolour printing, 0.6 mm deep, its first layers as the lid prints top down; scaled to the lid, at least about 114 x 61 mm): "Toy EUV machine", a 3D sketch in perspective after a photo of the lab's toy EUV machine (`bin_box_app/lid_art.py`): the laser on its cube at the back left (blue tile and housing, red keycap, a sparkle at its lens), three purple rays down to the mirror holder at the front (disc with a red rim, black mask, handle with a blue top) and on to the wafer on the right (a grid of dies, the ones the rays land on lit), all on plain cubes without AprilTags (the app's camera could take drawn tags for real ones); black outlines and hatched shadow sides; in black, purple, red and blue besides the lid's white. A small renderer in that file draws convex solids front to back (a face plane separating two says which is in front), each clipped by what is in front of it. The game pieces preset has it. The inner walls can end below the box's top (Lower by, 0 by default), so things in the bins are easier to take out; the game pieces preset lowers them 40 mm, the cubes preset 15 mm. With Side ribs (0 by default, 20 mm in the game pieces preset) they are lowered in the middle only: at the outer walls they keep the box's full height and slope down over that distance, diagonal ribs that stop the outer walls from being squeezed in. Presets (defined in the model, `PRESETS`; picking one fills in all settings, changing a setting makes it "Custom"): the default bins (3 x 2, 120 x 80 x 40 mm), a small parts tray (5 x 3, 150 x 100 x 25 mm), a single box with a lid (80 x 80 x 50 mm), a box with a lid for eight game pieces on 40 mm AprilTag cubes (4 x 2, 44 mm bins, 92.8 mm deep) and one for eight 40 mm AprilTag cubes (4 x 2, 41 mm bins). The preview fits the whole model, the lid included.
- **Bit Holder** (web page `bit-holder.html`, `bit_holder_app/bit_holder_model.py`) – A stand for 1/4" (6.35 mm) hex bits and the screwdrivers that take them. The bits stand upright in a grid, a row per size (default SL4, SL3, PZ2, PZ1, PH3, PH2, PH1, PH0, PH00 from the back to the front, 8 bits each, in hexagonal holes 6.7 mm across flats and 10 mm deep, 1.6 mm apart, with a round relief of 0.4 mm at each corner as in the Screwdriver Handle's socket, since a bit's corners are sharp and printed ones round; a setting), each size's label engraved at both ends of its row (8 mm high, filled by a separate body for a second colour that stands 0.2 mm above the top; settings). A box-shaped lid (its vertical corners rounded like the base's; on its top, inlaid, a QR code in black for a link, with a red title above it, and a black note inlaid in the underside of the top, readable when the lid is open, by default https://closer.ram.eemcs.utwente.nl/bits/, "Read first" and "screwed", all settings; the lid is white in the files' colours, so the code scans; uses the segno library) covers them, hinged along the back edge: it opens upwards and rests open at about 120 degrees, leaning back on a ledge behind the hinge; a lip at the front to lift it by. The hinge has five knuckles (three on the base, two on the lid, on 45 degree gussets) and a pin of 2 mm (a setting; e.g. a steel rod, or 1.75 for filament), pushed in from the side: the base's knuckles hold it, the lid's turn on it (their holes as wide as the pin by default; extra clearance for each is a setting). The base under the bits is as high as the screwdriver block, so the bits' tops are level with it. Beside the bits (to the right, not covered by the lid) a block holds screwdrivers upright: printed handles bottom first (by default 2 x 22 mm and 4 x 14 mm, like the Screwdriver Handle generator's, in holes 1 mm larger, 25 mm deep) and bought ones such as Wera upright, the end of the handle in a socket (2 by default: 22 mm sockets, 30 mm deep, spaced for 22 mm handles; measure yours), in columns (2 by default, a setting), each from the back: a Wera, a 22 mm handle, two 14 mm handles (each kind dealt out over the columns in turn), 1 mm apart and 1 mm from the lid between their widest holes or handles (a setting); the base grows front or back if the columns need it. Base and lid print without supports (the lid upside down). The page can show it assembled, with bits, and open the lid. Saved as STEP or 3MF (base, lid and labels as separate objects). Also usable headless: `python bit_holder_app/bit_holder_model.py --bits 6 --bought 0 --out bits.step`
- **Lego Technic Parts** (web overview page `lego.html`) – Parts that join Lego Technic with other components. First: the **Bearing Beam** (`lego-bearing.html`, `lego_app/bearing_adapter_model.py`), a studless Technic beam (7.8 x 7.8 mm: the 8 mm grid less 0.2 mm clearance; walls of 0.75 mm beside the counterbores) whose middle widens round a ball bearing (an R188 fidget spinner bearing, 6.35 x 12.7 x 4.762 mm, by default; any size up to 40 mm outside and 6.8 mm wide), for an axle that spins with hardly any friction (e.g. a cart). Pin holes (4.8 mm with 6.2 x 0.8 mm counterbores) on the 8 mm grid on either side, how many on each side is a setting (e.g. 3,0: three on the left, none on the right; 0-8 each); the grid positions next to the bearing are left out, as their holes would cut into its seat. The bearing is pressed into a pocket from one face against a lip that only touches its outer ring. A hub adapter is pressed into the bearing's bore from the other side: a sleeve with a cross hole for a Technic axle, and a shoulder that only touches the inner ring and stands 0.5 mm out of the beam, so parts on the axle don't rub it; a washer does the same on the open face. Fits are settings (seat, hub, pin holes, axle cross, spacer). The three parts are laid out as printed, without supports. The page can show the parts assembled with the bearing (preview only; the files hold the print layout), cut in half along the beam to see the bearing in its seat and the adapter in the bearing.
- **Export Options** – Save models as STEP files, or open directly in BambuStudio/PrusaSlicer. The web app offers STEP (exact geometry; slicers triangulate it well, so it is the recommended download) and 3MF (a mesh; for the multicolour Game Tiles and AprilTag Cube it is the one to use, as it holds the filament colours and, for the tiles, the rough surfaces). It caches built models and their files in memory, and also keeps the files on disk (`~/.cache/cad-generators`, or `$CAD_CACHE_DIR`), so a model asked for before is served at once after a restart and shared by the worker processes; the files are tied to a fingerprint of the model code, so a code change never serves stale files, and the least recently used ones are deleted beyond `$CAD_DISK_CACHE_MB` (default 20000; `CAD_DISK_CACHE=0` turns the disk cache off). It builds the default model of every generator when it starts, in one separate process at the lowest CPU priority so the web workers stay responsive (set `CAD_WARM_CACHE=0` to skip that). The web pages load their starting values from the server (`api/<generator>/defaults`), which takes them from the model's defaults (e.g. `OrificeParams` in `orifice_app/orifice_model.py`; for the ring and powerbank holder, `DEFAULT` in their `web_app/generators/` module): change a default there and the page, the warmed cache, the desktop app and the command line all follow.
- **Persistent Parameters** – Each app remembers its last-used values between sessions

## Installation

### Prerequisites

- Python 3.10 or higher
- Windows 10/11 (tested on Windows)
- [Visual Studio Code](https://code.visualstudio.com/) with the **[OCP CAD Viewer](https://marketplace.visualstudio.com/items?itemName=bernhard-42.ocp-cad-viewer)** extension installed — this is what actually displays generated models. Open this project folder in VS Code and start the OCP CAD Viewer panel (its status bar item, or the "OCP CAD Viewer: Open Viewer" command) before generating a model; otherwise Generate/Show in Viewer will run without any visible 3D output.
- (Optional) [BambuStudio](https://bambulab.com/en/download/studio) and/or [PrusaSlicer](https://www.prusa3d.com/page/prusaslicer_424/) installed, for the "Open in ..." export buttons

### Setup

1. Clone or navigate to the project directory.

2. Create and activate a virtual environment (recommended):
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. Install dependencies from `pyproject.toml`:
   ```powershell
   pip install -e .
   ```

   Or install with development tools included:
   ```powershell
   pip install -e ".[dev]"
   ```

4. Install the **OCP CAD Viewer** extension in VS Code (search the Extensions marketplace for `bernhard-42.ocp-cad-viewer`), open this project folder, and start its viewer panel. This is a one-time setup step — all four apps use it as their 3D viewer.

## Usage

### Launch via Main Menu

```powershell
python main_menu.py
```

This opens a small launcher window with a button per app. Each button starts that app as its own independent process (`subprocess.Popen`) — closing the Main Menu does not close any app you've launched from it.

### Launch Individual Apps

Every app can also be run directly, without the Main Menu:

**Ring Generator:**
```powershell
python ring_app/ring_ui.py
```

**Pneumatic Cylinder:**
```powershell
python pneumatic_cylinder_app/cylinder_ui.py
```

**Powerbank Holder:**
```powershell
python powerbank_holder_app/powerbank_holder_ui.py
```

**Sandbox App:**
```powershell
python sandbox/sandbox_app.py
```

### Ring Generator Features

**Input Parameters:**
- **OD (Outer Diameter)** – Ring outer diameter in mm
- **ID (Inner Diameter)** – Ring inner diameter in mm
- **Thickness** – Ring thickness in mm

### Pneumatic Cylinder Features

**Input Parameters:**
- **OD (Outer Diameter)** – Cylinder outer diameter in mm
- **ID (Inner Diameter)** – Cylinder bore diameter in mm
- **Thickness** – Cylinder wall thickness in mm

### Powerbank Holder Features

Generates the two side walls that run along a powerbank's long edges and mount onto a baseplate with a 10 mm rectangular hole grid.

**Input Parameters:**
- **Width** – Gap between the two walls (inner face to inner face); an exact fit against the powerbank, never loosened
- **Height** – Wall height
- **Length** – Wall length, along which the row of mounting holes runs
- **Hole Diameter** – Vertical mounting hole diameter (default 2.9 mm, sized for self-tapping screws)
- **Outer Wall Thickness** – Minimum material beyond each hole, towards the outer face

**Auto-derived (not user-editable):**
- **Wall thickness** – The smallest thickness that lands the mounting hole row exactly on the baseplate's 10 mm grid, for whatever width is entered
- **Hole spacing** – Center-to-center distance between the two walls' hole rows; always an exact multiple of 10 mm
- **Hole count** – How many holes fit along the given length; can be even or odd

### Shared Controls (Ring, Cylinder, Powerbank Holder)

**Keyboard/Focus Behavior:**
- Press `<Enter>` in a field, or click "Generate", to regenerate and show any validation errors
- Clicking away from a field (or switching windows) also auto-regenerates, but fails silently to the status bar instead of popping up an error — so switching windows or clicking Generate right after typing an invalid value never shows duplicate error dialogs

**Buttons:**
- **Generate** – Validates inputs, builds the model, and shows it in the OCP CAD Viewer
- **Export** – Save as a STEP file (.step/.stp)
- **Open in BambuStudio** – Direct model import for 3D printing slicing
- **Open in PrusaSlicer** – Alternative slicing software
- **Show in Viewer** – Re-send the current model to the OCP CAD Viewer (useful if you closed the viewer tab)

**Auto Features:**
- Parameters persist across sessions (stored per-app as `*_params.json`)
- Model auto-generates on startup with last-used parameters

## Configuration Files

Auto-created on first run, one set per app:
- `ring_app/ring_params.json`, `ring_app/ring_icon.ico`
- `pneumatic_cylinder_app/cylinder_params.json`, `pneumatic_cylinder_app/cylinder_icon.ico`
- `powerbank_holder_app/powerbank_holder_params.json`, `powerbank_holder_app/powerbank_holder_icon.ico`

## Available Commands (Entry Points)

After installing with `pip install -e .`:

```powershell
ring-app                # Launch Ring Generator
cylinder-app             # Launch Pneumatic Cylinder App
powerbank-holder-app     # Launch Powerbank Holder App
sandbox-app              # Launch Sandbox App
```

## Project Structure

```
CAD_Generators/
├── main_menu.py                        # Central launcher (spawns each app as its own process)
├── ring_app/
│   ├── ring_ui.py                      # Ring Generator application (standalone-runnable)
│   ├── ring_model.py                   # build123d ring model builder
│   ├── predefined_rings/               # Example YAML parameter files
│   ├── ring_params.json                # Saved parameters (auto-created)
│   └── ring_icon.ico                   # App icon (auto-created)
├── pneumatic_cylinder_app/
│   ├── cylinder_ui.py                  # Pneumatic Cylinder application (standalone-runnable)
│   ├── models/
│   │   ├── cylinder_model.py           # Cylinder + X-ring model builder
│   │   ├── cylinder_frame_model.py
│   │   ├── piston_model.py
│   │   └── x_ring_model.py
│   ├── predefined_cylinders/           # Example YAML parameter files
│   ├── cylinder_params.json            # Saved parameters (auto-created)
│   └── cylinder_icon.ico               # App icon (auto-created)
├── powerbank_holder_app/
│   ├── powerbank_holder_ui.py          # Powerbank Holder application (standalone-runnable)
│   ├── powerbank_holder_model.py       # Wall geometry builder (grid-aligned hole derivation)
│   ├── powerbank_holder_params.json    # Saved parameters (auto-created)
│   └── powerbank_holder_icon.ico       # App icon (auto-created)
├── sandbox/
│   ├── sandbox_app.py                  # Minimal demo app (standalone + embedded launch modes)
│   └── SPECIFICATION.md
├── pyproject.toml                      # Project configuration
└── README.md                           # This file
```

## Dependencies

### Core
- **build123d** – CAD modeling library
- **ttkbootstrap** – Modern ttk themes
- **Pillow** – Image processing (app icon generation)
- **ocp-vscode** – Sends models to the OCP CAD Viewer VS Code extension
- **pyyaml** – Reads example parameter files under `predefined_*/`

### Development
- **ruff** – Fast Python linter
- **black** – Code formatter
- **mypy** – Static type checker

## Development

Format code:
```powershell
black .
```

Lint code:
```powershell
ruff check .
```

Type check:
```powershell
mypy ring_app/ring_ui.py
```

## Notes

- BambuStudio and PrusaSlicer must be installed for the direct-open features to work
- Models are exported to temporary files when opening in external apps
- 3D viewing is handled entirely by the OCP CAD Viewer VS Code extension — there is no embedded 3D viewport in these apps
- Each app is a fully independent process; the Main Menu is just a convenience launcher

## License

MIT

## Disclaimer

AI tools were used to generate Python scripts and this documentation.

## Author

Vincent Groenhuis
