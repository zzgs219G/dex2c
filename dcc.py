#!/usr/bin/env python
# coding=utf-8
import argparse
import os
import re
import sys
import json
import io
import zipfile

from os import path
from logging import getLogger, INFO
# androguard 走兼容层：vendored 3.3.5 与主线 4.x 的 import 路径不同，
# 统一从 androguard_compat 取，换版本只改那一个文件（见其头注释）。
from androguard_compat import androconf, analysis, show_logging
from androguard_compat import apk, dvm
from androguard_compat import read
from dex2c.compiler import Dex2C
from dex2c import strings as d2c_strings
from dex2c.util import (
    JniLongName,
    get_method_triple,
    get_access_method,
    is_synthetic_method,
    is_native_method,
)
from subprocess import check_call, PIPE, STDOUT, run, CalledProcessError
from random import choice
from string import ascii_letters, digits
from shutil import copy, move, make_archive, rmtree, copytree, which


current_dir = os.path.dirname(os.path.abspath(__file__))
tools_dir = os.path.join(current_dir, "tools")

APKEDITOR = os.path.join(tools_dir, "apkeditor.jar")
APKEDITOR2 = os.path.join(tools_dir, "apkeditor.bat")
SIGNJAR = os.path.join(tools_dir, "apksigner.jar")
MANIFEST_EDITOR = os.path.join(tools_dir, "manifest-editor.jar")
NDKBUILD = "ndk-build"
BUNDLED_ZIPALIGN = os.path.join(tools_dir, "zipalign")

# JVM flags used when apkeditor.jar is invoked directly (Linux/Termux).
# Mirrors the flags of tools/apkeditor so behavior matches the old wrapper.
APKEDITOR_JAVA_OPTS = [
    "-Xmx1024M",
    "-Dfile.encoding=utf-8",
    "-Djdk.util.zip.disableZip64ExtraFieldValidation=true",
    "-Djdk.nio.zipfs.allowDotZipEntry=true",
]

SKIP_SYNTHETIC_METHODS = False
IGNORE_APP_LIB_ABIS = False
Logger = getLogger("dcc")


def is_windows():
    return os.name == "nt"


def is_termux():
    # Termux reports os.name == "posix" like a normal Linux system; the
    # reliable signals are the $PREFIX path and TERMUX_VERSION set by the app.
    prefix = os.environ.get("PREFIX", "")
    return "com.termux" in prefix or "TERMUX_VERSION" in os.environ


def normalize_path(p):
    """Unify path separators for values read from dcc.cfg.

    dcc.cfg may carry Windows separators (e.g. "tools\\apkeditor.jar"). POSIX
    treats "\\" as a regular character, which makes path.exists() fail and
    breaks subprocess calls on Linux/Termux. Windows accepts "/" natively,
    so converting to the platform separator is safe on every platform.
    """
    if not p:
        return p
    return os.path.normpath(p.replace("\\", os.sep).replace("/", os.sep))


def cpu_count():
    num_processes = os.cpu_count()
    if num_processes is None:
        num_processes = 2
    return num_processes


# n
def create_tmp_directory():
    Logger.info("Creating .tmp folder")
    if not path.exists(".tmp"):
        os.mkdir(".tmp")


# n
def get_random_str(length=8):
    characters = ascii_letters + digits
    result = "".join(choice(characters) for i in range(length))
    return result


# n
def make_temp_dir(prefix="dcc"):
    random_str = get_random_str()
    tmp = path.join(".tmp", prefix + random_str)

    while path.exists(tmp) and path.isdir(tmp):
        random_str = get_random_str()
        tmp = path.join(".tmp", prefix + random_str)
    os.mkdir(tmp)
    tmp = os.path.normpath(tmp)

    return tmp


# n
def make_temp_file(suffix=""):
    random_str = get_random_str()
    tmp = path.join(".tmp", random_str + suffix)

    while path.exists(tmp) and path.isfile(tmp):
        random_str = get_random_str()
        tmp = path.join(".tmp", random_str + suffix)
    open(tmp, "w", encoding="utf-8")

    return tmp


# n
def clean_tmp_directory():
    tmpdir = ".tmp"
    try:
        Logger.info("Removing .tmp folder")
        rmtree(tmpdir)
    except OSError:
        # "rd" is a Windows builtin; on Linux/Termux just warn instead of
        # spawning a doomed shell call.
        if is_windows():
            run(["rd", "/s", "/q", tmpdir], shell=True)
        else:
            Logger.warning("Failed to remove .tmp folder")


class ApkEditor(object):
    dcc_cfg = {}
    with open("dcc.cfg", encoding="utf-8") as fp:
        dcc_cfg = json.load(fp)

    # dcc.cfg paths may use Windows separators; normalize before any
    # existence check or invocation, and fall back to the bundled jar
    # when the configured path does not exist on this machine.
    cfg_apkeditor = normalize_path(dcc_cfg["apkeditor"])
    APKEDITOR = cfg_apkeditor if path.exists(cfg_apkeditor) else APKEDITOR

    @staticmethod
    def command(*args):
        """Build the apkeditor command line for the current platform.

        Windows keeps the bundled .bat wrapper (unchanged behavior). On
        Linux and Termux the jar is invoked directly: the bundled bash
        wrapper depends on /bin utilities that do not exist on Termux.
        """
        if is_windows():
            return [APKEDITOR2, *args]
        if is_termux():
            return ["java", *APKEDITOR_JAVA_OPTS, "-jar", ApkEditor.APKEDITOR, *args]
        return ["java", *APKEDITOR_JAVA_OPTS, "-jar", ApkEditor.APKEDITOR, *args]

    @staticmethod
    def decompile(apk):
        outdir = make_temp_dir("dcc-apkeditor-")
        # -no-dex-debug：解包时不读调试信息(.line/.local/.param)，回编出的 dex
        # 自然没有 debug_info。
        #
        # 为什么必须加：dex2c 的流程是「解包 → 改 smali → 回编」。原包经过
        # R8 处理后 debug_info 已被剥掉(实测 1,037 条 / 65KB)，但回编时
        # smali 里的调试指令被完整写回，debug_info 暴涨到 15,821 条 / 1MB
        # ——未压缩 +914KB，压缩进 APK 后约 +313KB。
        # 这份信息对运行时零作用，只在崩溃时用来还原源码行号。Release 包不需要。
        #
        # 与 artifact-pipeline 的 lib-repack.sh:39 保持一致：
        #   java -jar apktool.jar d -r -f --no-debug-info ...
        # 那边用 apktool 的 --no-debug-info，这边用 ApkEditor 的 -no-dex-debug，
        # 是同一个语义（报错八：剥离 debug_info，dex 缩小约 1.8MB）。
        check_call(
            ApkEditor.command("d", "-f", "-t", "raw", "-no-dex-debug", "-i", apk, "-o", outdir)
        )
        return outdir

    @staticmethod
    def decompile_raw(apk):
        """**只解出原始 dex**（`-dex`）—— 不反汇编 smali。

        `-dex` 时 apkeditor 把 classes.dex 原样放进 `<outdir>/dex/classes.dex`，
        不做 baksmali（实测 0.5s vs 3.5s），回编也只需 0.8s vs 9.7s。

        与 [decompile] 的差别只在 smali 那一层：`root/`（lib/assets/res/…）与
        `AndroidManifest.xml.bin` 两处都有，manifest-editor 照常能用。
        """
        outdir = make_temp_dir("dcc-apkeditor-raw-")
        check_call(
            ApkEditor.command("d", "-f", "-t", "raw", "-no-dex-debug", "-dex", "-i", apk, "-o", outdir)
        )
        return outdir

    @staticmethod
    def compile(decompiled_dir):
        unsigned_apk = make_temp_file("-unsigned.apk")
        check_call(
            ApkEditor.command("b", "-f", "-i", decompiled_dir, "-o", unsigned_apk),
            stderr=STDOUT,
        )
        return unsigned_apk


# n
def change_min_sdk(command=list(), min_sdk="21", update_existing=True):
    if "--min-sdk-version" in command:
        if update_existing:
            min_sdk_value_index = command.index("--min-sdk-version") + 1
            command[min_sdk_value_index] = min_sdk
        else:
            return
    else:
        command.append("--min-sdk-version")
        command.append(min_sdk)


# n
def change_max_sdk(command=list(), max_sdk="33", update_existing=True):
    if "--max-sdk-version" in command:
        if update_existing:
            max_sdk_value_index = command.index("--max-sdk-version") + 1
            command[max_sdk_value_index] = max_sdk
        else:
            return
    else:
        command.append("--max-sdk-version")
        command.append(max_sdk)


# n
def find_zipalign():
    """Locate zipalign: PATH first, then the bundled aarch64 static build.

    The bundled tools/zipalign (from lzhiyong/android-sdk-tools, AOSP
    Apache-2.0) makes standalone use work out of the box on Termux. It is
    an aarch64 ELF, so only fall back to it on aarch64 hosts — otherwise
    x86_64 hosts would fail with "Exec format error" instead of a clear
    "zipalign not found".
    """
    path = which("zipalign")
    if path:
        return path
    if (
        not is_windows()
        and os.uname().machine == "aarch64"
        and os.access(BUNDLED_ZIPALIGN, os.X_OK)
    ):
        return BUNDLED_ZIPALIGN
    return "zipalign"


def zipalign(input_apk, output_apk):
    Logger.info(f"Zipaligning {input_apk} -> {output_apk}")
    command = [find_zipalign()]

    def _new_zipalign():
        try:
            result = run(command, input="", stderr=PIPE, text=True)
            return "-P <pagesize_kb>" in result.stderr
        except (CalledProcessError, FileNotFoundError):
            return False

    if _new_zipalign():
        Logger.info("Using latest zipalign (-P 16)")
        command.extend(["-P", "16", "-f", "4"])
    else:
        Logger.info("Using legacy zipalign (-p)")
        command.extend(["-p", "-f", "4"])

    command.extend([input_apk, output_apk])

    try:
        check_call(command, stderr=STDOUT)
    except Exception as ex:
        Logger.error("Zipaligning %s failed!" % input_apk, exc_info=True)
        print(f"{str(ex)}")


def sign(unsigned_apk, signed_apk):
    signature = {}
    keystore = ""

    Logger.info(f"Signing {unsigned_apk} -> {signed_apk}")

    with open("dcc.cfg", encoding="utf-8") as fp:
        dcc_cfg = json.load(fp)
        signature = dcc_cfg["signature"]
        # Normalize separators before the existence check: a backslash path
        # from dcc.cfg fails path.exists() on Linux/Termux and would make
        # signing silently fall back to the unsigned apk.
        keystore = normalize_path(signature["keystore_path"])

    if (
        signature["v1_enabled"] is False
        and signature["v2_enabled"] is False
        and signature["v3_enabled"] is False
    ):
        Logger.warning("At least one signing scheme should be enabled from v1, v2 & v3")
        move_unsigned(unsigned_apk, signed_apk)
        return

    if not path.exists(keystore) or not path.isfile(keystore):
        Logger.error("KeyStore not found in defined path or not recognized as a file")
        move_unsigned(unsigned_apk, signed_apk)
        return

    command = [
        "java",
        "-jar",
        SIGNJAR,
        "sign",
        "--in",
        unsigned_apk,
        "--out",
        signed_apk,
        "--ks",
        keystore,
        "--ks-key-alias",
        signature["alias"],
        "--ks-pass",
        "pass:" + signature["keystore_pass"],
        "--key-pass",
        "pass:" + signature["store_pass"],
    ]

    command.append("--v1-signing-enabled")
    command.append("true" if signature["v1_enabled"] is True else "false")
    command.append("--v2-signing-enabled")
    command.append("true" if signature["v2_enabled"] is True else "false")
    command.append("--v3-signing-enabled")
    command.append("true" if signature["v3_enabled"] is True else "false")
    command.append("--v4-signing-enabled")
    command.append("false")

    if signature["v1_enabled"] is True:
        change_min_sdk(command, "21")
        change_max_sdk(command, "23")
        command.append("--v1-signer-name")
        command.append("ANDROID")

    if signature["v2_enabled"] is True:
        change_min_sdk(command, "24", False)
        change_max_sdk(command, "26")

    if signature["v3_enabled"] is True:
        change_min_sdk(command, "28", False)
        change_max_sdk(command, "29")

    try:
        check_call(command, stderr=STDOUT)
    except Exception as ex:
        Logger.error("Signing %s failed!" % unsigned_apk, exc_info=True)
        print(f"{str(ex)}")
        move_unsigned(unsigned_apk, signed_apk)


def move_unsigned(unsigned_apk, signed_apk):
    Logger.info("Moving unsigned apk -> " + signed_apk)
    copy(unsigned_apk, signed_apk)


def build_project(project_dir):
    _cmd = [NDKBUILD, "-C", project_dir]
    try:
        cmd = _cmd + ["-j%d" % cpu_count()]
        check_call(cmd, stderr=STDOUT)
    except CalledProcessError:
        Logger.warning("Parallel build failed, retrying serial build...")
        check_call(_cmd, stderr=STDOUT)


def auto_vm(filename):
    ret = androconf.is_android(filename)
    dex_files = list()

    if ret == "APK":
        for dex in apk.APK(filename).get_all_dex():
            dex_files.append(dvm.DalvikVMFormat(dex))

    elif ret == "DEX" or ret == "DEY":
        dex_files.append(dvm.DalvikVMFormat(read(filename)))

    else:
        raise Exception("Unsupported file %s" % filename)

    return dex_files


class MethodFilter(object):
    def __init__(self, rules, vm):
        self._compile_filters = []
        self._keep_filters = []
        self._compile_full_match = set()

        self.conflict_methods = set()
        self.native_methods = set()
        self.annotated_methods = set()

        self._load_filter_rules(rules)
        self._init_conflict_methods(vm)
        self._init_native_methods(vm)
        self._init_annotation_methods(vm)

    def _load_filter_rules(self, rules):
        for line in rules:
            line = line.strip()
            if line[0] == "!":
                line = line[1:].strip()
                self._keep_filters.append(re.compile(line))
            elif line[0] == "=":
                line = line[1:].strip()
                self._compile_full_match.add(line)
            else:
                self._compile_filters.append(re.compile(line))

    def _init_conflict_methods(self, vm):
        all_methods = {}
        for m in vm.get_methods():
            method_triple = get_method_triple(m, return_type=False)
            if method_triple in all_methods:
                self.conflict_methods.add(m)
                self.conflict_methods.add(all_methods[method_triple])
            else:
                all_methods[method_triple] = m

    def _init_native_methods(self, vm):
        for m in vm.get_methods():
            cls_name, name, _ = get_method_triple(m)

            access = get_access_method(m.get_access_flags())
            if "native" in access:
                self.native_methods.add((cls_name, name))

    def _add_annotation_method(self, method):
        if not is_synthetic_method(method) and not is_native_method(method):
            self.annotated_methods.add(method)

    def _init_annotation_methods(self, vm):
        for c in vm.get_classes():
            adi_off = c.get_annotations_off()
            if adi_off == 0:
                continue

            adi = vm.CM.get_obj_by_offset(adi_off)
            annotated_class = False
            # ref:https://github.com/androguard/androguard/issues/175
            if adi.get_class_annotations_off() != 0:
                ann_set_item = vm.CM.get_obj_by_offset(adi.get_class_annotations_off())
                for aoffitem in ann_set_item.get_annotation_off_item():
                    annotation_item = vm.CM.get_obj_by_offset(
                        aoffitem.get_annotation_off()
                    )
                    encoded_annotation = annotation_item.get_annotation()
                    type_desc = vm.CM.get_type(encoded_annotation.get_type_idx())
                    if type_desc.endswith("Dex2C;"):
                        annotated_class = True
                        for method in c.get_methods():
                            self._add_annotation_method(method)
                        break

            if not annotated_class:
                for mi in adi.get_method_annotations():
                    method = vm.get_method_by_idx(mi.get_method_idx())
                    ann_set_item = vm.CM.get_obj_by_offset(mi.get_annotations_off())

                    for aoffitem in ann_set_item.get_annotation_off_item():
                        annotation_item = vm.CM.get_obj_by_offset(
                            aoffitem.get_annotation_off()
                        )
                        encoded_annotation = annotation_item.get_annotation()
                        type_desc = vm.CM.get_type(encoded_annotation.get_type_idx())
                        if type_desc.endswith("Dex2C;"):
                            self._add_annotation_method(method)

    def should_compile(self, method):
        # don't compile functions that have same parameter but differ return type
        if method in self.conflict_methods:
            return False

        # synthetic method
        if is_synthetic_method(method) and SKIP_SYNTHETIC_METHODS:
            return False

        # native method
        if is_native_method(method):
            return False

        method_triple = get_method_triple(method)
        cls_name, name, _ = method_triple

        # Skip static constructor
        if name == "<clinit>":
            return False

        # Skip public constructor
        if name == "<init>":
            return False

        # Android VM may find the wrong method using short jni name
        # don't compile function if there is a same named native method
        if (cls_name, name) in self.native_methods:
            return False

        full_name = "".join(method_triple)
        for rule in self._keep_filters:
            if rule.search(full_name):
                return False

        if full_name in self._compile_full_match:
            return True

        if method in self.annotated_methods:
            return True

        for rule in self._compile_filters:
            if rule.search(full_name):
                return True

        return False


def copy_compiled_libs(project_dir, decompiled_dir):
    compiled_libs_dir = path.join(project_dir, "libs")
    decompiled_libs_dir = path.join(decompiled_dir, "root", "lib")
    if not path.exists(compiled_libs_dir):
        return
    if not path.exists(decompiled_libs_dir):
        copytree(compiled_libs_dir, decompiled_libs_dir)
        return

    for abi in os.listdir(decompiled_libs_dir):
        dst = path.join(decompiled_libs_dir, abi)
        src = path.join(compiled_libs_dir, abi)
        if not path.exists(src) and abi == "armeabi":
            src = path.join(compiled_libs_dir, "armeabi-v7a")
            Logger.warning("Use armeabi-v7a for armeabi")

        if not path.exists(src):
            if IGNORE_APP_LIB_ABIS:
                continue
            else:
                raise Exception("ABI %s is not supported!" % abi)
        # n
        android_mk_filename = "project/jni/Android.mk"
        local_module_value = ""
        with open(android_mk_filename, "r", encoding="utf-8") as android_mk_file:
            for line in android_mk_file:
                if line.startswith("LOCAL_MODULE"):
                    _, local_module_value = line.split(":=", 1)
                    local_module_value = local_module_value.strip()
                    break

        libnc = path.join(src, "lib" + local_module_value + ".so")
        copy(libnc, dst)


def native_class_methods(smali_path, compiled_methods):
    def next_line():
        return fp.readline()

    def handle_annotanion():
        while True:
            line = next_line()
            if not line:
                break
            s = line.strip()
            code_lines.append(line)
            if s == ".end annotation":
                break
            else:
                continue

    def handle_method_body():
        while True:
            line = next_line()
            if not line:
                break
            s = line.strip()
            if s == ".end method":
                break
            elif s.startswith(".annotation runtime") and s.find("Dex2C") < 0:
                code_lines.append(line)
                handle_annotanion()
            else:
                continue

    code_lines = []
    class_name = ""
    with open(smali_path, "r", encoding="utf-8") as fp:
        while True:
            line = next_line()
            if not line:
                break
            code_lines.append(line)
            line = line.strip()
            if line.startswith(".class"):
                class_name = line.split(" ")[-1]
            elif line.startswith(".method"):
                current_method = line.split(" ")[-1]
                param = current_method.find("(")
                name, proto = current_method[:param], current_method[param:]
                if (class_name, name, proto) in compiled_methods:
                    if line.find(" native ") < 0:
                        code_lines[-1] = code_lines[-1].replace(
                            current_method, "native " + current_method
                        )
                    handle_method_body()
                    code_lines.append(".end method\n")

    with open(smali_path, "w", encoding="utf-8") as fp:
        fp.writelines(code_lines)


def native_compiled_dexes(decompiled_dir, compiled_methods):
    Logger.info("Editing smali files...")
    todo = []
    # smali/ classes, classes2, classes3 ...
    classes_output = list(
        filter(
            lambda x: x.find("classes") >= 0, os.listdir(path.join(decompiled_dir, "smali"))
        )
    )
    # print(classes_output)
    todo = []
    for classes in classes_output:
        for method_triple in compiled_methods.keys():
            cls_name, name, proto = method_triple
            cls_name = cls_name[1:-1]  # strip L;
            smali_path = (path.join(path.join(decompiled_dir, "smali"), classes, cls_name) + ".smali")
            if path.exists(smali_path):
                todo.append(smali_path)
    # print(smali_path)

    for smali_path in todo:
        native_class_methods(smali_path, compiled_methods)


def write_string_table(project_dir):
    """生成 jni/nc/D2CStringTable.cpp / .h（集中密文表）。

    池在转译阶段由 dex2c.strings.ref() 填充，这里只负责落盘。
    见 dex2c/strings.py 顶部注释：为什么不用 AY_OBFUSCATE、为什么必须
    noinline、为什么绝不能用 std::string。
    """
    built = d2c_strings.dump_table()
    if built is None:
        # 池为空 = 没抽到任何方法，不该走到这里（调用方已提前 return）
        return
    cpp_text, h_text = built
    source_dir = path.join(project_dir, "jni", "nc")
    if not path.exists(source_dir):
        os.makedirs(source_dir)
    with open(path.join(source_dir, "D2CStringTable.cpp"), "w",
              encoding="utf-8") as fp:
        fp.write(cpp_text)
    with open(path.join(source_dir, "D2CStringTable.h"), "w",
              encoding="utf-8") as fp:
        fp.write(h_text)
    Logger.info("String table: %d unique strings" % d2c_strings.count())


def write_compiled_methods(project_dir, compiled_methods):
    source_dir = path.join(project_dir, "jni", "nc")
    if not path.exists(source_dir):
        os.makedirs(source_dir)

    for method_triple, code in compiled_methods.items():
        full_name = JniLongName(*method_triple)
        filepath = path.join(source_dir, full_name) + ".cpp"
        if path.exists(filepath):
            Logger.warning("Overwrite file %s %s" % (filepath, method_triple))

        try:
            with open(filepath, "w", encoding="utf-8") as fp:
                # 字符串密文化开启时，生成的代码里是 d2c_str(N) 而不是字面量，
                # 需要表头。关闭时不加，保持与改动前逐字节一致。
                if d2c_strings.is_enabled():
                    fp.write('#include "D2CStringTable.h"\n')
                fp.write('#include "Dex2C.h"\n' + code)
        except Exception as e:
            print(f"{str(e)}\n")

    with open(
        path.join(source_dir, "compiled_methods.txt"), "w", encoding="utf-8"
    ) as fp:
        fp.write("\n".join(list(map("".join, compiled_methods.keys()))))


def archive_compiled_code(project_dir):
    outfile = make_temp_file("-dcc")
    outfile = make_archive(outfile, "zip", project_dir)
    return outfile


# ─────────────────────── 字节层 APK 后处理（DexPatcher） ───────────────────────
#
# 原来是「apkeditor 解包 → 改 smali → 回编」，实测 13.2 s/趟（解包 3.5 + 回编 9.7）。
# 其中 smali 往返占绝大多数，而真正改动的只有几十个方法的一个字段。
#
# 字节层做法（见 ../smali/dexpatcher，2026-12-23 起 DexPatcher 已并入 smali fork）：
#   apkeditor -dex 解包（0.5s，不反汇编）
#     → d2cbridge（DexPatcher：标 native + 建 loader 类 + 插 <clinit> 调用，2s）
#     → apkeditor 回编（0.8s）
# 合计约 3.3s —— 省掉 ~10s。
#
# 只在**能用**时用（见下 bytes_path_available）：本仓库的 d2cbridge 已编译好、
# 三个 jar 在 tools/ 里。

BRIDGE_CLASS_DIR = os.path.join(current_dir, "d2cbridge", "classes")


class LoaderConflict(Exception):
    """d2cbridge 退出码 3：loader 类已存在于 dex —— 不能回落，直接失败。"""


def bytes_path_available():
    """字节层后处理能不能用（三个 jar + 桥接 class 都在）。

    任何一样缺 -> 调用方回落原来的 smali 路径（不报错，只是慢）。
    """
    for p in (
        os.path.join(tools_dir, "dexpatcher.jar"),
        os.path.join(tools_dir, "kotlin-stdlib.jar"),
        os.path.join(tools_dir, "smali-dexlib2.jar"),
        os.path.join(BRIDGE_CLASS_DIR, "d2cbridge", "Main.class"),
    ):
        if not path.exists(p):
            Logger.warning(
                "字节层后处理不可用（缺 %s）→ 回落 apktool smali 路径" % p
            )
            return False
    return True


# ⚠️ 不要在这里用 auto_vm(apkfile) 做 loader 冲突检测 —— **实测 3.2s**
#（androguard 重新解析整个 APK）。那个检测交给 d2cbridge 里的
# `DexCallInjector.containsClass`（dexlib2 读同一份 dex 只要 93ms）；
# 它在同一轮里已经在读 dex，顺带判就零成本。
# 冲突时桥接器会返回非 0，rebuild_apk_bytes 抛异常 → dcc_main 回落 smali 路径，
# 而 smali 路径自己有「loader 已存在就报错退出」的守卫。


def rebuild_apk_bytes(apkfile, outapk, compiled_methods, custom_loader,
                      project_dir, disable_signing=False):
    """「apkeditor -dex 解包 → d2cbridge → 回编 → zipalign → 签名」一条龙。

    **不反汇编 smali**（`-dex` raw 模式，dex 原样放进 `<dir>/dex/*.dex`）。
    """
    import subprocess

    decompiled_dir = ApkEditor.decompile_raw(apkfile)
    try:
        # 1) 把 .so 放到 root/lib/<abi>/（与 smali 路径的 copy_compiled_libs 等价）
        compiled_libs = path.join(project_dir, "libs")
        root_libs = path.join(decompiled_dir, "root", "lib")
        if path.exists(compiled_libs):
            if not path.exists(root_libs):
                copytree(compiled_libs, root_libs)
            else:
                for abi in os.listdir(root_libs):
                    src = path.join(compiled_libs, abi)
                    if not path.exists(src):
                        continue
                    dst = path.join(root_libs, abi)
                    if not path.exists(dst):
                        os.makedirs(dst)
                    for f in os.listdir(src):
                        if f.endswith(".so"):
                            copy(path.join(src, f), path.join(dst, f))

        # 2) 写 compiled_methods.txt（桥接器读它）
        cmlist = make_temp_file("-compiled.txt")
        with open(cmlist, "w", encoding="utf-8") as fp:
            fp.write("\n".join(list(map("".join, compiled_methods.keys()))))

        # 3) LOCAL_MODULE -> so 名（bridge 用它当 loadLibrary 的字符串）
        module = None
        with open(path.join(project_dir, "jni", "Android.mk"), "r", encoding="utf-8") as fp:
            for line in fp:
                if line.startswith("LOCAL_MODULE"):
                    module = line.split(":=", 1)[1].strip()
                    break
        if not module:
            raise Exception("Invalid LOCAL_MODULE defined in project/jni/Android.mk")

        # 4) Application 类名（往它的 <clinit> 插 invoke-static）
        app_name = get_application_name_from_manifest(apkfile)
        app_desc = "L" + app_name.replace(".", "/") + ";" if app_name else ""

        # 5) 逐个 dex 跑桥接器
        dex_dir = path.join(decompiled_dir, "dex")
        cp = os.pathsep.join(
            [
                path.join(tools_dir, "dexpatcher.jar"),
                path.join(tools_dir, "kotlin-stdlib.jar"),
                path.join(tools_dir, "smali-dexlib2.jar"),
                BRIDGE_CLASS_DIR,
            ]
        )
        for name in sorted(os.listdir(dex_dir)):
            if not name.endswith(".dex"):
                continue
            dexfile = path.join(dex_dir, name)
            cmd = [
                "java", "-cp", cp, "d2cbridge.Main",
                "--in", dexfile, "--out", dexfile,
                "--compiled", cmlist,
                "--loader", custom_loader,
                "--module", module,
            ]
            if app_desc:
                cmd += ["--application", app_desc]
            Logger.info("  d2cbridge %s" % name)
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode == 3:
                # ⚠️ 退出码 3 = loader 类已存在于 dex 里（见 d2cbridge.Main）。
                # **不能回落** smali 路径：那条路径的「loader 已存在」守卫只在
                # `application_class_name == ""` 分支里，正常包不走 → 它会用
                # loader smali 覆盖同名 .smali，产出坏包。
                raise LoaderConflict(
                    (r.stderr or "").strip() or "loader 类已存在: %s" % custom_loader
                )
            if r.returncode != 0:
                raise Exception(
                    "d2cbridge 失败（%s）: %s" % (name, (r.stderr or r.stdout)[-1000:])
                )
            for line in (r.stdout or "").strip().splitlines():
                Logger.info("    " + line)

        # 6) 回编（-dex 模式：只是把 dex 放回去，不做 smali 汇编）
        unsigned_apk = ApkEditor.compile(decompiled_dir)
        zipalign(unsigned_apk, outapk)
        if not disable_signing:
            sign(outapk, outapk)
    finally:
        try:
            rmtree(decompiled_dir)
        except Exception:
            pass


def compile_dex(apkfile, filtercfg, obfus, dynamic_register, allow_global,
                obfuscate_strings=False):
    parsed_rules = []

    # 字符串池必须每次转译前清空 —— 否则连续转译（流水线里 --dex2c-stub
    # 会先跑一轮 stringenc 再转译两次）会串表，索引全部错位。
    d2c_strings.reset()
    d2c_strings.enable(obfuscate_strings)

    with open(filtercfg, "r", encoding="utf-8") as fp:
        for line in fp:
            rule = line.strip()
            if not rule or rule.startswith("#"):
                continue

            if rule == ".*" and not allow_global:
                Logger.error(
                    "Global catch-all rule (.*) detected\n" +
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n" +
                    "A global wildcard \033[33m(.*)\033[0m will likely break your build.\n" +
                    "Converting all classes to native code is highly unstable and not recommended because:\n\n" +
                    "  1. \033[1mIt hits Android internals:\033[0m Some system classes cannot be converted.\n" +
                    "  2. \033[1mRuntime crashes:\033[0m System-level logic may fail when wrapped in JNI.\n\n" +
                    "\033[1mSuggested Fix:\033[0m Targeted conversion is safer and more reliable. Example:\n" +
                    "  \033[32m- com/some/package/.*;.*\033[0m\n\n" +
                    "If you really need to process everything, bypass this check with:\n" +
                    "  \033[33m--allow-global\033[0m\n" +
                    "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                )
                return {}, {}, []

            parsed_rules.append(rule)

    dex_files = auto_vm(apkfile)
    dex_analysis = analysis.Analysis()

    X_native_method_prototype = {}
    X_compiled_method_code = {}
    X_errors = []

    # ── 过滤 androguard 解析不了的 dex（2026-11-06）─────────────────
    # 实测：囧次元包里有一个 classes14.dex，magic 是 `dex\n038`
    # （140 字节、method=0、空 dex），而 vendored androguard 只认
    # 035/036/037（其 dvm.py 里写着 `# TODO there is DEX 38 already`）。
    # 新格式的 class_defs 解析出来是 None，于是
    #     dex_analysis.add(dex) → vm.get_classes() → AttributeError
    # 整个构建失败，而这个 dex 一个方法都没有 —— 没必要为它崩。
    #
    # ⚠️ 为什么必须先过滤而不能只 try 包住 add()：
    #   dex_analysis 是全局类索引（第 2 轮 MethodFilter/Dex2C 解析跨 dex
    #   引用要用它），坏 dex 不能进索引 —— 进了会让后续引用解析拿到脏数据。
    #
    # 判据用「get_classes() 能否调通」而不是硬编码 magic 版本：
    #   将来 androguard 支持 039/040 时自动放宽，不用再改这里。
    _usable = []
    for dex in dex_files:
        try:
            dex.get_classes()
        except Exception as e:          # noqa: BLE001
            print('[WARN    ] dcc: 跳过无法解析的 dex（%s）: %s'
                  % (type(e).__name__, e))
            continue
        _usable.append(dex)
    if len(_usable) != len(dex_files):
        print('[WARN    ] dcc: 共 %d 个 dex，跳过 %d 个无法解析的，实际处理 %d 个'
              % (len(dex_files), len(dex_files) - len(_usable), len(_usable)))
    dex_files = _usable

    # ── 按需分析：只给将被抽取的方法建 MethodAnalysis（2026-12）─────────
    #
    # 曾经直接 dex_analysis.add(dex)，它无条件给【每个方法】构造
    # MethodAnalysis（解析基本块 + 异常表 + 可抛出指令扫描）。实测样本
    # （32535 个方法）：18.9 s，而实际只抽 97 个方法 → 浪费 99.7%。
    # 按需建则 ClassAnalysis 几乎零成本、MethodAnalysis 约 0.1 ms/个，
    # 合起来 0.01 s。
    #
    # 为什么必须先筛后建（顺序不能反）：
    #   · MethodFilter 只用 vm（get_methods/get_classes/注解），不碰 analysis
    #     → 可以先跑；
    #   · 但 Dex2C.get_source_method 里 vm x.get_method(m) 要求 analysis.methods
    #     里已有该方法 → 必须先知道哪些方法要抽，再建。
    #
    # ClassAnalysis 仍对全部类建：MethodFilter 的注解扫描、以及跨 dex 类型
    # 解析会用到 classes 索引。它只包一层对象，实测成本约 0s。
    _filters = {}           # dex index -> MethodFilter（构造一次，两轮复用）
    for _i, dex in enumerate(dex_files):
        for current_class in dex.get_classes():
            dex_analysis.classes[current_class.get_name()] = analysis.ClassAnalysis(
                current_class
            )
        # ⚠️ 必须先 reload()：DalvikVMFormat 刚构造时 EncodedMethod.class_name
        #    全是 None，要靠 reload() 从 CM 里取回类名/方法名/原型。
        #    原先这一步是 analysis.add() 的【隐藏副作用】触发的
        #    （MethodAnalysis.__init__ → method.get_code() → reload）。
        #    跳过整包 add 后它不再发生，MethodFilter 会在 "".join(None) 崩掉。
        #    reload 只读 constant pool 不建基本块，成本可忽略。
        for _m in dex.get_methods():
            _m.reload()
        _f = MethodFilter(parsed_rules, dex)
        _filters[_i] = _f
        for m in dex.get_methods():
            # ⚠️ 顺序不能反：先 should_compile 再算 JniLongName。
            # dex.get_methods() 里有些方法没绑定类（class_name 为 None，
            # 实测 fixture 里有 32 个），JniShortName 会 assert 其以 'L' 开头
            # → TypeError。原代码靠 should_compile 先返回 False 短路掉它们。
            if not _f.should_compile(m):
                continue
            if len(JniLongName(*get_method_triple(m))) > 220:
                continue
            dex_analysis.methods[m] = analysis.MethodAnalysis(dex, m)

    for _i, dex in enumerate(dex_files):
        method_filter = _filters[_i]

        compiler = Dex2C(dex, dex_analysis, obfus, dynamic_register)

        native_method_prototype = {}
        compiled_method_code = {}

        for m in dex.get_methods():
            method_triple = get_method_triple(m)

            jni_longname = JniLongName(*method_triple)
            full_name = "".join(method_triple)

            if len(jni_longname) > 220:
                Logger.debug("Name to long %s(> 220) %s" % (jni_longname, full_name))
                continue

            if method_filter.should_compile(m):
                Logger.debug("compiling %s" % (full_name))
                try:
                    code = compiler.get_source_method(m)
                except Exception as e:
                    # 每条失败只记一次。曾经写成 `errors.append(...)` 之后
                    # `X_errors.extend(errors)`，而 errors 是循环外的累积列表 ——
                    # 第 n 次失败会把前面 n-1 条再整体并进来一遍，n 个失败
                    # 产出 n(n+1)/2 条错误（3 个失败 → 6 条）。错误报告是排障的
                    # 第一手材料，不该平方级失真。
                    Logger.warning(
                        "compile method failed:%s (%s)" % (full_name, str(e)),
                        exc_info=True,
                    )
                    X_errors.append("%s:%s" % (full_name, str(e)))
                    continue

                if code[0]:
                    compiled_method_code[method_triple] = code[0]
                    native_method_prototype[jni_longname] = code[1]
                    X_native_method_prototype.update(native_method_prototype)
                    X_compiled_method_code.update(compiled_method_code)

    return X_compiled_method_code, X_native_method_prototype, X_errors


def is_apk(name):
    return name.endswith(".apk")


# n
def get_heap_size():
    return


# n
def get_application_name_from_manifest(apk_file):
    a = apk.APK(apk_file)
    manifest_data = a.get_android_manifest_xml()
    application_element = manifest_data.find("application")
    application_name = application_element.get(
        "{http://schemas.android.com/apk/res/android}name", ""
    )
    # If application_name is not a full qualified name but a relative name (.SketchApplication)
    if application_name.startswith("."):
        application_name = a.package + application_name
    return application_name


# n
def get_smali_folders(decompiled_dir):
    folders = os.listdir(path.join(decompiled_dir, "smali"))
    folders = [
        folder
        for folder in folders
        if path.isdir(path.join(path.join(decompiled_dir, "smali"), folder)) and folder.startswith("classes")
    ]
    return folders


# n
def get_application_class_file(decompiled_dir, smali_folders, application_name):
    if not application_name == "":
        fileName = application_name.replace(".", os.sep) + ".smali"

        for smali_folder in smali_folders:
            filePath = path.join(path.join(decompiled_dir, "smali"), smali_folder, fileName)

            if path.exists(filePath):
                return filePath

    return ""
# n
def adjust_application_mk(apkfile, project_dir):
    Logger.info("Adjusting Application.mk file using available abis from apk")

    supported_abis = {"armeabi-v7a", "arm64-v8a", "x86_64", "x86"}
    depreacated_abis = {"armeabi"}
    available_abis = set()

    if is_apk(apkfile):
        zip_file = zipfile.ZipFile(io.BytesIO(bytearray(read(apkfile))), mode="r")

        for file_name in zip_file.namelist():
            if file_name.startswith("lib/"):
                abi_name = file_name.split("/")[1].strip()

                if len(file_name.split("/")) <= 2:
                    continue

                if abi_name in supported_abis:
                    available_abis.add(abi_name)
                elif abi_name in depreacated_abis:
                    Logger.warning(
                        "ABI 'armeabi' is depreacated, using 'armeabi-v7a' instead"
                    )
                    available_abis.add("armeabi-v7a")
                else:
                    raise Exception(
                        f"ABI '{abi_name}' is unsupported, please remove it from apk or use flag --force-keep-libs and try again"
                    )

        if len(available_abis) == 0:
            Logger.info(
                "No lib abis found in apk, using the ones defined in Application.mk file"
            )
            return

        application_mk_path = path.join(project_dir, "jni", "Application.mk")
        temp_application_mk_path = make_temp_file("-application.mk")

        with open(application_mk_path, "r", encoding="utf-8") as application_mk_file:
            with open(temp_application_mk_path, "w", encoding="utf-8") as temp_application_mk_file:
                for line in application_mk_file:
                    if line.startswith("APP_ABI"):
                        line = "APP_ABI := " + " ".join(available_abis) + "\n"
                    temp_application_mk_file.write(line)

        os.remove(application_mk_path)
        copy(temp_application_mk_path, application_mk_path)
    else:
        raise Exception(f"{apkfile} is not an apk file")


def write_dummy_dynamic_register(project_dir):
    source_dir = os.path.join(project_dir, "jni", "nc")
    if not os.path.exists(source_dir):
        os.makedirs(source_dir)
    filepath = os.path.join(source_dir, "DynamicRegister.cpp")
    with open(filepath, "w", encoding="utf-8") as fp:
        fp.write(
            '#include "DynamicRegister.h"\n\nconst char *dynamic_register_compile_methods(JNIEnv *env) { return nullptr; }'
        )


def write_dynamic_register(project_dir, compiled_methods, method_prototypes):
    source_dir = os.path.join(project_dir, "jni", "nc")
    if not os.path.exists(source_dir):
        os.makedirs(source_dir)
    export_list = {}
    # Make export list
    for method_triple in sorted(compiled_methods.keys()):
        full_name = JniLongName(*method_triple)
        if full_name not in method_prototypes:
            raise Exception("Method %s prototype info could not be found" % full_name)
        class_path = method_triple[0][1:-1].replace(".", "/")
        method_name = method_triple[1]
        method_signature = method_triple[2]
        method_native_name = full_name
        method_native_prototype = method_prototypes[full_name]
        if class_path not in export_list:
            export_list[class_path] = []  # methods

        export_list[class_path].append(
            (method_name, method_signature, method_native_name, method_native_prototype)
        )
    if len(export_list) == 0:
        Logger.info("No export methods")
        return

    # 字符串密文化：FindClass 的类名、注册表里的方法名/签名、错误串
    # 都是明文常量，strings 一下就能拿到完整抽取名单 —— 与 D2C_RESOLVE_*
    # 是同一类泄漏，必须一起处理，否则只藏一半等于没藏。
    obf = d2c_strings.is_enabled()

    def ref(literal):
        if not obf:
            return '"%s"' % literal
        return "d2c_str(%d)" % d2c_strings.intern(literal)

    # Generate extern block and export block
    extern_block = []
    export_block = ["\njclass clazz;\n"]
    if obf:
        export_block_template = (
            'clazz = env->FindClass(%s);\n'
            'if (clazz == nullptr)\n    return d2c_err(%d);\n'
        )
    else:
        export_block_template = (
            'clazz = env->FindClass("%s");\n'
            'if (clazz == nullptr)\n    return "Class not found: %s";\n'
        )
    export_block_template += "const JNINativeMethod export_method_%d[] = {\n%s\n};\n"
    export_block_template += "env->RegisterNatives(clazz, export_method_%d, %d);\n"
    export_block_template += "env->DeleteLocalRef(clazz);\n"
    for index, class_path in enumerate(sorted(export_list.keys())):
        methods = export_list[class_path]
        # ⚠️ 必须是 extern "C"，不是裸 extern。
        #
        # 函数的【定义】带 D2C_METHOD_SECTION，而该宏展开为
        #   extern "C" __attribute__((section(".ncc")))
        # 即 C 链接。声明若写裸 `extern xx(...)`，在 C++ 里是 C++ 链接
        # → 两边符号名不同 → 链接期 undefined symbol。
        #
        # 这个 bug 是加 .ncc 段时引入的：加段属性之前函数定义没有
        # extern "C"，两边都是 C++ 链接，恰好对得上。
        # 本地 Termux 的 NDK r29 恰好在别的路径上没暴露（静态注册模式
        # 不生成这张表），云端 r30 编动态注册变体时立刻炸出来。
        extern_block.append(
            "\n".join(['extern "C" %s;' % method[3] for method in methods])
        )

        export_methods = ",\n".join(
            [
                "{%s, %s, (void *)%s}" % (ref(method[0]), ref(method[1]), method[2])
                for method in methods
            ]
        )
        if obf:
            export_block.append(
                export_block_template
                % (ref(class_path), d2c_strings.intern(class_path),
                   index, export_methods, index, len(methods))
            )
        else:
            export_block.append(
                export_block_template
                % (class_path, class_path, index, export_methods, index, len(methods))
            )
    export_block.append("return nullptr;\n")
    # Write DynamicRegister.cpp
    filepath = os.path.join(source_dir, "DynamicRegister.cpp")
    with open(filepath, "w", encoding="utf-8") as fp:
        fp.write('#include "DynamicRegister.h"\n')
        if obf:
            fp.write('#include "D2CStringTable.h"\n')
        fp.write("\n")
        fp.write("\n".join(extern_block))
        fp.write("\n\nconst char *dynamic_register_compile_methods(JNIEnv *env) {")
        fp.write("\n".join(export_block))
        fp.write("}")


# n
def dcc_main(
    apkfile,
    obfus,
    filtercfg,
    custom_loader,
    outapk,
    project_dir,
    do_compile=True,
    source_archive="project-source.zip",
    dynamic_register=False,
    disable_signing=False,
    allow_global=False,
    enable_ollvm=False,
    ollvm_flags="",
    obfuscate_strings=False,
    precompiled=None,
):
    if not path.exists(apkfile):
        Logger.error("Input apk file %s does not exist", apkfile)
        return

    if custom_loader.rfind(".") == -1:
        Logger.error(
            "\n[ERROR] Custom Loader must have at least one package, such as \033[31mDemo.%s\033[0m\n",
            custom_loader,
        )
        return

    # If OLLVM is enabled, add ollvm CFLAGS
    if enable_ollvm:
        Logger.warning("You've enabled ollvm flag, make sure your NDK supports it!")
        ollvm_cppflags = f"LOCAL_CPPFLAGS := {ollvm_flags}\n"

        android_mk_path = path.join(project_dir, "jni", "Android.mk")
        with open(android_mk_path, "r+", encoding="utf-8") as file:
            lines = file.readlines()
            for index, line in enumerate(lines):
                if "LOCAL_LDLIBS    := -llog" in line:
                    lines.insert(index + 1, ollvm_cppflags)
                    break
            file.seek(0)
            file.writelines(lines)

    # Modify the dex2c file to use the custom loader path for integrity check
    dex2c_cpp_path = path.join(project_dir, "jni", "nc", "Dex2C.cpp")
    with open(dex2c_cpp_path, "r", encoding="utf-8") as file:
        dex2c_file_data = file.read()

    dex2c_file_data = dex2c_file_data.replace(
        'env->FindClass("amimo/dcc/DccApplication");',
        'env->FindClass("' + custom_loader.replace(".", "/") + '");',
    )
    dex2c_file_data = dex2c_file_data.replace(
        "Java_amimo_dcc_DccApplication", "Java_" + custom_loader.replace(".", "_")
    )

    with open(dex2c_cpp_path, "w", encoding="utf-8") as file:
        file.write(dex2c_file_data)

    if not IGNORE_APP_LIB_ABIS:
        adjust_application_mk(apkfile, project_dir)

    # Convert dex to cpp
    #
    # precompiled: 复用已转译的结果（三元组 compiled, protos, errors）。
    # 只给计时工具/测试用 —— 让它们能单独测量"转译"这一段，
    # 再让 dcc_main 走完整流程而不重复转译。
    # ⚠️ 传了 precompiled 时调用方必须自己先跑过 compile_dex 并
    #    调 strings.reset()/enable() —— 否则字符串池状态不对。
    if precompiled is not None:
        compiled_methods, method_prototypes, errors = precompiled
    else:
        compiled_methods, method_prototypes, errors = compile_dex(
            apkfile, filtercfg, obfus, dynamic_register, allow_global,
            obfuscate_strings=obfuscate_strings,
        )

    if errors:
        Logger.warning("================================")
        Logger.warning("\n".join(errors))
        Logger.warning("================================")

    if len(compiled_methods) == 0:
        Logger.info("No methods compiled! Check your filter file.")
        return

    write_compiled_methods(project_dir, compiled_methods)

    # DynamicRegister.cpp must be generated in BOTH modes: Dex2C.cpp's
    # JNI_OnLoad unconditionally calls dynamic_register_compile_methods(),
    # so any consumer that links jni/nc needs the definition to exist —
    # the real register table with --dynamic-register, the dummy stub
    # without it. Generating it only under do_compile shipped --no-build
    # project archives that fail to link (undefined symbol).
    if dynamic_register:
        write_dynamic_register(project_dir, compiled_methods, method_prototypes)
    else:
        write_dummy_dynamic_register(project_dir)

    # 基础设施字符串密文化：落成密文表。
    #
    # ⚠️ 必须在 write_dynamic_register **之后** —— 那个函数也会往池里
    # intern 字符串（FindClass 的类名、注册表的方法名/签名）。早先放在
    # 它前面，生成的表只有 116 条而 DynamicRegister.cpp 里用到了索引 133
    # → 越界读 d2c_off[]，真机崩溃。
    if obfuscate_strings:
        write_string_table(project_dir)

    if not do_compile:
        # --no-build = transpile + archive, nothing else. Return before the
        # full APK path: it would re-pack an APK whose methods are stubbed
        # native while the .so was never built (a broken artifact nobody
        # asked for), and call zipalign which may be absent.
        src_zip = archive_compiled_code(project_dir)
        move(src_zip, source_archive)
        return

    build_project(project_dir)

    if is_apk(apkfile) and outapk:
        # ── 字节层后处理（DexPatcher）：不解 smali，快 ~10s ──
        # 条件是 d2cbridge + 三个 jar 都在（bytes_path_available）。
        # 缺一样就回落下面的 apktool smali 路径。
        # ⚠️ 这里**不**先做 loader 冲突检测（用 auto_vm 解析整个 APK 要 3.2s）。
        # 交给 d2cbridge 的 containsClass（dexlib2，93ms）—— 冲突时它会返回非 0，
        # rebuild_apk_bytes 抛异常 → 下面的 smali 路径接管并报「loader 已存在」。
        if bytes_path_available():
            try:
                Logger.info("走字节层后处理（DexPatcher，不反汇编 smali）")
                rebuild_apk_bytes(
                    apkfile, outapk, compiled_methods, custom_loader,
                    project_dir, disable_signing=disable_signing,
                )
                return
            except LoaderConflict as e:
                # ⚠️ 不能回落：smali 路径那段「loader 已存在就报错」的守卫只在
                # `application_class_name == ""` 分支里，正常包不走 → 回落会
                # 拿 loader smali 覆盖同名 .smali，产出坏包。所以直接失败。
                Logger.error(
                    "Custom Loader %s 已存在于 dex：%s" % (custom_loader, e),
                    exc_info=False,
                )
                return
            except Exception as e:
                Logger.warning(
                    "字节层后处理失败，回落 apktool smali 路径：%s: %s"
                    % (type(e).__name__, e)
                )
        decompiled_dir = ApkEditor.decompile(apkfile)
        native_compiled_dexes(decompiled_dir, compiled_methods)
        copy_compiled_libs(project_dir, decompiled_dir)

        # n
        smali_folders = get_smali_folders(decompiled_dir)
        android_mk_file_path = path.join(project_dir, "jni", "Android.mk")
        loader_file_path = "loader/DccApplication.smali"
        temp_loader = make_temp_file("-Loader.smali")

        local_module_value = None
        with open(android_mk_file_path, "r", encoding="utf-8") as android_mk_file:
            for line in android_mk_file:
                if line.startswith("LOCAL_MODULE"):
                    _, local_module_value = line.split(":=", 1)
                    local_module_value = local_module_value.strip()
                    break

        if local_module_value:
            pattern = r'const-string v0, "[\w\W]+"'
            replacement = 'const-string v0, "' + local_module_value + '"'
        else:
            raise Exception("Invalid LOCAL_MODULE defined in project/jni/Android.mk")

        with open(loader_file_path, "r", encoding="utf-8") as file:
            filedata = file.read()

        filedata = re.sub(pattern, replacement, filedata)
        filedata = filedata.replace(
            "Lamimo/dcc/DccApplication;", "L" + custom_loader.replace(".", "/") + ";"
        )

        with open(temp_loader, "w", encoding="utf-8") as file:
            file.write(filedata)

        apk_file_path = apkfile
        application_class_name = get_application_name_from_manifest(apk_file_path)
        file_path = get_application_class_file(
            decompiled_dir, smali_folders, application_class_name
        )

        if application_class_name == "" or file_path == "":
            for smali_folder in smali_folders:
                loader = path.join(
                    decompiled_dir,
                    smali_folder,
                    custom_loader.replace(".", os.sep) + ".smali",
                )
                if path.isfile(loader):
                    Logger.error(
                        f" Please, edit the Custom Loader: \033[31m{custom_loader}\033[0m already exists.\n"
                    )
                    return
            try:
                Logger.info(
                    "\nApplication class not found in the AndroidManifest.xml or doesn't exist in dex, adding \033[32m"
                    + custom_loader
                    + "\033[0m\n"
                )

                check_call(
                    [
                        "java",
                        "-jar",
                        MANIFEST_EDITOR,
                        path.join(decompiled_dir, "AndroidManifest.xml.bin"),
                        custom_loader,
                    ],
                    stderr=STDOUT,
                )
            except Exception as e:
                Logger.error(f"Error: {e}", exc_info=True)
        else:
            Logger.info(
                "\nApplication class from AndroidManifest.xml, \033[32m"
                + application_class_name
                + "\033[0m\n"
            )

            check_call(
                [
                    "java",
                    "-jar",
                    MANIFEST_EDITOR,
                    path.join(decompiled_dir, "AndroidManifest.xml.bin"),
                    application_class_name,
                ],
                stderr=STDOUT,
            )

            line_to_insert = (
                "    invoke-static {}, L"
                + custom_loader.replace(".", "/")
                + ";->init()V\n"
            )

            code_block_to_append = f"""
                .method static final constructor <clinit>()V
                    .registers 0

                {line_to_insert}

                    return-void
                .end method
                """

            with open(file_path, "r", encoding="utf-8") as file:
                content = file.readlines()

            index = next(
                (i for i, line in enumerate(content) if "<clinit>" in line), None
            )

            if index is not None:
                locals_index = next(
                    (
                        i
                        for i, line in enumerate(content[index:])
                        if ".locals" in line or ".registers" in line
                    ),
                    None,
                )
                if locals_index is not None:
                    loc = re.compile(
                        "(    (?:\\.locals|\\.registers) )(\\d+)\n"
                    ).search(content[index + locals_index])
                    if loc.group(2) == "0":
                        content[index + locals_index] = loc.group(1) + "1" + "\n"
                    content.insert(index + locals_index + 1, line_to_insert)
                else:
                    Logger.error("Couldn't read <clinit> method in Application class")
            else:
                content.append(code_block_to_append)

            with open(file_path, "w", encoding="utf-8") as file:
                file.writelines(content)

        if custom_loader.rfind(".") > -1:
            loaderDir = path.join(
                path.join(decompiled_dir, "smali"),
                smali_folders[-1],
                custom_loader[0 : custom_loader.rfind(".")].replace(".", os.sep),
            )
            if not path.isdir(loaderDir):
                os.makedirs(loaderDir)
        copy(
            temp_loader,
            path.join(
                path.join(decompiled_dir, "smali"),
                smali_folders[-1],
                custom_loader.replace(".", os.sep) + ".smali",
            ),
        )
        unsigned_apk = ApkEditor.compile(decompiled_dir)
        zipalign(unsigned_apk, outapk)
        if not disable_signing:
            sign(outapk, outapk)


sys.setrecursionlimit(5000)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("-i", "--input", help="Input apk file path", required=True)
    parser.add_argument("-o", "--out", help="Output apk file path", required=True)
    parser.add_argument(
        "-p",
        "--obfuscate",
        action="store_true",
        default=False,
        help="Obfuscate string constants.",
    )
    parser.add_argument(
        "-d",
        "--dynamic-register",
        action="store_true",
        default=False,
        help="Export native methods using RegisterNatives.",
    )
    parser.add_argument(
        "--filter", default="filter.txt", help="Method filters configuration file."
    )
    parser.add_argument(
        "--custom-loader",
        default="amimo.dcc.DccApplication",
        help="Loader class, default: amimo.dcc.DccApplication",
    )
    parser.add_argument(
        "--skip-synthetic",
        action="store_true",
        default=False,
        help="Skip synthetic methods in all classes.",
    )
    parser.add_argument(
        "--no-build",
        action="store_true",
        default=False,
        help="Do not build the compiled code",
    )
    parser.add_argument(
        "--force-keep-libs",
        action="store_true",
        default=False,
        help="Forcefully keep the lib abis defined in Application.mk, regardless of the abis already available in the apk",
    )
    parser.add_argument("--source-dir", help="The compiled cpp code output directory.")
    parser.add_argument(
        "--project-archive",
        default="project-source.zip",
        help="Converted cpp code, compressed as zip output file.",
    )
    parser.add_argument(
        "--disable-signing",
        action="store_true",
        default=False,
        help="Disable APK signing.",
    )
    parser.add_argument(
        "--string-table",
        action="store_true",
        default=False,
        help="Obfuscate class/method/signature literals in generated code "
             "(集中密文表；不影响 --obfuscate 的业务字符串常量)",
    )
    parser.add_argument(
        "--allow-global",
        action="store_true",
        help="Allow global filter rules like '.*' (not recommended)",
    )

    args = vars(parser.parse_args())
    input_apk = args["input"]
    out_apk = args["out"]
    obfus = args["obfuscate"]
    filtercfg = args["filter"]
    custom_loader = args["custom_loader"]
    SKIP_SYNTHETIC_METHODS = args["skip_synthetic"]
    IGNORE_APP_LIB_ABIS = args["force_keep_libs"]
    do_compile = not args["no_build"]
    source_archive = args["project_archive"]
    dynamic_register = args["dynamic_register"]
    disable_signing = args["disable_signing"]
    allow_global = args["allow_global"]
    obfuscate_strings = args["string_table"]
    enable_ollvm = False
    ollvm_flags = ""

    if args["source_dir"]:
        project_dir = args["source_dir"]
    else:
        project_dir = None

    dcc_cfg = {}
    with open("dcc.cfg", encoding="utf-8") as fp:
        dcc_cfg = json.load(fp)

    ndk_dir = normalize_path(dcc_cfg["ndk_dir"]) if "ndk_dir" in dcc_cfg else ""
    if ndk_dir and path.exists(ndk_dir):
        if is_windows():
            NDKBUILD = path.join(ndk_dir, "ndk-build.cmd")
        else:
            NDKBUILD = path.join(ndk_dir, "ndk-build")
        NDKBUILD = os.path.normpath(NDKBUILD)

        if not path.exists(NDKBUILD):
            raise Exception("Invalid ndk_dir path, file not found at " + NDKBUILD)

    if "apkeditor" in dcc_cfg:
        cfg_apkeditor = normalize_path(dcc_cfg["apkeditor"])
        if path.exists(cfg_apkeditor):
            APKEDITOR = cfg_apkeditor

    if "ollvm" in dcc_cfg and dcc_cfg["ollvm"]["enable"]:
        enable_ollvm = True
        ollvm_flags = dcc_cfg["ollvm"]["flags"]

    show_logging(level=INFO)

    if is_windows():
        Logger.info("Running on Windows")
    elif is_termux():
        Logger.info("Running on Termux (android)")
    else:
        Logger.info("Running on Linux")

    # n
    # Must be invoked first before invoking any other method
    create_tmp_directory()

    if project_dir:
        if not path.exists(project_dir):
            copytree("project", project_dir)
    else:
        project_dir = make_temp_dir("dcc-project-")
        rmtree(project_dir)
        copytree("project", project_dir)

    try:
        dcc_main(
            input_apk,
            obfus,
            filtercfg,
            custom_loader,
            out_apk,
            project_dir,
            do_compile,
            source_archive,
            dynamic_register,
            disable_signing,
            allow_global,
            enable_ollvm,
            ollvm_flags,
            obfuscate_strings,
        )
    except Exception as e:
        Logger.error("Compile %s failed!" % input_apk, exc_info=True)
        print(f"{str(e)}")
    finally:
        clean_tmp_directory()
