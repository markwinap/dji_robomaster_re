// Ghidra postScript: dump every function's decompilation + string xrefs.
// Run: analyzeHeadless <projdir> <projname> -import <bin> -scriptPath <dir> -postScript DumpFuncs.java -deleteProject
// Env DUMP_OUTDIR selects where <bin>.c and <bin>.xrefs.txt are written.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.util.*;

public class DumpFuncs extends GhidraScript {
    public void run() throws Exception {
        String bin = currentProgram.getName();
        String outdir = System.getenv("DUMP_OUTDIR");
        if (outdir == null) outdir = ".";
        DecompInterface decomp = new DecompInterface();
        decomp.openProgram(currentProgram);
        PrintStream cf = new PrintStream(new File(outdir, bin + ".c"));
        PrintStream xf = new PrintStream(new File(outdir, bin + ".xrefs.txt"));

        FunctionIterator fi = currentProgram.getFunctionManager().getFunctions(true);
        int n = 0;
        while (fi.hasNext() && !monitor.isCancelled()) {
            Function f = fi.next();
            cf.printf("// ==== %s @ %s (size~%d) ====%n",
                      f.getName(), f.getEntryPoint(), f.getBody().getNumAddresses());
            DecompileResults r = decomp.decompileFunction(f, 60, monitor);
            if (r != null && r.decompileCompleted())
                cf.println(r.getDecompiledFunction().getC());
            else
                cf.println("// decompile failed: " +
                           (r != null ? r.getErrorMessage() : "null"));
            n++;
        }

        DataIterator di = currentProgram.getListing()
                .getDefinedData(currentProgram.getMinAddress(), true);
        while (di.hasNext() && !monitor.isCancelled()) {
            Data d = di.next();
            Object v = d.getValue();
            if (v instanceof String && ((String) v).length() >= 4) {
                String s = (String) v;
                ReferenceIterator ri = currentProgram.getReferenceManager()
                        .getReferencesTo(d.getAddress());
                List<String> from = new ArrayList<>();
                while (ri.hasNext()) {
                    Reference ref = ri.next();
                    Function fn = getFunctionContaining(ref.getFromAddress());
                    from.add((fn != null ? fn.getName() : "?") + "@" + ref.getFromAddress());
                }
                if (!from.isEmpty())
                    xf.printf("%-44s <- %s%n", "\"" + s.replace("\n", " ") + "\"", from);
            }
        }
        cf.close(); xf.close();
        println("DumpFuncs: " + n + " functions -> " + bin + ".c");
    }
}
