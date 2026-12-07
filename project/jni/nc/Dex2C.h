#ifndef _DEX2C_H_
#define _DEX2C_H_

/* ── 业务方法独立成段（2026-12）─────────────────────────────────────────
 *
 * 转译出的业务方法默认放进 .ncc 段，而不是混在 .text 里。
 * （ncc = native compiled code，dex2c 自己的命名空间，
 *   刻意避开 nox 的 .ncx/.ncxr/.ncxh 系列，两者互不干扰。）
 *
 * 为什么：下游加固（nox 的 VMP / 段加密）只能处理【自定义段】。
 *   · Amice VMP 用 __attribute__((section(".ncx"), annotate("+vm_virtualize")))
 *     标记函数，目标必须是独立段；
 *   · so-section-lock.py 只加密自定义段（默认 .ncx），不动 .text/.rodata。
 * 函数混在 .text 里时这两项都够不着 —— 抽出来的方法永远上不了 VMP。
 *
 * 段名走宏，不硬编码：
 *   下游要接 VMP 时 -DD2C_METHOD_SECTION='extern "C" __attribute__((section(".ncx"), annotate("+vm_virtualize")))'，
 *   段名真相源始终是 nox 的 nc_guard_layout.h，dex2c 不绑定那份契约。
 *   不想要独立段的使用方 -DD2C_METHOD_SECTION='extern "C"' 即可退回全 .text，
 *   行为与历史版本一致。
 *
 * ⚠️ 注意与 --dynamic-register 的冲突：注册表存 (void *)Java_xxx 会取
 *   函数地址，Amice 判为 non-call address use 而静默跳过 VMP。
 *   要 VMP 就必须同时用 --dex2c-static-register（消费方已知此约束）。
 */
#ifndef D2C_METHOD_SECTION
/* ⚠️ 必须含 extern "C"：JNI 按未修饰的符号名查找函数。
 *    最初版只写了 section 属性，生成代码里的 extern "C" 被替换掉 →
 *    C++ 名字修饰 → FindClass/RegisterNatives 找不到符号。
 *    golden 里 `extern "C"` → `D2C_METHOD_SECTION` 的差异查出来的。 */
#define D2C_METHOD_SECTION extern "C" __attribute__((section(".ncc")))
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
