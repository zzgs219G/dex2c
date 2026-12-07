# -*- coding: utf-8 -*-
"""转译基础设施字符串的编译期密文化（P1）。

## 要解决什么

生成的 C++ 里有大量这类调用：

    D2C_RESOLVE_METHOD(clz, mid, "com/xxx/PayHelper", "doPay", "(I)V")

类名/方法名/签名全是明文常量，`strings libstub.so` 就能拿到「这个包里哪些
类被加固了」。加固产品的卖点应当是"代码进了 so 就看不见了"，名单泄漏直接
削掉这个卖点 —— 等于把 compiled_methods.txt 原样交付。

## 为什么不用 AY_OBFUSCATE（project/jni/nc/obfuscate.h）

实测过，不可行：它每个调用点生成一个 `thread_local` 对象，各带一份
完整解密代码。本仓库真实工程有 4674 个调用点 → so 从 696 KB 涨到 6.2 MB
（8.93 倍）。`--obfuscate` 开关仍在用它，那是给**业务字符串常量**用的
（数量少），不是这里的基础设施字符串（数量大）。

## 本方案：集中密文表 + 单个解密函数

    · 所有字符串去重后拼成一张密文表（.rodata，XOR）
    · 一张偏移表（uint32）定位每个字符串
    · 一个 noinline 的 d2c_str(idx) 解密到 thread_local 缓冲

实测（样本.apk 抽 5 类 33 方法）：so 53,632 → 61,192 B（+14.1%），
明文类名/签名归零。

## 两条硬约束（都踩过坑，别再犯）

1. **解密函数必须 noinline。** inline 会在每个调用点复制一份解密循环，
   实测 .text 从 662 KB 涨到 1.22 MB。
2. **绝不能用 std::string。** 仅仅为了拼 "Class not found: " + 类名 而引入
   std::string，会从 libc++_static.a 拖进整条异常链（__cxa_throw /
   __cxa_demangle / __gxx_personality_v0 / basic_string<wchar_t> 全套），
   实测 so 从 53 KB 涨到 395 KB（7.4 倍）。这正是 v1.0.3 用哈希表替换
   std::map 时省掉的那条链（见 docs/dex2c分发包与体积.md）。
   错误串改用静态 char 缓冲手工拼接。
"""

# 全局字符串池：字符串 → 索引。必须跨 dex、跨类**全局唯一**，
# 否则同名字符串会在表里存多份，索引也对不上（试过在单文件内 intern，
# 结果是每个文件各自一套表，链接期重复定义）。
_pool = []
_index = {}
_enabled = False


def enable(enabled=True):
    """由 dcc.py 在开始转译前调用。

    ⚠️ 关闭时 `ref()` 返回原始 C 字符串字面量，生成结果与改动前逐字节一致 ——
    这是保证不破坏既有 golden 基线的前提。
    """
    global _enabled
    _enabled = enabled


def is_enabled():
    return _enabled


def reset():
    """清空池。每次转译任务开始前必须调用，否则连续转译会串表。"""
    global _pool, _index, _enabled
    _pool = []
    _index = {}
    _enabled = False


def escape_c_string(s):
    """转成 C 字符串字面量内容。

    与 dex2c.util.hex_escape_string 的策略一致：非可打印/非 ASCII 一律 \\xNN。
    类名/签名里可以出现任意字节（实测真实样本有 `Ll/l֡᩸ܶ;` 这种），
    直接写进 .cpp 容易被编译器的字符集假设搞坏。
    """
    out = []
    for byte in s.encode("utf-8"):
        if byte in (0x22, 0x5C):          # " 和 \
            out.append("\\" + chr(byte))
        elif 0x20 <= byte < 0x7F:
            out.append(chr(byte))
        else:
            out.append("\\x%02x" % byte)
    return "".join(out)


def ref(s):
    """返回该字符串在生成代码里的表示。

    开启密文化：`d2c_str(12)` —— 编译期查表，运行期解密。
    关闭（默认）：`"com/xxx/Y"` —— 与改动前完全一致。
    """
    if not _enabled:
        return '"%s"' % escape_c_string(s)

    idx = _index.get(s)
    if idx is None:
        idx = len(_pool)
        _index[s] = idx
        _pool.append(s)
    return "d2c_str(%d)" % idx


def intern(s):
    """只登记不生成表达式，供 dcc.py 生成 DynamicRegister.cpp 时用。"""
    idx = _index.get(s)
    if idx is None:
        idx = len(_pool)
        _index[s] = idx
        _pool.append(s)
    return idx


def count():
    return len(_pool)


def dump_table():
    """生成 D2CStringTable.cpp / .h 的内容。返回 (cpp_text, h_text) 或 None。"""
    if not _pool:
        return None

    KEY = 0xA5
    blob = bytearray()
    offsets = []
    for s in _pool:
        offsets.append(len(blob))
        raw = s.encode("utf-8")
        for i, b in enumerate(raw):
            blob.append(b ^ ((KEY + i * 31) & 0xFF))
        blob.append(0)                    # NUL 结尾，便于校验/调试
    offsets.append(len(blob))             # 哨兵，省掉末尾的长度表

    def fmt_byte_array(name, data):
        lines = ["extern \"C\" const unsigned char %s[] = {" % name]
        # 每行 16 个，避免单行过长（编译器和 code review 都受不了）
        for i in range(0, len(data), 16):
            lines.append("    " + ",".join(str(b) for b in data[i:i + 16]) + ",")
        lines.append("};")
        return "\n".join(lines)

    cpp = []
    cpp.append("// 自动生成，勿手改。生成逻辑见 Dex2C 仓库 dex2c/strings.py。")
    cpp.append("// 集中密文表：所有转译基础设施字符串（类名/方法名/签名）的 XOR 密文。")
    cpp.append("// 解密函数在 D2CStringTable.h 里（noinline），全工程共用一份。")
    cpp.append("")
    cpp.append(fmt_byte_array("d2c_enc", blob))
    cpp.append("extern \"C\" const unsigned int d2c_enc_len = %d;" % len(blob))
    cpp.append("")
    cpp.append("extern \"C\" const unsigned int d2c_off[] = {")
    for i in range(0, len(offsets), 16):
        cpp.append("    " + ",".join(str(o) for o in offsets[i:i + 16]) + ",")
    cpp.append("};")
    cpp.append("extern \"C\" const unsigned int d2c_str_count = %d;" % len(_pool))
    cpp.append("")
    cpp.append("#include \"D2CStringTable.h\"")
    cpp.append("")
    cpp.append("// ⚠️ noinline 是必须的：inline 会让每个调用点各复制一份解密循环，")
    cpp.append("//    实测 .text 从 662KB 涨到 1.22MB。")
    cpp.append("//")
    cpp.append("// ⚠️⚠️ 不能用单块 thread_local 缓冲！生成的代码里同一行会有多个调用：")
    cpp.append("//    D2C_RESOLVE_METHOD(clz, mid, d2c_str(5), d2c_str(6), d2c_str(7))")
    cpp.append("//    若三者共用一块缓冲，解密会互相覆盖 —— 三个参数最后都指向")
    cpp.append("//    最后一个字符串，于是 FindClass 收到垃圾类名，真机报")
    cpp.append("//    ClassNotFoundException 白屏（v1.0.4 首版实测事故）。")
    cpp.append("//    改用环形槽位：连续 N 次调用各用各的槽，之后才回绕。")
    cpp.append("extern \"C\" __attribute__((noinline)) const char *d2c_str(unsigned idx) {")
    cpp.append("    // 环形槽位。同一行最多几个 d2c_str 参数？最坏情况是")
    cpp.append("    // D2C_RESOLVE_METHOD 的 (类名, 方法名, 签名) = 3 个，")
    cpp.append("    // 留 8 个槽位足以覆盖嵌套调用，且每个槽 1KB 只在首次触及才落页。")
    cpp.append("    static thread_local char bufs[8][1024];")
    cpp.append("    static thread_local unsigned slot = 0;")
    cpp.append("    char *buf = bufs[slot];")
    cpp.append("    slot = (slot + 1) & 7u;")
    cpp.append("    const unsigned KEY = 0x%02Xu;" % KEY)
    cpp.append("    unsigned off = d2c_off[idx];")
    cpp.append("    unsigned end = (idx + 1 < d2c_str_count) ? d2c_off[idx + 1] : d2c_enc_len;")
    cpp.append("    unsigned len = end - off - 1u;")
    cpp.append("    if (len >= 1024u) len = 1023u;")
    cpp.append("    for (unsigned i = 0; i < len; i++)")
    cpp.append("        buf[i] = (char)(d2c_enc[off + i] ^ (unsigned char)(KEY + i * 31u));")
    cpp.append("    buf[len] = '\\0';")
    cpp.append("    return buf;")
    cpp.append("}")
    cpp.append("")
    cpp.append("// \"Class not found: \" + 类名。")
    cpp.append("// ⚠️ 手工拼静态缓冲，**不要**改成 std::string —— 那会把整条 libc++")
    cpp.append("//    异常链拉进 so（实测 53KB → 395KB）。")
    cpp.append("extern \"C\" __attribute__((noinline)) const char *d2c_err(unsigned idx) {")
    cpp.append("    static thread_local char ebuf[512];")
    cpp.append("    const char *pfx = \"Class not found: \";")
    cpp.append("    unsigned i = 0;")
    cpp.append("    while (pfx[i] && i < sizeof(ebuf) - 1) { ebuf[i] = pfx[i]; i++; }")
    cpp.append("    const char *t = d2c_str(idx);")
    cpp.append("    unsigned j = 0;")
    cpp.append("    while (t[j] && i < sizeof(ebuf) - 1) { ebuf[i++] = t[j++]; }")
    cpp.append("    ebuf[i] = '\\0';")
    cpp.append("    return ebuf;")
    cpp.append("}")

    h = """#ifndef _D2C_STRING_TABLE_H_
#define _D2C_STRING_TABLE_H_

// 集中密文表接口。实现见 D2CStringTable.cpp（自动生成）。
//
// 用法：生成代码里 d2c_str(N) 取代原来的字面量 "com/xxx/Y"。
// 返回值是 thread_local 共用缓冲，**不能长期持有** —— D2C_RESOLVE_* 与
// RegisterNatives 都是立即消费，用法安全。若将来有调用方要保存指针，
// 必须自行复制。

extern "C" const unsigned char d2c_enc[];
extern "C" const unsigned int d2c_enc_len;
extern "C" const unsigned int d2c_off[];
extern "C" const unsigned int d2c_str_count;

extern "C" const char *d2c_str(unsigned idx);
extern "C" const char *d2c_err(unsigned idx);

#endif
"""
    return "\n".join(cpp) + "\n", h
