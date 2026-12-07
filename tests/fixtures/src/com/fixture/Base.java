package com.fixture;

/**
 * 父类。存在的唯一目的是给 Sample 提供 invoke-super 的两种写法：
 *   ① 目标类 == 真实父类（Base.value/label 被子类 super 调用）
 *   ② 目标类 == 当前类自身（javac 对 super.foo() 写的是 invokespecial 父类，
 *      但 Kotlin/Scala 与部分 dexer 会写成当前类 —— 见 writer.py:408 的注释）
 *
 * ⚠️ 改动本文件会让 tests/golden/*.cpp 全部失效。
 *    改完必须重跑 tests/tools/gen_fixture.sh 并重新生成 golden。
 */
public class Base {
    public int counter = 1;
    public static String TAG = "base";

    public int value() {
        return counter;
    }

    public String label() {
        return "base-label";
    }

    public static int twice(int x) {
        return x * 2;
    }
}
