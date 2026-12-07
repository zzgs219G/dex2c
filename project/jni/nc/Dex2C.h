#ifndef _DEX2C_H_
#define _DEX2C_H_

/* ── 业务方法的段属性 ──────────────────────────────────────────────────
 *
 * 默认值是 `.text.ncc`。**关键性质：链接后它会被合并进 `.text`**，
 * 最终 so 的段表里看不到 `ncc` 字样（实测 strings 搜 `ncc` 为 0 条）。
 *
 * 为什么不用独立的 `.ncc`（2026-12 改）：
 *   · 独立段名是明显的加固指纹 —— 逆向者一扫段表就知道这个 so 被处理过。
 *     消费方明确指出这一点：业务代码应当"老老实实待在 .text 里"。
 *   · 以 `.text.` 开头的段是 GNU 链接器的"孤儿段"默认规则范围，
 *     链接时自动并入 `.text`，段名不保留。
 *
 * 为什么还写 `.text.ncc` 而不是干脆不写 section：
 *   · `-ffunction-sections` 下每个函数本来就独立成 `.text.<函数名>`，
 *     加这个前缀只是统一命名，不影响优化或回收。
 *   · 保留宏是为了下游能覆盖（见下）。
 *   实测三种形态体积几乎相同（-Oz + gc + icf）：
 *     `.ncc` 22,528 B / `.text.ncc` 22,456 B / 纯 extern "C" 22,440 B
 *
 * ⚠️ 下游 VMP 的取舍（必须知道）：
 *   Amice VMP 与 so-section-lock.py 都需要【链接后仍独立存在的段】。
 *   `.text.ncc` 被合并后无法用于这两个工具。要在 dex2c 产物上接 VMP，
 *   必须由下游用 -DD2C_METHOD_SECTION 覆盖成 nox 自己的段名。
 *
 *   ⚠️ 但**绝不能用 nox 的 `.ncx` / `.ncxr` / `.ncxh` / `.ncxhr` 系列** ——
 *   那是锁箱设施的专属段，dex2c 占用会与 nox 冲突（段被两方同时处理）。
 *   确需接 VMP 时由下游自行选定不与 nox 撞名的段，并自行承担验证。
 *
 * ⚠️ 另一条约束：`--dynamic-register` 的注册表存 (void *)Java_xxx 会取
 *   函数地址，Amice 判为 non-call address use 而静默跳过 VMP。
 *   要 VMP 就必须同时用 --dex2c-static-register（消费方已知）。
 */
#ifndef D2C_METHOD_SECTION
/* ⚠️ 必须含 extern "C"：JNI 按未修饰的符号名查找函数。
 *    最初版只写了 section 属性，生成代码里的 extern "C" 被替换掉 →
 *    C++ 名字修饰 → FindClass/RegisterNatives 找不到符号。
 *    golden 里 `extern "C"` → `D2C_METHOD_SECTION` 的差异查出来的。 */
#define D2C_METHOD_SECTION extern "C" __attribute__((section(".text.ncc")))
#endif


#include <jni.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <android/log.h>
#include <obfuscate.h>

//#define DEBUG

#define D2C_RESOLVE_CLASS(cached_class, class_name)                          \
  if (cached_class == NULL && d2c_resolve_class(env, &cached_class, class_name)) {                   \
    goto EX_HANDLE;                                                            \
  }

#define D2C_RESOLVE_METHOD(cached_class, cached_method, class_name, method_name, signature)                             \
    if (cached_method == NULL && d2c_resolve_method(env, &cached_class, &cached_method, false, class_name, method_name, signature)) {            \
        goto EX_HANDLE;                                                                                                     \
    }

#define D2C_RESOLVE_STATIC_METHOD(cached_class, cached_method, class_name, method_name, signature)                      \
    if (cached_method == NULL && d2c_resolve_method(env, &cached_class, &cached_method, true, class_name, method_name, signature)) {             \
        goto EX_HANDLE;                                                                                                     \
    }

#define D2C_RESOLVE_FIELD(cached_class, cached_field, class_name, field_name, signature)                               \
  if (cached_field == NULL && d2c_resolve_field(env, &cached_class, &cached_field, false, class_name, field_name, signature)) {                  \
    goto EX_HANDLE;                                                                                                         \
  }

#define D2C_RESOLVE_STATIC_FIELD(cached_class, cached_field, class_name, field_name, signature)                        \
  if (cached_field == NULL && d2c_resolve_field(env, &cached_class, &cached_field, true, class_name, field_name, signature)) {                   \
    goto EX_HANDLE;                                                                                                         \
  }

#define D2C_CHECK_PENDING_EX                                                   \
  if (env->ExceptionCheck()) {                                                 \
    goto EX_HANDLE;                                                            \
  }

#define D2C_GET_PENDING_EX                                                     \
  exception = env->ExceptionOccurred();                                        \
  env->ExceptionClear();                                                       \

#define D2C_GOTO_UNWINDBLOCK                                                   \
  env->Throw(exception);                                                       \
  env->DeleteLocalRef(exception);                                              \
  goto EX_UnwindBlock;

#define D2C_NOT_NULL(obj)                                                               \
  if (obj == NULL) {                                                                    \
    d2c_throw_exception(env, "java/lang/NullPointerException", "NullPointerException"); \
    goto EX_HANDLE;                                                                     \
  }

#define D2C_CHECK_CAST(obj, clz, class_name)                                \
  if (d2c_check_cast(env, obj, clz, class_name)) {                          \
    goto EX_HANDLE;                                                         \
  }

#ifdef DEBUG
#define LOGD(...)                                                           \
  __android_log_print(ANDROID_LOG_DEBUG, "Dex2C", __VA_ARGS__)
#else
#define LOGD(...) (0)
#endif

inline jdouble d2c_bitcast_to_double(uint64_t val) {
    union {
        double dest;
        uint64_t src;
    } conv;
    conv.src = val;
    return conv.dest;
}

inline jfloat d2c_bitcast_to_float(uint32_t val) {
    union {
        float dest;
        uint32_t src;
    } conv;
    conv.src = val;
    return conv.dest;
}

inline double d2c_long_to_double(int64_t l) {
    return static_cast<double>(l);
}

inline float d2c_long_to_float(int64_t l) {
    return static_cast<float>(l);
}

int64_t d2c_double_to_long(double val);

int32_t d2c_double_to_int(double val);

int64_t d2c_float_to_long(float val);

int32_t d2c_float_to_int(float val);

void d2c_filled_new_array(JNIEnv *env, jarray array, const char *type, jint count, ...);

void d2c_throw_exception(JNIEnv *env, const char *name, const char *msg);

inline bool d2c_is_instance_of(JNIEnv *env, jobject instance, jclass clz) {
    if (instance) {
        return env->IsInstanceOf(instance, clz);
    } else {
        return false;
    }
}

bool d2c_is_instance_of(JNIEnv *env, jobject instance, const char *class_name);

inline bool d2c_is_same_object(JNIEnv *env, jobject obj1, jobject obj2) {
    if (obj1 == obj2) {
        return true;
    }
    if (obj1 && obj2) {
        return env->IsSameObject(obj1, obj2);
    } else {
        return false;
    }
}

/* The following functions return true if exception occurred */
bool d2c_check_cast(JNIEnv *env, jobject instance, jclass clz, const char *class_name);

bool d2c_resolve_class(JNIEnv *env, jclass *cached_class, const char *class_name);

bool d2c_resolve_method(JNIEnv *env, jclass *cached_class, jmethodID *cached_method, bool is_static,
                        const char *class_name, const char *method_name, const char *signature);

bool d2c_resolve_field(JNIEnv *env, jclass *cached_class, jfieldID *cached_field, bool is_static,
                       const char *class_name, const char *field_name, const char *signature);

#endif
