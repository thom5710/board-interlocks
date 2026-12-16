# Gephi

The map is made with the Gephi Toolkit, which is the engine inside the Gephi app, so it can be rebuilt with one command after each data refresh:

```bash
make render
```

`scripts/render.py` downloads the toolkit from Maven Central the first time (checksum checked) and runs `gephi/RenderNetwork.java`, which:

1. Imports `outputs/gephi/company_network.gexf` and drops companies with no shared directors.
2. Runs Modularity with edge weights (resolution 1.0).
3. Runs ForceAtlas2 in LinLog mode (scaling 10, gravity 1, Barnes-Hut on) for 3,000 rounds, then 500 more with Prevent Overlap.
4. Colors companies by GICS sector (the seven largest sectors get colors, the rest gray) and sizes them by betweenness.
5. Saves the laid-out GEXF with every linked company (the web map reads this one).
6. For the image, keeps only the main cluster and rescales it to fill the frame. LinLog pushes the small side groups far out, and with them in the picture every dot shrinks to a speck.
7. Labels the top 25 by betweenness and exports a 3600 px PNG and a `.gephi` project file (main cluster only).

The same steps run on the director network (people on two or more boards), colored by the number of boards they hold.

## Opening it in the Gephi app

`outputs/gephi/company_network.gephi` opens in Gephi 0.10+ with the layout and colors in place, if I want to adjust anything by hand. It holds the main cluster only; `company_network_layout.gexf` has every linked company. Good things to look at there:

- Whether communities (Statistics > Modularity, then color by Modularity Class) follow sectors.
- Bridge companies: high betweenness, often with only a few links.
- How many links trace back to a handful of people with three or more boards.

## Web version

`render.py` also writes `docs/network/index.html`, a sigma.js page built from the Gephi layout. It has search and a side panel listing the directors behind each link. GitHub Pages serves it from the `docs/` folder.
