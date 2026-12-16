import java.awt.Color;
import java.awt.Font;
import java.io.File;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.gephi.graph.api.Column;
import org.gephi.graph.api.GraphController;
import org.gephi.graph.api.GraphModel;
import org.gephi.graph.api.Node;
import org.gephi.graph.api.UndirectedGraph;
import org.gephi.io.exporter.api.ExportController;
import org.gephi.io.exporter.preview.PNGExporter;
import org.gephi.io.importer.api.Container;
import org.gephi.io.importer.api.EdgeDirectionDefault;
import org.gephi.io.importer.api.ImportController;
import org.gephi.io.processor.plugin.DefaultProcessor;
import org.gephi.layout.plugin.forceAtlas2.ForceAtlas2;
import org.gephi.preview.api.PreviewController;
import org.gephi.preview.api.PreviewModel;
import org.gephi.preview.api.PreviewProperty;
import org.gephi.preview.types.EdgeColor;
import org.gephi.project.api.ProjectController;
import org.gephi.project.api.Workspace;
import org.gephi.statistics.plugin.Modularity;
import org.openide.util.Lookup;

/**
 * Renders a network with the Gephi Toolkit, the same engine as the Gephi app,
 * so the map can be rebuilt from the command line.
 *
 * Steps: import GEXF -> drop isolated nodes -> Modularity (weighted) ->
 * ForceAtlas2 (LinLog, then prevent overlap) -> color by a categorical
 * attribute -> size by a numeric attribute -> label the top N -> export
 * PNG, laid-out GEXF (for the web version) and a .gephi project file.
 *
 * Usage: java -cp gephi-toolkit-all.jar:. RenderNetwork IN.gexf OUT_PREFIX
 *          COLOR_ATTR SIZE_ATTR LABEL_TOP_N "Cat1|#hex;Cat2|#hex;..."
 */
public class RenderNetwork {

    public static void main(String[] args) throws Exception {
        File in = new File(args[0]);
        String out = args[1];
        String colorAttr = args[2];
        String sizeAttr = args[3];
        int labelTop = Integer.parseInt(args[4]);
        Map<String, Color> palette = new HashMap<>();
        for (String pair : args[5].split(";")) {
            String[] kv = pair.split("\\|");
            palette.put(kv[0], Color.decode(kv[1]));
        }
        Color other = Color.decode("#b8b8b8");

        ProjectController pc = Lookup.getDefault().lookup(ProjectController.class);
        pc.newProject();
        Workspace ws = pc.getCurrentWorkspace();

        ImportController ic = Lookup.getDefault().lookup(ImportController.class);
        Container container = ic.importFile(in);
        container.getLoader().setEdgeDefault(EdgeDirectionDefault.UNDIRECTED);
        ic.process(container, new DefaultProcessor(), ws);

        GraphModel gm = Lookup.getDefault().lookup(GraphController.class).getGraphModel(ws);
        UndirectedGraph g = gm.getUndirectedGraph();

        // Isolated companies (no shared directors) would float around the edge
        // of the map and add nothing; the README reports how many there are.
        List<Node> isolated = new ArrayList<>();
        for (Node n : g.getNodes()) if (g.getDegree(n) == 0) isolated.add(n);
        g.removeAllNodes(isolated);
        System.out.println("Nodes " + g.getNodeCount() + ", edges " + g.getEdgeCount()
                + ", isolated removed " + isolated.size());

        Modularity mod = new Modularity();
        mod.setUseWeight(true);
        mod.setResolution(1.0);
        mod.setRandom(false);
        mod.execute(gm);
        System.out.println("Gephi modularity: " + mod.getModularity());

        // Start from a random spread so ForceAtlas2 has room to work.
        java.util.Random rnd = new java.util.Random(42);
        for (Node n : g.getNodes()) {
            n.setX((float) (rnd.nextDouble() * 1000 - 500));
            n.setY((float) (rnd.nextDouble() * 1000 - 500));
        }

        Column cCol = column(gm, colorAttr);
        Column sCol = column(gm, sizeAttr);
        double maxS = 0;
        for (Node n : g.getNodes()) maxS = Math.max(maxS, num(n.getAttribute(sCol)));
        for (Node n : g.getNodes()) {
            Object c = n.getAttribute(cCol);
            n.setColor(palette.getOrDefault(c == null ? "" : c.toString(), other));
            double s = maxS > 0 ? num(n.getAttribute(sCol)) / maxS : 0;
            n.setSize((float) (3 + 22 * Math.sqrt(s)));  // sqrt so area tracks the value
        }

        ForceAtlas2 fa = new ForceAtlas2(null);
        fa.setGraphModel(gm);
        fa.resetPropertiesValues();
        fa.setLinLogMode(true);
        fa.setScalingRatio(10.0);
        fa.setGravity(1.0);
        fa.setBarnesHutOptimize(true);
        fa.setEdgeWeightInfluence(1.0);
        fa.initAlgo();
        for (int i = 0; i < 3000 && fa.canAlgo(); i++) fa.goAlgo();
        fa.setAdjustSizes(true);  // prevent overlap once the shape has settled
        for (int i = 0; i < 500 && fa.canAlgo(); i++) fa.goAlgo();
        fa.endAlgo();

        ExportController ec = Lookup.getDefault().lookup(ExportController.class);
        // Laid-out GEXF keeps every label; the web version reads it.
        ec.exportFile(new File(out + "_layout.gexf"));

        // The static image shows the main cluster only. Small side groups drift
        // far out under LinLog and shrink everything else to specks; the web
        // map and the GEXF above still have them.
        keepLargestComponent(g);
        System.out.println("PNG shows main cluster: " + g.getNodeCount() + " nodes");
        // LinLog spreads the layout over a huge area, so the dots render as
        // specks. Rescale positions to a fixed extent so dot sizes read.
        double cx = 0, cy = 0;
        for (Node n : g.getNodes()) { cx += n.x(); cy += n.y(); }
        cx /= g.getNodeCount(); cy /= g.getNodeCount();
        double maxR = 1e-9;
        for (Node n : g.getNodes()) maxR = Math.max(maxR, Math.hypot(n.x() - cx, n.y() - cy));
        double k = 1000.0 / maxR;
        for (Node n : g.getNodes()) {
            n.setX((float) ((n.x() - cx) * k));
            n.setY((float) ((n.y() - cy) * k));
        }

        // For the static image, label only the top N by the size attribute.
        List<Node> nodes = new ArrayList<>(List.of(g.getNodes().toArray()));
        nodes.sort(Comparator.comparingDouble((Node n) -> num(n.getAttribute(sCol))).reversed());
        for (int i = labelTop; i < nodes.size(); i++) nodes.get(i).setLabel("");

        PreviewModel pm = Lookup.getDefault().lookup(PreviewController.class).getModel();
        pm.getProperties().putValue(PreviewProperty.BACKGROUND_COLOR, Color.WHITE);
        pm.getProperties().putValue(PreviewProperty.SHOW_NODE_LABELS, Boolean.TRUE);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_PROPORTIONAL_SIZE, Boolean.FALSE);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_FONT, new Font("SansSerif", Font.BOLD, 30));
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_OUTLINE_SIZE, 6f);
        pm.getProperties().putValue(PreviewProperty.NODE_LABEL_OUTLINE_COLOR,
                new org.gephi.preview.types.DependantColor(Color.WHITE));
        pm.getProperties().putValue(PreviewProperty.NODE_BORDER_WIDTH, 1f);
        pm.getProperties().putValue(PreviewProperty.NODE_BORDER_COLOR,
                new org.gephi.preview.types.DependantColor(Color.WHITE));
        pm.getProperties().putValue(PreviewProperty.EDGE_CURVED, Boolean.FALSE);
        pm.getProperties().putValue(PreviewProperty.EDGE_COLOR, new EdgeColor(Color.decode("#9a9a9a")));
        pm.getProperties().putValue(PreviewProperty.EDGE_OPACITY, 45f);
        pm.getProperties().putValue(PreviewProperty.EDGE_RESCALE_WEIGHT, Boolean.TRUE);
        pm.getProperties().putValue(PreviewProperty.EDGE_RESCALE_WEIGHT_MIN, 1f);
        pm.getProperties().putValue(PreviewProperty.EDGE_RESCALE_WEIGHT_MAX, 6f);

        PNGExporter png = (PNGExporter) ec.getExporter("png");
        png.setWidth(3600);
        png.setHeight(3600);
        png.setMargin(4);
        png.setWorkspace(ws);
        ec.exportFile(new File(out + ".png"), png);

        pc.saveProject(pc.getCurrentProject(), new File(out + ".gephi"));
        System.out.println("Wrote " + out + ".png, _layout.gexf, .gephi");
        System.exit(0);
    }

    private static void keepLargestComponent(UndirectedGraph g) {
        java.util.Set<Node> seen = new java.util.HashSet<>();
        List<Node> best = new ArrayList<>();
        for (Node start : g.getNodes().toArray()) {
            if (seen.contains(start)) continue;
            List<Node> comp = new ArrayList<>();
            java.util.ArrayDeque<Node> q = new java.util.ArrayDeque<>();
            q.add(start); seen.add(start);
            while (!q.isEmpty()) {
                Node n = q.poll(); comp.add(n);
                for (Node m : g.getNeighbors(n).toArray()) if (seen.add(m)) q.add(m);
            }
            if (comp.size() > best.size()) best = comp;
        }
        java.util.Set<Node> keep = new java.util.HashSet<>(best);
        List<Node> drop = new ArrayList<>();
        for (Node n : g.getNodes().toArray()) if (!keep.contains(n)) drop.add(n);
        g.removeAllNodes(drop);
    }

    /** GEXF from networkx uses numeric attribute ids, so match on the title. */
    private static Column column(GraphModel gm, String name) {
        for (Column c : gm.getNodeTable()) {
            if (name.equals(c.getTitle()) || name.equals(c.getId())) return c;
        }
        throw new IllegalArgumentException("No node attribute named " + name);
    }

    private static double num(Object o) {
        if (o instanceof Number) return ((Number) o).doubleValue();
        try { return o == null ? 0 : Double.parseDouble(o.toString()); }
        catch (NumberFormatException e) { return 0; }
    }
}
