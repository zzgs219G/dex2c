# Dex2C

把 APK 里的 Java/Kotlin 方法编译成 C++，方法本体改标 `native`，
运行时由 `libstub.so` 执行。目的是让关键代码离开 Dalvik 字节码，
挡住 `jadx`/`baksmali` 这类静态反编译。

**不是壳、不是加密器** —— 是「方法抽取 + JNI 化」。产物是正常的 APK，
只是指定方法的实现体不在了。

血缘：`amimo/dcc`（2019）→ `codehasan/dex2c`（上游）→ 本 fork。
引擎四个核心文件与 `Kirlif/d2c` 逐字节一致 —— 所以「改引擎」实际是在改
2019 年的代码。

---

## 文档导航

| 你要做什么 | 读哪份 |
|---|---|
| **第一次接触**（这仓库干什么、代码怎么组织） | [`docs/项目导览.md`](docs/项目导览.md) |
| **改代码**（优先级、什么该做什么不该做） | [`docs/维护路线图.md`](docs/维护路线图.md) |
| **遇到报错**（现象 → 根因 → 修法） | [`docs/报错速查.md`](docs/报错速查.md) |
| **改完怎么验证** | [`tests/README.md`](tests/README.md) |
| **查某个决定为什么这么做** | [`docs/变更历史.md`](docs/变更历史.md)（grep，别通读） |
| **发版**（打 tag、CI、换分发包） | [`docs/维护路线图.md`](docs/维护路线图.md) §发布纪律 |
| **体积/分发包相关** | [`docs/dex2c分发包与体积.md`](docs/dex2c分发包与体积.md) |
| **构造函数为什么不能抽** | [`docs/d2c对比与构造函数闪退分析.md`](docs/d2c对比与构造函数闪退分析.md) |

---

## 快速开始

### 环境要求

- Python 3.8+
- Android NDK（`dcc.cfg` 的 `ndk_dir`，或放进 `PATH`）
- JDK（运行 `apkeditor.jar` / `apksigner.jar`）

```bash
pip install -r requirements.txt
```

### 完整模式：出一个可安装的 APK

```bash
python3 dcc.py -i input.apk -o output.apk -f filter.txt
```

`filter.txt` 每行一条规则，`#` 开头和空行被忽略：

```bash
# 抽整个包
Lcom/example/util/.*

# 抽某个类的所有方法
Lcom/example/Utils;.*

# 精确匹配一个方法（注意：无 '->'）
=Lcom/example/MainActivity;onCreate(Landroid/os/Bundle;)V

# 排除（! 优先于抽取）
!Lcom/example/Utils;debug

# 全局规则（. *）必须显式 --allow-global，且不推荐
```

⚠️ **方法全名格式是 `L类名;方法名(签名)`，没有 `->`** —— 这是最容易写错的地方。

### 只出工程包（流水线用）

```bash
python3 dcc.py -i input.apk -o /dev/null \
  --project-archive project.zip \
  --no-build --disable-signing --allow-global \
  --dynamic-register \
  --filter filter.txt
```

产物是 `jni/nc/*.cpp` + `compiled_methods.txt` + `DynamicRegister.cpp`，
由消费方自己接 NDK / 加固 / 重打包。`artifact-pipeline` 用的就是这个模式。

---

## 常用选项

| 选项 | 作用 |
|---|---|
| `-i, --input` | 输入 APK |
| `-o, --out` | 输出 APK（`--no-build` 下不落地产物） |
| `-f, --filter` | 过滤规则文件 |
| `--obfuscate` | 藏**业务字符串常量**（`NewStringUTF("...")` 走 `AY_OBFUSCATE`） |
| `--string-table` | 藏**基础设施字符串**（类名/方法名/签名走集中密文表） |
| `--dynamic-register` | 用 `RegisterNatives` 导出（方法名不进 `.dynsym`） |
| `--no-build` | 只转译 + 归档，不编 so |
| `--project-archive` | 工程包输出路径 |
| `--allow-global` | 允许 `.*` 全局规则（不推荐） |
| `--skip-synthetic` | 跳过 synthetic 方法 |
| `--force-keep-libs` | 强制用 `Application.mk` 的 ABI，忽略 APK 里已有的 |

两个 `obfuscate` 的区别：

| 选项 | 藏什么 | 机制 |
|---|---|---|
| `--obfuscate` | App 自己的文案字符串 | `AY_OBFUSCATE`，每调用点一份 |
| `--string-table` | 抽取名单（哪些类被加固了） | 集中密文表 + 共享解密 |

---

## 验证

```bash
python3 tests/run.py          # 49 条，零第三方依赖
python3 tests/run.py -v       # 逐条
```

改引擎后的流程：

```bash
python3 tests/run.py                   # 1. 看红在哪
python3 tests/run.py --update-golden   # 2. 若变化是预期的，重建基线
git diff tests/golden/                 # 3. ★ 逐条 review —— 不能省
```

第 3 步是整个流程唯一能区分「修复」和「改坏了」的环节。

**测试的边界**：golden 只证明"生成的 C++ 源码没变"，不证明"真机跑对"。
JNI 运行期行为、ndk-build、重打包产物只能真机验证。

---

## 三条硬约束

1. **构造函数不能抽。** 引擎对 `<init>` 发 `CallVoidMethodA`，JNI 规范禁止。
   `MethodFilter.should_compile` 的守卫是唯一防线，删了必崩。
2. **不升级 androguard 到 4.x。** vendored 3.3.5 带 amimo 异常分析补丁；
   4.x 删了 `show_logging`，`dcc.py` 直接 ImportError。
3. **`d2c_str` 不能共用单块缓冲。** 一行里有多个调用会互相覆盖 →
   `FindClass` 收到垃圾类名 → 启动白屏。

---

## 发布

**只走 CI**（`.github/workflows/release.yml`，tag 触发）：

```bash
git commit && git tag v1.0.5 && git push origin main --tags
```

CI 自动：冒烟测试 → 回归测试 → 打包 → 逐项校验 zip → 创建 Release。

`make-zip.sh` 是**本地测试工具**，产物不能当发布物。

消费方换包后必须删 `artifact-pipeline/tools/Dex2C/`（`ensure_dex2c` 幂等，
旧解压产物在会静默用旧引擎）。

---

## 目录结构

```
dcc.py                  入口 + 全流程编排（1344 行，61 次提交都在这）
dcc.cfg                 配置：NDK / apkeditor / 签名 / OLLVM
dex2c/                  转译引擎（继承自 amimo/dcc 2019）
project/jni/nc/         JNI 运行期（缓存表、解析、RegisterNatives）
androguard/             vendored 3.3.5，⚠️ 别升级
tools/                  apkeditor / apksigner / zipalign
loader/                 加载器 smali 模板
tests/                  49 条回归测试
docs/                   项目导览 / 变更历史 / 报错速查 / 维护路线图
```

详见 [`docs/项目导览.md`](docs/项目导览.md)。

---

## 已知限制

- **构造函数不能抽**（见硬约束 1）
- **全量转译（`L.*;.*`）不安全** —— 混淆过的大方法会生成坏 C，报
  `undeclared identifier`
- **`invoke-custom` / `invoke-polymorphic` 不支持** —— vendored androguard
  的 opcode 表是 2019 年的，这几个编号被 `*-volatile` 占了，会静默解析错误
- **`--dynamic-register` 会阻止 VMP** —— 注册表取函数地址，Amice 判为
  non-call address use 而跳过。要 VMP 需配 `--dex2c-static-register`
- 真机验证只做过 `arm64-v8a` / Android 17

---

## License

Apache-2.0（继承上游）。详见 [LICENSE](LICENSE)。

## Acknowledgments

- [`amimo/dcc`](https://github.com/amimo/dcc) — 原始设计（2019）
- [`codehasan/dex2c`](https://github.com/codehasan/dex2c) — 上游
- [`Kirlif/d2c`](https://github.com/Kirlif/d2c) — 同宗分支，对比见 `docs/`
- APKEditor / apksigner / androguard
