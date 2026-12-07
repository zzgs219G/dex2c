LOCAL_PATH:= $(call my-dir)

include $(CLEAR_VARS)
LOCAL_MODULE    := stub
LOCAL_LDLIBS    := -llog

LOCAL_LDFLAGS += "-Wl,-z,max-page-size=16384"

# -ffunction-sections/-fdata-sections：每个函数独立成段。
# 与 BusinessMethod 的 section 属性配套 —— 没有它，编译器仍可能把
# 相邻函数合并进同一段，--gc-sections 也无法按函数回收未引用代码。
# 只在链接期加 --gc-sections（此处不加，避免误删被 JNI 动态引用的符号：
# 本 so 的导出面由 JNIEXPORT/RegisterNatives 决定，不是靠链接器推断）。
LOCAL_CPPFLAGS += -ffunction-sections -fdata-sections

SOURCES := $(wildcard $(LOCAL_PATH)/nc/*.cpp)
LOCAL_C_INCLUDES := $(LOCAL_PATH)/nc

LOCAL_SRC_FILES := $(SOURCES:$(LOCAL_PATH)/%=%)

include $(BUILD_SHARED_LIBRARY)
