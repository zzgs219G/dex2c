# 回归测试

```bash
python3 tests/run.py          # 全部
python3 tests/run.py -v       # 逐条
```

零第三方依赖（stdlib `unittest`），CI 与 Termux 直接可跑。

## 为什么需要这套东西

历史上的四次事故，根因都是同一个：

| 提交 | 事故 |
|---|---|
| `7769117` | 修 invoke-super 打坏另一个 case → 白屏 |
| `5ecda8d` | invoke-super 无限递归 → StackOverflowError |
| `1bf55f3` | 构造函数抽取 → 启动即崩 |
| `e7f33e3` | `--no-build` 缺 DynamicRegister.cpp → 链接失败 |

改一处、验一处、别的路径靠人肉记得。CI 之前只有 `compileall` + `--help`，
证明不了任何转译行为。

## 设计要点

### 转译是确定性的

实测 `PYTHONHASHSEED` 取 10 个不同值，同一输入输出 sha256 完全一致。
所以 golden 可以逐字节钉死，**不需要 diff 归一化**。

`test_same_input_same_output` 锁住这个前提。哪天引擎里混进一个
`for x in some_set:` 导致输出抖动，这条测试会直接说"不确定性被引入了"，
而不是让 golden 以随机红的形式出现、再花数小时归因。

### fixture 可重生成

二进制 dex 入库会变成不可解释的黑盒。所以同时入库：

- `fixtures/src/com/fixture/*.java` —— 可读、可审
- `fixtures/fixture.dex` —— 3964 B，覆盖 84 种 opcode
- `fixtures/fixture.dex.sha256` —— 三者联动的锚点
- `tools/gen_fixture.sh` —— 从源重新生成

`test_sha256_recorded_matches` 断言 dex 与记录的哈希一致。
**绕过脚本直接替换二进制会立刻红。**

### fixture 退化会被告发

golden 有个软弱之处：fixture 退化了，golden 会跟着退化，测试全绿但覆盖面没了。
所以 fixture 的性质本身是被测对象：

- `test_opcode_coverage` —— 覆盖种类**只准涨**（基线 84）
- `test_required_opcodes_present` —— 点名要求 `invoke-super` / `move-exception` /
  `packed-switch` / `fill-array-data` 等历史事故现场的 opcode
- `test_expected_methods_compiled` —— 光有 opcode 不够，对应方法必须真被抽出来

### 断言"行为契约"而非"当前行为"

`test_parseable_038_still_works` 钉的是 `a1a517c` 的判据选择：
用「`get_classes()` 能否调通」而不是「magic 是不是 038」。

有人把判据改成按版本号拦，真实存在的 038 大包会被整体跳过 ——
**表面构建成功，实则零保护**。这条测试会红并说明原因。

同类的还有 `test_init_not_compiled`（构造函数守卫）与
`test_global_wildcard_rejected_by_default`（全局 `.*` 防呆）。

## 测试清单

| 文件 | 条数 | 钉住什么 |
|---|---|---|
| `test_transpile_golden.py` | 4 | 三模式 golden + 确定性锁 |
| `test_fixture_integrity.py` | 9 | fixture 健全性、构造函数守卫、vendored 版本 |
| `test_filters_and_dex.py` | 10 | 过滤器语义、坏 dex 契约、错误计数 |
| `test_string_table.py` | 14 | 字符串密文化（含两次白屏事故的回归） |
| `test_method_section.py` | 7 | 段属性（`.text.ncc` 并入 `.text`、禁止占用 nox 段名） |
| `test_modernization.py` | 4 | py2 残留、依赖卫生 |
| `test_on_demand_analysis.py` | 4 | 按需分析性能性质 |
| `test_docs.py` | 10 | 文档链接有效、导航完整、硬约束一致 |
| `test_packaging.py` | 9 | 打包白名单（make-zip.sh 与 release.yml 不漂移） |
| `test_ci_sample.py` | 7 | CI 取样本 APK 的退出码语义（跳过 vs 失败） |

## 工具

```bash
python3 tests/tools/validate_workflows.py    # workflow YAML + bash 语法
python3 tests/tools/gen_fixture.sh           # 重新生成 fixture（需 JDK+dx）
```

## 改引擎的流程

```bash
# 1. 改代码
# 2. 跑测试，看红在哪
python3 tests/run.py

# 3. 若变化是预期的，重建基线
python3 tests/run.py --update-golden

# 4. ★ 逐条 review —— 这一步不能省
git diff tests/golden/
```

第 4 步是整个流程唯一能区分「修复」和「改坏了」的环节。
`--update-golden` 只是机械重写文件，它不知道你的改动对不对。

## 要覆盖新指令时

```bash
# 1. 改 fixtures/src/com/fixture/Sample.java
# 2. 重新生成 dex（需要 javac + dx/d8，见脚本内注释）
DX_JAR=/path/to/dx.jar ./tests/tools/gen_fixture.sh

# 3. 把脚本打印的 sha256 写进 fixtures/fixture.dex.sha256
# 4. 若覆盖数涨了，同步更新 test_opcode_coverage 里的基线数字
# 5. python3 tests/run.py --update-golden && git diff tests/golden/
```

## 边界：这套测试证明不了什么

- **不验证 JNI 运行期行为。** 转译输出是 C++ 源码，黄金样本只证明"生成的源码没变"，
  不证明"生成的源码能在真机跑对"。
- **不验证 ndk-build 成功。** 需要 NDK，CI 与 Termux 条件不同。
- **不验证重打包/签名的产物可用。**

这几项只能靠真机/流水线验证。无设备时一律标"待验证"，不伪造结论。

## 真机验证记录

静态断言之外的真机结论，逐条记来源，不含"应该没问题"。

### 2026-12-07 · arm64-v8a / Android 17（本机）

样本 `com.xixin.box`（简盒 v2.1.2），规则抽 5 个纯计算类：
`ktx/ColorKt`(14/15) · `ktx/HarmonizeKt`(6) · `ktx/HctKt`(5) ·
`ktx/ContrastKt`(4) · `ktx/TemperatureKt`(4) —— 共 33 个方法转 native。

- ✅ **启动无闪退，界面正常运行**
- 覆盖到的路径：`libstub.so` 加载、`JNI_OnLoad` + `RegisterNatives` 注册
  33 个方法全部成功（任一失败即崩）、抽取方法被真实调用（Material You
  主题色计算，界面正常即说明跑过）、`D2C_RESOLVE_*` 哈希表缓存在真机无异常
  （未触发 `D2C_USE_STL_MAP` 回退）、签名与 zipalign 均通过。
- ⚠️ 未覆盖：`armeabi-v7a` 分支（本机只有 arm64-v8a）；构造函数抽取路径
  （守卫跳过，未测也不该测）；`--obfuscate` 与 `--dynamic-register` 以外的
  模式组合。
