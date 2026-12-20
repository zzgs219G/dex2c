package d2cbridge;

import dexpatcher.DexCallInjector;
import dexpatcher.DexClassBuilder;
import dexpatcher.FastInjector;
import dexpatcher.MarkNative;
import dexpatcher.SmaliCallParser;
import kotlin.Pair;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Dex2C 的**字节层后处理器** —— 用 DexPatcher 替代 apktool 的 smali 往返。
 *
 * <p>原来 {@code dcc.py} 在拿到 compiled_methods.txt 后，靠「apktool 解包 →
 * 改 smali 文本 → 回编」做三件事（实测 13.2 s / 趟）。本程序在 dex 字节层直接做完：
 * <ol>
 *   <li><b>标 native</b>：compiled_methods.txt 里每个方法 → {@code MarkNative.mark}</li>
 *   <li><b>新建 loader 类</b>：{@code <loader>}（含 {@code <init>} / {@code init()} /
 *       {@code <clinit> loadLibrary}）→ {@code DexClassBuilder.addClasses}</li>
 *   <li><b>往 Application 的 {@code <clinit>} 插 {@code invoke-static} 调 loader.init()V</b>
 *       → {@code FastInjector.tryInject}</li>
 * </ol>
 *
 * <p>用法：
 * <pre>
 *   java -cp tools/apkeditor.jar:tools/dexpatcher.jar:&lt;kotlin-stdlib&gt;:d2cbridge \
 *        d2cbridge.Main --in classes.dex --out classes.dex \
 *        --compiled compiled_methods.txt \
 *        --loader amimo.dcc.DccApplication \
 *        --module stub \
 *        [--application Lcom/example/MyApp;]
 * </pre>
 */
public final class Main {

    public static void main(String[] args) throws Exception {
        String in = null, out = null, compiledPath = null;
        String loader = "amimo.dcc.DccApplication";
        String module = "stub";
        String application = null;
        for (int i = 0; i < args.length; i++) {
            switch (args[i]) {
                case "--in": in = args[++i]; break;
                case "--out": out = args[++i]; break;
                case "--compiled": compiledPath = args[++i]; break;
                case "--loader": loader = args[++i]; break;
                case "--module": module = args[++i]; break;
                case "--application": application = args[++i]; break;
                default: fail("未知参数: " + args[i]);
            }
        }
        if (in == null || out == null || compiledPath == null) {
            fail("用法: --in dex --out dex --compiled compiled_methods.txt " +
                 "[--loader pkg.Cls] [--module soName] [--application Lcls;]");
        }

        byte[] dex = Files.readAllBytes(new File(in).toPath());
        long t0 = System.nanoTime();

        // ── 1. 标 native ──
        List<kotlin.Triple<String, String, String>> triples = parseCompiled(compiledPath);
        System.out.println("[1] compiled_methods: " + triples.size() + " 个");
        if (!triples.isEmpty()) {
            MarkNative.Result mr = MarkNative.INSTANCE.mark(dex, triples);
            if (mr instanceof MarkNative.Result.Ok) {
                MarkNative.Result.Ok ok = (MarkNative.Result.Ok) mr;
                dex = ok.getDex();
                System.out.println("    标 native: " + ok.getMarkedCount() + " 个" +
                    (ok.getSkipped().isEmpty() ? "" : "，跳过 " + ok.getSkipped().size() + " 个"));
                for (String s : ok.getSkipped()) System.out.println("      skip: " + s);
            } else {
                System.out.println("    MarkNative 失败: " + ((MarkNative.Result.Failed) mr).getReason());
            }
        }
        long t1 = System.nanoTime();

        // ── 2. 新建 loader 类 ──
        String loaderDesc = "L" + loader.replace('.', '/') + ";";
        // ⚠️ 冲突检测在这里做（dexlib2 读同一份 dex，93ms）：loader 类已存在
        //   就不能再注入（会重复类）。冲突 → 退出码 3，让 dcc.py 回落到
        //   smali 路径去报那句「loader 已存在」的错。
        if (dexpatcher.DexCallInjector.INSTANCE.containsClass(dex, loaderDesc)) {
            System.err.println("loader 类已存在: " + loaderDesc);
            System.exit(3);
        }
        short[] clinit = new short[] {
            0x1a, 0,                                    // const-string v0, <string_idx@1>
            (short) 0x1071, 0, 0,                       // invoke-static {v0}, <method_idx@3>
            0x0e,                                       // return-void
        };
        DexClassBuilder.Method clinitMethod = new DexClassBuilder.Method(
            "<clinit>", Collections.<String>emptyList(), "V", 0x10008 /* static ctor */,
            clinit,
            Collections.singletonList(3),               // methodIdxWords
            Collections.singletonList(0),               // methodIdxRefs (System.loadLibrary)
            Collections.singletonList(1),               // stringIdxWords
            Collections.singletonList(0)                // stringIdxRefs ("stub")
        );
        DexClassBuilder.Method initMethod = new DexClassBuilder.Method(
            "init", Collections.<String>emptyList(), "V", 0x10009 /* public static native */,
            null, null, null, null, null);
        DexClassBuilder.Method ctorMethod = new DexClassBuilder.Method(
            "<init>", Collections.<String>emptyList(), "V", 0x10001 /* public constructor */,
            new short[] { 0x0e }, null, null, null, null);

        DexClassBuilder.ClassDef loaderDef = new DexClassBuilder.ClassDef(
            loaderDesc, "Landroid/app/Application;", 0x1,
            loader.substring(loader.lastIndexOf('.') + 1) + ".java",
            Collections.<String>emptyList(),
            Arrays.asList(ctorMethod, initMethod, clinitMethod),
            Collections.<DexClassBuilder.Field>emptyList());

        DexClassBuilder.Ref loadLibrary = new DexClassBuilder.Ref(
            "Ljava/lang/System;", "loadLibrary",
            Collections.singletonList("Ljava/lang/String;"), "V");

        DexClassBuilder.Result cr = DexClassBuilder.INSTANCE.addClasses(
            dex, Collections.singletonList(loaderDef),
            Collections.singletonList(loadLibrary),
            Collections.singletonList(module));
        if (cr instanceof DexClassBuilder.Result.Ok) {
            dex = ((DexClassBuilder.Result.Ok) cr).getDex();
            System.out.println("[2] 新建 loader 类 " + loaderDesc + " ✅");
        } else {
            fail("[2] 新建 loader 类失败: " + ((DexClassBuilder.Result.Failed) cr).getReason());
        }
        long t2 = System.nanoTime();

        // ── 3. 往 Application 的 <clinit> 插 invoke-static 调 loader.init()V ──
        if (application != null && !application.isEmpty()) {
            String callLine = "invoke-static {}, " + loaderDesc + "->init()V";
            Pair<List<SmaliCallParser.Call>, SmaliCallParser.Errors> parsed =
                SmaliCallParser.INSTANCE.parseAll(callLine);
            List<SmaliCallParser.Call> calls = parsed.getFirst();
            if (calls.isEmpty()) {
                fail("[3] 解析调用失败: " + callLine + " → " + parsed.getSecond());
            }
            DexCallInjector.Spec spec = new DexCallInjector.Spec(
                application, "<clinit>", "()V", calls, false);
            FastInjector.Result fr = FastInjector.INSTANCE.tryInject(dex, spec, null);
            if (fr instanceof FastInjector.Result.Injected) {
                dex = ((FastInjector.Result.Injected) fr).getDex();
                System.out.println("[3] 往 " + application + " 的 <clinit> 插入 invoke-static ✅");
            } else if (fr instanceof FastInjector.Result.NotApplicable) {
                System.out.println("[3] FastInjector 不适用: " +
                    ((FastInjector.Result.NotApplicable) fr).getReason());
            }
        }
        long t3 = System.nanoTime();

        Files.write(new File(out).toPath(), dex);
        System.out.println("耗时: 标native " + (t1 - t0) / 1_000_000 + "ms / " +
            "建类 " + (t2 - t1) / 1_000_000 + "ms / 插 clinit " + (t3 - t2) / 1_000_000 +
            "ms  →  " + new File(out).length() + " B");
    }

    // ── compiled_methods.txt 解析 ──
    // 行格式：Lcom/a/B;method(Ljava/lang/String;)V   （分号后直接跟方法名，无 `->`）
    private static List<kotlin.Triple<String, String, String>> parseCompiled(String p) throws Exception {
        List<kotlin.Triple<String, String, String>> out = new ArrayList<>();
        for (String raw : Files.readAllLines(new File(p).toPath(), StandardCharsets.UTF_8)) {
            String line = raw.trim();
            if (line.isEmpty()) continue;
            int semi = line.indexOf(';');
            if (semi < 0) continue;
            String cls = line.substring(0, semi + 1);
            String rest = line.substring(semi + 1);
            int lp = rest.indexOf('(');
            if (lp < 0) continue;
            String name = rest.substring(0, lp);
            String proto = rest.substring(lp);
            out.add(new kotlin.Triple<>(cls, name, proto));
        }
        return out;
    }

    private static void fail(String m) {
        System.err.println(m);
        System.exit(2);
    }
}
