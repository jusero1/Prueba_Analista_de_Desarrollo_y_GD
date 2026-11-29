package validador;

import java.io.File;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

import net.sf.jasperreports.engine.JRBand;
import net.sf.jasperreports.engine.JRElement;
import net.sf.jasperreports.engine.JRElementGroup;
import net.sf.jasperreports.engine.JRExpression;
import net.sf.jasperreports.engine.JRField;
import net.sf.jasperreports.engine.JRGroup;
import net.sf.jasperreports.engine.JRParameter;
import net.sf.jasperreports.engine.JRTextField;
import net.sf.jasperreports.engine.JRVariable;
import net.sf.jasperreports.engine.JasperCompileManager;
import net.sf.jasperreports.engine.design.JasperDesign;
import net.sf.jasperreports.engine.type.CalculationEnum;
import net.sf.jasperreports.engine.type.EvaluationTimeEnum;
import net.sf.jasperreports.engine.type.ResetTypeEnum;
import net.sf.jasperreports.engine.xml.JRXmlLoader;

/**
 * 1) Compila cada JRXML (sintaxis, expresiones Java, elementos dentro de sus bandas).
 * 2) Verifica los requisitos del enunciado de la Fase 3, independiente de quien escribio el JRXML.
 * Sale con codigo 1 si hay alguna FALLA.
 */
public class ValidarJrxml {
    static final String G_PUERTO = "grp_puerto_origen";
    static final String G_ESTADO = "grp_estado";
    static int fallas = 0;
    static int avisos = 0;

    public static void main(String[] args) {
        for (String ruta : args) {
            System.out.println("\n=== " + ruta + " ===");
            JasperDesign d;
            try {
                d = JRXmlLoader.load(new File(ruta));
                JasperCompileManager.compileReport(d);
                ok("Compila con JasperReports 6.x (formato, expresiones y posiciones validas)");
            } catch (Exception e) {
                falla("No compila: " + e.getMessage());
                continue;
            }
            revisar(d);
        }
        System.out.println("\nResumen: " + fallas + " falla(s), " + avisos + " aviso(s)");
        System.exit(fallas == 0 ? 0 : 1);
    }

    static void revisar(JasperDesign d) {
        String sql = d.getQuery() == null ? "" : d.getQuery().getText();
        String sqlMin = sql.toLowerCase(Locale.ROOT);

        // --- Consulta ---
        check(Pattern.compile("\\$x\\{\\s*in\\s*,\\s*[\\w.\"]*estado_actual\"?\\s*,\\s*estadofiltro\\s*\\}").matcher(sqlMin).find(),
              "Consulta filtra con $X{IN, estado_actual, EstadoFiltro}");
        check(!sql.contains("$P!{"), "Consulta sin $P!{} (sustitucion literal = riesgo de inyeccion SQL)");
        check(Pattern.compile("order\\s+by[\\s\\S]*puerto_origen[\\s\\S]*estado_actual").matcher(sqlMin).find(),
              "ORDER BY puerto_origen, estado_actual (sin esto los grupos se fragmentan)");

        // --- Campos ---
        for (String f : new String[] {"puerto_origen", "estado_actual", "costo_usd", "peso_kg"}) {
            check(campo(d, f) != null, "Campo $F{" + f + "} declarado");
        }
        JRField costo = campo(d, "costo_usd");
        if (costo != null) {
            check("java.math.BigDecimal".equals(costo.getValueClassName()),
                  "$F{costo_usd} es java.math.BigDecimal (dinero sin errores de coma flotante; NUMERIC en PostgreSQL)");
        }

        // --- Grupos ---
        List<JRGroup> grupos = d.getGroupsList();
        int iP = indice(grupos, G_PUERTO), iE = indice(grupos, G_ESTADO);
        check(iP >= 0 && expr(grupos.get(iP).getExpression()).contains("$F{puerto_origen}"),
              "Grupo " + G_PUERTO + " agrupa por $F{puerto_origen}");
        check(iE >= 0 && expr(grupos.get(iE).getExpression()).contains("$F{estado_actual}"),
              "Grupo " + G_ESTADO + " agrupa por $F{estado_actual}");
        check(iP >= 0 && iE > iP, "Anidamiento: " + G_ESTADO + " va dentro de " + G_PUERTO);

        // --- Variables ---
        JRVariable total = variable(d, "TOTAL_COSTO");
        check(total != null, "Variable $V{TOTAL_COSTO} declarada");
        if (total != null) {
            check(total.getCalculationValue() == CalculationEnum.SUM, "TOTAL_COSTO usa calculation=\"Sum\"");
            check(expr(total.getExpression()).contains("$F{costo_usd}"), "TOTAL_COSTO suma $F{costo_usd}");
            check(total.getResetTypeValue() == ResetTypeEnum.GROUP && total.getResetGroup() != null
                  && G_PUERTO.equals(total.getResetGroup().getName()),
                  "TOTAL_COSTO se reinicia por grupo " + G_PUERTO + " (resetType=Group); si es Report, acumula todo");
            check("java.math.BigDecimal".equals(total.getValueClassName()), "TOTAL_COSTO es java.math.BigDecimal");
        }
        JRVariable prom = null;
        for (JRVariable v : d.getVariablesList()) {
            if (!v.isSystemDefined() && v.getCalculationValue() == CalculationEnum.AVERAGE
                && expr(v.getExpression()).contains("$F{peso_kg}")) {
                prom = v;
            }
        }
        check(prom != null, "Variable de promedio (calculation=\"Average\") sobre $F{peso_kg}");
        if (prom != null) {
            check(prom.getResetTypeValue() == ResetTypeEnum.GROUP && prom.getResetGroup() != null
                  && G_PUERTO.equals(prom.getResetGroup().getName()),
                  prom.getName() + " se reinicia por grupo " + G_PUERTO);
        }

        // --- Parametro ---
        JRParameter p = null;
        for (JRParameter x : d.getParametersList()) if ("EstadoFiltro".equals(x.getName())) p = x;
        check(p != null, "Parametro $P{EstadoFiltro} declarado");
        if (p != null) {
            String c = p.getValueClassName();
            check("java.util.Collection".equals(c) || "java.util.List".equals(c),
                  "EstadoFiltro es java.util.Collection/List (requerido por $X{IN} para multiseleccion)");
            check(p.isForPrompting(), "EstadoFiltro visible para el usuario (isForPrompting=true)");
            if (p.getDefaultValueExpression() == null) {
                aviso("EstadoFiltro sin valor por defecto: con coleccion nula $X{IN} devuelve TODOS los estados. "
                      + "Definir defaultValueExpression con EN TRANSITO y ADUANA, y control obligatorio en el servidor.");
            } else {
                String dv = expr(p.getDefaultValueExpression());
                check(dv.contains("EN TRANSITO") && dv.contains("ADUANA"), "Valor por defecto incluye EN TRANSITO y ADUANA");
            }
        }

        // --- Uso de variables en la presentacion ---
        List<JRTextField> usos = new ArrayList<>();
        List<String> zonas = new ArrayList<>();
        recolectar(d, usos, zonas);
        boolean muestraTotal = false, muestraProm = false;
        for (int i = 0; i < usos.size(); i++) {
            JRTextField tf = usos.get(i);
            String e = expr(tf.getExpression());
            boolean esTotal = e.contains("$V{TOTAL_COSTO}");
            boolean esProm = prom != null && e.contains("$V{" + prom.getName() + "}");
            if (esTotal) muestraTotal = true;
            if (esProm) muestraProm = true;
            if ((esTotal || esProm) && zonas.get(i).startsWith("groupHeader:" + G_PUERTO)) {
                check(tf.getEvaluationTimeValue() == EvaluationTimeEnum.GROUP && tf.getEvaluationGroup() != null
                      && G_PUERTO.equals(tf.getEvaluationGroup().getName()),
                      "Total en ENCABEZADO de grupo usa evaluationTime=\"Group\" evaluationGroup=\"" + G_PUERTO
                      + "\" (si no, muestra valor parcial/nulo)");
            }
            if ((esTotal || esProm) && zonas.get(i).startsWith("summary")) {
                aviso("Variable por grupo usada en summary: muestra solo el ultimo puerto. Para el total general crea "
                      + "otra variable con resetType=Report.");
            }
        }
        check(muestraTotal, "$V{TOTAL_COSTO} se muestra en algun campo de texto");
        check(prom == null || muestraProm, "El promedio de peso se muestra en algun campo de texto");

        boolean titulo = false;
        for (int i = 0; i < usos.size(); i++) if (zonas.get(i).startsWith("title")) titulo = true;
        String todoTexto = textoEstatico(d).toLowerCase(Locale.ROOT);
        if (!(todoTexto.contains("indicadores de costos") || titulo)) {
            aviso("No se encontro el titulo \"Indicadores de Costos de Operacion Maritima\" en la banda title");
        }
    }

    // ---------- utilidades ----------
    static void recolectar(JasperDesign d, List<JRTextField> out, List<String> zonas) {
        agregar(d.getTitle(), "title", out, zonas);
        agregar(d.getPageHeader(), "pageHeader", out, zonas);
        agregar(d.getColumnHeader(), "columnHeader", out, zonas);
        if (d.getDetailSection() != null) for (JRBand b : d.getDetailSection().getBands()) agregar(b, "detail", out, zonas);
        for (JRGroup g : d.getGroupsList()) {
            if (g.getGroupHeaderSection() != null)
                for (JRBand b : g.getGroupHeaderSection().getBands()) agregar(b, "groupHeader:" + g.getName(), out, zonas);
            if (g.getGroupFooterSection() != null)
                for (JRBand b : g.getGroupFooterSection().getBands()) agregar(b, "groupFooter:" + g.getName(), out, zonas);
        }
        agregar(d.getColumnFooter(), "columnFooter", out, zonas);
        agregar(d.getPageFooter(), "pageFooter", out, zonas);
        agregar(d.getLastPageFooter(), "lastPageFooter", out, zonas);
        agregar(d.getSummary(), "summary", out, zonas);
    }

    static void agregar(JRElementGroup g, String zona, List<JRTextField> out, List<String> zonas) {
        if (g == null) return;
        for (JRElement e : g.getElements()) {
            if (e instanceof JRTextField) { out.add((JRTextField) e); zonas.add(zona); }
            if (e instanceof JRElementGroup) agregar((JRElementGroup) e, zona, out, zonas);
        }
    }

    static String textoEstatico(JasperDesign d) {
        StringBuilder sb = new StringBuilder();
        if (d.getTitle() != null) for (JRElement e : d.getTitle().getElements()) {
            if (e instanceof net.sf.jasperreports.engine.JRStaticText) sb.append(((net.sf.jasperreports.engine.JRStaticText) e).getText()).append(' ');
            if (e instanceof JRTextField) sb.append(expr(((JRTextField) e).getExpression())).append(' ');
        }
        return sb.toString();
    }

    static JRField campo(JasperDesign d, String n) { return d.getFieldsMap().get(n); }
    static JRVariable variable(JasperDesign d, String n) { return d.getVariablesMap().get(n); }
    static int indice(List<JRGroup> gs, String n) { for (int i = 0; i < gs.size(); i++) if (n.equals(gs.get(i).getName())) return i; return -1; }
    static String expr(JRExpression e) { return e == null || e.getText() == null ? "" : e.getText(); }
    static void check(boolean c, String msg) { if (c) ok(msg); else falla(msg); }
    static void ok(String m) { System.out.println("  [OK]    " + m); }
    static void falla(String m) { fallas++; System.out.println("  [FALLA] " + m); }
    static void aviso(String m) { avisos++; System.out.println("  [AVISO] " + m); }
}
