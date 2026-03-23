# PythonRAG 架构文档

## 概述

PythonRAG 是一个 Python 代码知识图谱工具，支持 Python 2.7 和 Python 3 代码分析。

## 核心模块

### 1. 解析器 (Parser)

```
src/pythonrag/core/parser/
├── ast_parser.py        # AST 解析器
├── version_detector.py  # Python 版本检测
└── type_hints.py        # 类型提示处理
```

**功能：**
- 解析 Python 2.7 和 Python 3 代码
- 提取函数、类、导入、变量等信息
- 检测 Python 版本和语法特性

### 2. 分析器 (Analysis)

```
src/pythonrag/core/analysis/
├── call_analyzer.py           # 调用关系分析
├── heritage_analyzer.py       # 继承关系分析
├── import_analyzer.py         # 导入关系分析
├── type_resolver.py           # 类型注解解析 (新增)
├── python2_inferencer.py      # Python 2 类型推断 (新增)
├── runtime_mapper.py          # 运行时映射分析 (新增)
├── mixin_analyzer.py          # 混入模式分析 (新增)
├── enhanced_call_analyzer.py  # 增强调用分析 (新增)
├── community_detector.py      # 社区检测
├── flow_tracer.py             # 流程追踪
├── impact_analyzer.py         # 影响分析
└── incremental_updater.py     # 增量更新
```

### 3. 搜索引擎 (Search)

```
src/pythonrag/core/search/
├── bm25_index.py       # BM25 索引
├── vector_store.py     # 向量存储
└── hybrid_search.py    # 混合搜索
```

### 4. 存储层 (Storage)

```
src/pythonrag/storage/
└── neo4j_client.py     # Neo4j 客户端
```

### 5. MCP 服务器

```
src/pythonrag/mcp/
├── server.py           # MCP 服务器
└── tools.py            # MCP 工具定义
```

## 分析流程

```
代码输入
    ↓
┌─────────────────────────────────────┐
│ 1. AST 解析                          │
│    - 版本检测                        │
│    - 语法树构建                      │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 2. 类型信息收集                      │
│    - Python 3: 类型注解              │
│    - Python 2: Docstring + 推断      │
│    - 运行时映射                      │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 3. 关系分析                          │
│    - 调用关系                        │
│    - 继承关系                        │
│    - 导入关系                        │
│    - 混入关系                        │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 4. 索引构建                          │
│    - BM25 索引                       │
│    - 向量索引                        │
│    - 图数据库存储                    │
└─────────────────────────────────────┘
    ↓
输出: 知识图谱
```

## 新增模块说明

### type_resolver.py

**用途：** 解析 Python 3 类型注解

**功能：**
- 提取参数类型注解
- 提取返回类型注解
- 提取变量类型注解
- 解析 import 关系

**使用：**
```python
from pythonrag.core.analysis.type_resolver import TypeAwareResolver

resolver = TypeAwareResolver()
context = resolver.analyze_file(tree, "example.py")
print(context.type_hints)  # 类型映射表
```

### python2_inferencer.py

**用途：** 推断 Python 2.7 代码的类型信息

**功能：**
- 从 docstring 提取类型（Epydoc、Sphinx、Google 风格）
- 从赋值语句推断类型
- 从命名约定推断类型
- 从返回语句推断返回类型

**使用：**
```python
from pythonrag.core.analysis.python2_inferencer import Python2TypeInferencer

inferencer = Python2TypeInferencer()
types = inferencer.infer_from_docstring(docstring)
```

### runtime_mapper.py

**用途：** 分析运行时数据依赖

**功能：**
- 从代码中提取数据表定义
- 分析工厂函数返回类型
- 分析注册表模式
- 解析工厂调用链

**使用：**
```python
from pythonrag.core.analysis.runtime_mapper import RuntimeMappingAnalyzer

mapper = RuntimeMappingAnalyzer()
mapping = mapper.load_data_table_from_code(tree, "sphereDict")
```

### mixin_analyzer.py

**用途：** 分析 Python 混入模式

**功能：**
- 检测显式混入（多继承）
- 检测元类混入（`__metaclass__` + `setattr`）
- 检测模块混入（`imp*.py` 模式）
- 追踪方法来源

**使用：**
```python
from pythonrag.core.analysis.mixin_analyzer import MixinPatternAnalyzer

analyzer = MixinPatternAnalyzer()
result = analyzer.analyze_file(tree, "example.py")
for mixin in result.mixins:
    print(f"{mixin.target_class} <- {mixin.mixin_class}")
```

### enhanced_call_analyzer.py

**用途：** 综合调用分析器，整合所有类型信息来源

**功能：**
- 整合类型注解、docstring、运行时映射
- 提供多候选调用目标
- 计算置信度
- 显示解析方式

**使用：**
```python
from pythonrag.core.analysis.enhanced_call_analyzer import EnhancedCallAnalyzer

analyzer = EnhancedCallAnalyzer()
result = analyzer.analyze_file(Path("example.py"))

for call in result.calls:
    print(f"{call.caller_name} -> {call.callee_qualified_name}")
    print(f"  解析方式: {call.resolved_via}")
    print(f"  置信度: {call.confidence}")
```

## 置信度系统

| 解析方式 | 置信度 | 说明 |
|---------|--------|------|
| direct | 1.0 | 直接定义在类中 |
| type_annotation | 0.9 | Python 3 类型注解 |
| docstring | 0.8 | Docstring 类型文档 |
| inference | 0.7 | 赋值推断 |
| runtime_mapping | 0.6-0.8 | 运行时映射 |
| mixin | 0.9 | 混入关系 |
| multi_candidate | 0.3-0.5 | 多候选 |
| unknown | 0.1 | 未知 |

## 配置

### 运行时映射配置

创建 `runtime_mapping.toml`：

```toml
[factory_returns]
"getSphereBaseBySphereNo" = "SphereBase"

[data_tables.sphereDict]
"1001" = "SpaceSphere"
"1002" = "EarthSphere"

[module_paths]
"sphere" = ["game/spheres/"]
```

使用：
```bash
pythonrag analyze /path/to/project --runtime-config runtime_mapping.toml
```

## 扩展开发

### 添加新的分析器

1. 在 `src/pythonrag/core/analysis/` 创建新文件
2. 继承或实现分析接口
3. 在 `__init__.py` 中导出
4. 在 `enhanced_call_analyzer.py` 中集成

### 添加新的 MCP 工具

1. 在 `src/pythonrag/mcp/tools.py` 添加工具方法
2. 在 `server.py` 中注册工具
3. 更新文档
