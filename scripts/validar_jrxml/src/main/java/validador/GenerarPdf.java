package validador;

import java.sql.Connection;
import java.sql.DriverManager;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.HashMap;
import java.util.Map;

import net.sf.jasperreports.engine.JasperCompileManager;
import net.sf.jasperreports.engine.JasperExportManager;
import net.sf.jasperreports.engine.JasperFillManager;
import net.sf.jasperreports.engine.JasperPrint;
import net.sf.jasperreports.engine.JasperReport;
import net.sf.jasperreports.engine.JRPrintElement;
import net.sf.jasperreports.engine.JRPrintFrame;
import net.sf.jasperreports.engine.JRPrintPage;
import net.sf.jasperreports.engine.JRPrintText;

/**
 * Llena un JRXML contra PostgreSQL y exporta PDF (simula lo que haria JasperReports Server).
 * Uso: GenerarPdf <jrxml> <salida.pdf> <jdbcUrl> <usuario> <clave> [EstadoFiltro separado por comas]
 */
public class GenerarPdf {
    public static void main(String[] a) throws Exception {
        if (a.length < 5) {
            System.err.println("Uso: GenerarPdf <jrxml> <salida.pdf> <jdbcUrl> <usuario> <clave> [ESTADO1,ESTADO2]");
            System.exit(2);
        }
        JasperReport reporte = JasperCompileManager.compileReport(a[0]);
        Map<String, Object> params = new HashMap<>();
        if (a.length > 5 && !a[5].isBlank()) {
            params.put("EstadoFiltro", Arrays.asList(a[5].split(",")));
        }
        try (Connection cn = DriverManager.getConnection(a[2], a[3], a[4])) {
            JasperPrint impreso = JasperFillManager.fillReport(reporte, params, cn);
            JasperExportManager.exportReportToPdfFile(impreso, a[1]);
            // Texto plano de lo impreso: lo usa scripts/verificar_reporte.py para comparar contra valores esperados
            String rutaTxt = a[1].replaceAll("\\.pdf$", "") + ".txt";
            try (PrintWriter w = new PrintWriter(rutaTxt, StandardCharsets.UTF_8)) {
                for (JRPrintPage pg : impreso.getPages()) volcar(pg.getElements(), w);
            }
            System.out.println("Texto del reporte: " + rutaTxt);
            System.out.println("PDF generado: " + a[1] + " (" + impreso.getPages().size() + " pagina/s), filtro=" + params.get("EstadoFiltro"));
        }
    }

    static void volcar(List<JRPrintElement> elementos, PrintWriter w) {
        for (JRPrintElement e : elementos) {
            if (e instanceof JRPrintText) {
                String t = ((JRPrintText) e).getFullText();
                if (t != null && !t.isBlank()) w.println(t.trim());
            } else if (e instanceof JRPrintFrame) {
                volcar(((JRPrintFrame) e).getElements(), w);
            }
        }
    }
}
