# Gephi steps (Gephi 0.10+)

Do these once with the real data and save the project as `outputs/gephi/board_interlocks.gephi`.

## Company network
1. **File > Open** `outputs/gephi/company_network.gexf`, graph type Undirected. Attributes (ticker, sector, betweenness, community...) come in with the nodes.
2. **Statistics:** run Modularity (resolution 1.0, use weights) and compare to the `community` column from Python. They should mostly agree; differences are normal because Louvain is randomized.
3. **Filter (optional):** Topology > Giant Component, to map the main cluster. Note in the README how many companies sit outside it.
4. **Layout:** ForceAtlas2 with LinLog mode on, Prevent Overlap on near the end, Scaling ~10. Run until stable.
5. **Appearance:**
   - Node color: Partition > sector (or Modularity Class; make one image of each and keep the clearer one).
   - Node size: Ranking > betweenness, 5 to 40.
   - Edge thickness: weight.
   - Labels: ticker, shown only for the top ~25 by betweenness (Label size by betweenness, then hide small ones).
6. **Export the image:** Preview > PNG at 4000 px wide to `outputs/figures/network_gephi.png`.
7. **Interactive web version:** Tools > Plugins > install *SigmaExporter*, then File > Export > Sigma.js template to `outputs/gephi/web/`. Publish that folder with GitHub Pages and link it in the README.

## Director network
Open `director_network.gexf` (people on 2+ boards only). Size by n_boards, color by Modularity Class, label the top ~15 by betweenness. Use it to show the "connectors" who create most links.

## What to look for
- Whether communities follow sectors (the baseline says how much more than chance).
- Bridge companies: high betweenness, often with modest degree.
- How many links trace back to a handful of people with 3+ boards.
