package com.fixture;

/**
 * 转译固定的样本类。每个方法都刻意对应一条曾经出过事或易错的路径，
 * 删改任何一个都会让对应的回归失效 —— 详细对应关系见 docs/维护路线图.md §2.3。
 *
 * ⚠️ 改动本文件会让 tests/golden/*.cpp 全部失效。
 *    改完必须重跑 tests/tools/gen_fixture.sh 并重新生成 golden。
 */
public class Sample extends Base {
    private long total = 0L;
    private double ratio = 1.5;

    /** invoke-super 写法 ①：目标类就是真实父类。 */
    @Override
    public int value() {
        return super.value() + 10;
    }

    /** invoke-super 写法 ① 的另一形式：返回引用型，走 _invoke_common 的 super 分支。 */
    public String upLabel() {
        return super.label();
    }

    /** const-string + String 拼接：--obfuscate 时走 AY_OBFUSCATE 路径。 */
    public String greet(String who) {
        if (who == null) {
            return "null-who";
        }
        return "hello-" + who;
    }

    /** long 算术：add-long/2addr / int-to-long / long-to-int / shl-long / ushr-long / or-long/2addr。 */
    public int longMath(int a, long b) {
        total += a;
        return (int) (total + b);
    }

    /** 双 catch：landing pad 生成，且不能覆盖 Throwable 兜底（对应提交 25377dc）。 */
    public int guarded(String s) {
        try {
            return Integer.parseInt(s);
        } catch (NumberFormatException e) {
            return -1;
        } catch (Throwable t) {
            return -2;
        }
    }

    /** packed-switch。 */
    public int pick(int k) {
        switch (k) {
            case 0: return 10;
            case 1: return 11;
            case 2: return 12;
            default: return -1;
        }
    }

    /** sparse-switch（case 稀疏到无法压成 packed）。 */
    public int sparse(int k) {
        switch (k) {
            case 1: return 1;
            case 1000: return 2;
            case 100000: return 3;
            default: return 0;
        }
    }

    /** new-array + fill-array-data。 */
    public int[] table() {
        return new int[] {3, 1, 4, 1, 5, 9, 2, 6};
    }

    /** double-to-float：走 d2c_bitcast_to_float 的窄化路径。 */
    public float ratiof() {
        return (float) ratio;
    }

    /** mul-double/2addr + iget-wide。 */
    public double ratio2() {
        return ratio * 2.0;
    }

    /** sget-object：静态字段解析缓存。 */
    public static String tag() {
        return TAG;
    }

    /** instance-of。 */
    public boolean isBase(Object o) {
        return o instanceof Base;
    }

    /** new-instance + invoke-direct（构造函数调用，注意 <init> 本身不被抽取）。 */
    public String makeLabel(String suffix) {
        Base b = new Base();
        return b.label() + suffix;
    }

    /** invoke-static 到别的类：D2C_RESOLVE_STATIC_METHOD 路径。 */
    public int callStatic(int x) {
        return Base.twice(x);
    }

    /** long 位运算：shl-long / shr-long / ushr-long / or-long/2addr / and-long。 */
    public long shift(long v, int n) {
        return ((v << n) | (v >>> 3)) & (v >> 1);
    }

    /** cmp-long + 三元 → if-ltz 等比较分支。 */
    public int cmp(long a, long b) {
        return a > b ? 1 : (a == b ? 0 : -1);
    }

    /** 数组读写：aget / aput / array-length；以及 test 分支（array-length 后条件跳转）。 */
    public int sum(int[] xs) {
        if (xs == null || xs.length == 0) {
            return 0;
        }
        int s = 0;
        for (int i = 0; i < xs.length; i++) {
            s += xs[i];
        }
        xs[0] = s;
        return s;
    }

    /** 对象数组 + aput-object / aget-object + check-cast。 */
    public Object firstOf(Object[] os) {
        if (os == null || os.length == 0) {
            return null;
        }
        Object o = os[0];
        return (Base) o;
    }

    /** int 除法/取余/取负：div-int / rem-int / neg-int / div-int/lit8。 */
    public int arith(int a, int b) {
        if (b == 0) {
            return -a;
        }
        return (a / b) + (a % b) + (a / 7);
    }

    /** float 运算：add-float / sub-float / mul-float / div-float / neg-float 等。 */
    public float fops(float a, float b) {
        return (a + b) * (a - b) / (a * b + 1.0f);
    }

    /** double → long → double：double-to-long / long-to-double 往返。 */
    public double dround(double v) {
        long l = (long) v;
        return (double) l + v;
    }

    /** int → float / float → int：int-to-float / float-to-int。 */
    public int f2i(float v) {
        return (int) v + (int) ((float) 3);
    }

    /** 位运算 int：and-int / or-int / xor-int / shl-int / shr-int / ushr-int 及 lit8/lit16 形式。 */
    public int bitops(int a, int b) {
        return ((a & b) | (a ^ b)) << 2 | (a >> 1) | (a >>> 3) | (a & 0xFF) | (b | 0xFFFF);
    }

    /** if-eq / if-ge / if-gt / if-lt / if-le / if-nez / if-eqz 系列。 */
    public int branches(int a, int b) {
        if (a == b) return 1;
        if (a >= b) return 2;
        if (a > b) return 3;
        if (a < b) return 4;
        if (a <= b) return 5;
        if (a != 0) return 6;
        if (b == 0) return 7;
        return 0;
    }

    /** const-string/jumbo 之外的宽常量 + put/get 对象字段。 */
    private Object slot;

    public Object swap(Object o) {
        Object old = slot;
        slot = o;
        return old;
    }

    /** 接口调用：invoke-interface（List.size）。 */
    public int sizeOf(java.util.List<Object> list) {
        return list == null ? -1 : list.size();
    }
}
