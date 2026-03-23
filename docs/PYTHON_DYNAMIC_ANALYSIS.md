# Python 动态语言分析优化策略

本文档说明 PythonRAG 如何优化 Python 动态语言的分析精度。

## 问题背景

Python 作为动态语言有以下分析挑战：

```python
# 1. 动态属性访问
handler = getattr(service, method_name)
handler()

# 2. 依赖注入
container.get(UserService).process()

# 3. 字典分发
handlers = {"create": create_user, "delete": delete_user}
handlers[action]()

# 4. 装饰器注册
@router.route("/users")
def create_user(): pass

# 5. 元类动态创建
class User(metaclass=ModelMeta):
    pass  # 属性由元类动态注入
```

## PythonRAG 的优化策略

### 1. 类型注解利用（Type Annotation）

Python 3.5+ 的类型注解是静态分析的黄金数据：

```python
# 无类型注解 - 难以分析
def process(service):
    service.handle()  # 不知道 service 是什么

# 有类型注解 - 精确分析
def process(service: UserService):
    service.handle()  # 确定是 UserService.handle()
```

**实现：** `type_resolver.py` 中的 `TypeAwareResolver` 类

### 2. Import 关系消歧

Python 的 import 语句提供明确的来源信息：

```python
from services import UserService  # 明确来源

def main():
    service = UserService()  # 确定是 services.UserService
    service.process()        # 确定是 services.UserService.process
```

**实现：** 建立导入映射表，调用解析时查找

### 3. 常见动态模式识别

#### 3.1 getattr 模式

```python
# 代码
method_name = "handle"
handler = getattr(service, method_name)

# 分析策略：追踪常量赋值
# 如果 method_name 是常量 "handle"，推断调用 service.handle()
```

#### 3.2 字典分发模式

```python
# 代码
handlers = {
    "create": create_user,
    "delete": delete_user,
}
handlers[action]()

# 分析策略：建立字典映射
# "create" -> create_user
# "delete" -> delete_user
```

#### 3.3 装饰器注册模式

```python
# 代码
@router.route("/users")
@cache.cached(ttl=3600)
def create_user(): pass

# 分析策略：记录装饰器关系
# create_user --REGISTERED_BY--> router.route("/users")
# create_user --CACHED_BY--> cache.cached
```

### 4. 置信度系统

对于无法完全确定的调用，提供置信度：

| 情况 | 置信度 |
|------|--------|
| 类型注解明确 | 1.0 |
| Import 来源明确 | 0.9 |
| 同文件定义 | 0.8 |
| 同名函数多候选 | 0.3-0.5 |
| 动态调用（getattr） | 0.2-0.4 |

### 5. 元类支持

PythonRAG 特别支持 Python 2 和 Python 3 的元类检测：

```python
# Python 2 元类
class OldClass:
    __metaclass__ = MyMeta

# Python 3 元类
class NewClass(metaclass=MyMeta):
    pass
```

**实现：** `heritage_analyzer.py` 中的元类检测逻辑

## 对比 GitNexus

| 特性 | GitNexus | PythonRAG |
|------|----------|-----------|
| 类型注解利用 | 无 | ✅ 完整支持 |
| Import 关系 | 基础 | ✅ 增强消歧 |
| getattr 模式 | 不支持 | ✅ 常量追踪 |
| 字典分发 | 不支持 | ✅ 映射分析 |
| 装饰器注册 | 不支持 | ✅ 关系记录 |
| 元类检测 | 无 | ✅ Python 2/3 |
| 置信度系统 | 有 | ✅ 增强 |

## 使用建议

### 代码编写建议

为了获得最佳分析效果，建议：

1. **添加类型注解**
```python
# 推荐
def process(service: UserService) -> Result:
    ...

# 不推荐
def process(service):
    ...
```

2. **显式导入**
```python
# 推荐
from services import UserService

# 不推荐
import services
services.UserService()  # 难以追踪
```

3. **避免过度动态**
```python
# 推荐 - 显式分发
if action == "create":
    create_user()
elif action == "delete":
    delete_user()

# 不推荐 - 过度动态
globals()[f"{action}_user"]()
```

### 配置选项

```python
# 在 config.py 中可配置
enable_type_resolution = True      # 启用类型解析
enable_getattr_tracking = True     # 启用 getattr 追踪
enable_dict_dispatcher = True      # 启用字典分发分析
min_confidence = 0.3               # 最小置信度阈值
```

## 未来改进

1. **运行时数据集成** - 结合 coverage.py 或运行时追踪
2. **框架特定分析** - Django/Flask/FastAPI 路由分析
3. **测试关联** - 映射测试到被测函数
4. **IDE 集成** - 利用 LSP 提供的类型信息

---

## Python 2.7 类型推断

Python 2.7 没有原生类型注解，但 PythonRAG 可以从其他来源推断类型：

### 1. Docstring 类型文档

```python
# Epydoc 风格
def process(service):
    """Process a service.
    
    @type service: UserService
    @rtype: str
    """
    return service.handle()

# Sphinx/Google 风格
def process(service):
    """
    Args:
        service (UserService): The service to process
    Returns:
        str: The result
    """
    pass
```

### 2. 赋值推断

```python
# 从构造函数推断
service = UserService()  # service -> UserService

# 从工厂函数推断
user = get_user()  # 如果 get_user 返回 User，则 user -> User

# 变量传播
service2 = service  # service2 -> UserService (置信度降低)
```

### 3. 命名约定

```python
user_service = ...   # 推断为 UserService
db = ...             # 推断为 Database
user_handler = ...   # 推断为 UserHandler
```

### 4. 返回值推断

```python
def get_user():
    return User()  # 推断返回类型为 User

def get_service():
    user = get_user()  # user -> User
    return user        # 返回类型 -> User
```

**实现：** `python2_inferencer.py` 中的 `Python2TypeInferencer` 类

---

## 工厂模式/注册表模式分析

### 问题场景

```python
# 动态查找 - 不知道具体类型
getSphereBaseBySpaceNo(spaceNo).callSpaceBaseMethod(args)
```

### 分析策略

#### 1. 注册表分析

```python
# 识别注册表模式
sphere_registry = {
    "space": SpaceSphere,
    "earth": EarthSphere,
    "water": WaterSphere,
}

# 分析结果：
# "space" -> SpaceSphere
# "earth" -> EarthSphere
# "water" -> WaterSphere
```

#### 2. 方法实现查找

```python
# 找到所有实现 callSpaceBaseMethod 的类
# SpaceSphere.callSpaceBaseMethod
# EarthSphere.callSpaceBaseMethod
# WaterSphere.callSpaceBaseMethod
```

#### 3. 工厂函数分析

```python
def getSphereBaseBySpaceNo(spaceNo):
    """Get sphere base.
    
    @rtype: SpaceSphere  # Docstring 提供返回类型
    """
    return sphere_registry.get(spaceNo)()
```

#### 4. 调用链解析

```python
# getSphereBaseBySpaceNo(spaceNo).callSpaceBaseMethod(args)
# 
# 解析步骤：
# 1. 识别工厂函数: getSphereBaseBySpaceNo
# 2. 查找返回类型: SpaceSphere (或多个可能类型)
# 3. 查找方法实现: SpaceSphere.callSpaceBaseMethod
# 4. 如果返回类型不确定，列出所有实现该方法的类
```

### 置信度计算

| 信息来源 | 置信度 |
|---------|--------|
| Docstring 明确返回类型 | 0.8 |
| 注册表分析 + 方法匹配 | 0.6 |
| 仅方法实现匹配 | 0.4 |
| 无信息 | 0.1 |

**实现：** `python2_inferencer.py` 中的 `FactoryPatternAnalyzer` 类

---

## 完整分析流程

```
代码输入
    ↓
┌─────────────────────────────────────┐
│ 1. AST 解析                          │
│    - 提取类、函数、变量              │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 2. 类型信息收集                      │
│    - Python 3: 类型注解              │
│    - Python 2: Docstring + 推断      │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 3. 模式识别                          │
│    - 工厂模式                        │
│    - 注册表模式                      │
│    - 字典分发                        │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 4. 调用解析                          │
│    - 直接调用: 精确匹配              │
│    - 方法调用: 类型推断              │
│    - 动态调用: 多候选 + 置信度       │
└─────────────────────────────────────┘
    ↓
输出: 调用关系 + 置信度
```

---

## 模块调用时机

### 分析流程

```
用户执行: pythonrag analyze /path/to/project
                    ↓
            ┌───────────────────┐
            │   ASTParser       │  解析源代码
            │   解析 Python 2/3  │
            └───────────────────┘
                    ↓
            ┌───────────────────┐
            │ VersionDetector   │  检测 Python 版本
            │ 检测代码风格       │
            └───────────────────┘
                    ↓
    ┌───────────────┴───────────────┐
    │                               │
    ▼                               ▼
┌─────────────┐             ┌─────────────┐
│ Python 3    │             │ Python 2    │
│ type_resolver│             │ python2_    │
│ 类型注解解析 │             │ inferencer  │
└─────────────┘             │ Docstring   │
    │                       │ 赋值推断    │
    │                       └─────────────┘
    │                               │
    └───────────────┬───────────────┘
                    ↓
            ┌───────────────────┐
            │ runtime_mapper    │  运行时映射
            │ 工厂模式分析       │
            │ 数据表提取         │
            └───────────────────┘
                    ↓
            ┌───────────────────┐
            │ enhanced_call_    │
            │ analyzer          │  综合分析
            │ 多候选 + 置信度    │
            └───────────────────┘
                    ↓
            输出: 调用关系图
```

### 模块职责

| 模块 | 触发条件 | 输入 | 输出 |
|------|---------|------|------|
| `type_resolver` | Python 3 代码有类型注解 | AST | 类型映射表 |
| `python2_inferencer` | Python 2 代码或无注解 | AST + Docstring | 推断类型表 |
| `runtime_mapper` | 工厂模式/数据表模式 | AST + 配置 | 运行时映射 |
| `enhanced_call_analyzer` | 总是调用 | 以上全部 | 增强调用关系 |

### 使用方式

#### 方式 1：自动集成（推荐）

```python
# 使用增强版分析器，自动调用所有模块
from pythonrag.core.analysis.enhanced_call_analyzer import EnhancedCallAnalyzer

analyzer = EnhancedCallAnalyzer(
    enable_type_resolution=True,      # 启用类型注解解析
    enable_docstring_inference=True,  # 启用 docstring 推断
    enable_runtime_mapping=True,      # 启用运行时映射
)

result = analyzer.analyze_file(Path("example.py"))

for call in result.calls:
    print(f"{call.caller_name} -> {call.callee_qualified_name}")
    print(f"  置信度: {call.confidence}")
    print(f"  解析方式: {call.resolved_via}")
```

#### 方式 2：单独使用各模块

```python
# 只用类型注解解析
from pythonrag.core.analysis.type_resolver import TypeAwareResolver

resolver = TypeAwareResolver()
context = resolver.analyze_file(tree, "example.py")
print(context.type_hints)

# 只用 Python 2 推断
from pythonrag.core.analysis.python2_inferencer import Python2TypeInferencer

inferencer = Python2TypeInferencer()
types = inferencer.infer_from_docstring(docstring)
print(types)

# 只用运行时映射
from pythonrag.core.analysis.runtime_mapper import RuntimeMappingAnalyzer

mapper = RuntimeMappingAnalyzer()
mapping = mapper.load_data_table_from_code(tree, "sphereDict")
print(mapping)
```

#### 方式 3：CLI 自动调用

```bash
# CLI 会自动使用增强版分析器
pythonrag analyze /path/to/project --verbose

# 输出会显示解析方式
# Calls:
#   main -> UserService.handle (via type_annotation, confidence: 0.9)
#   process -> service.handle (via docstring, confidence: 0.8)
#   getSphere -> SphereBase.method (via runtime_mapping, confidence: 0.7)
```

### 配置运行时映射

创建 `runtime_mapping.toml`：

```toml
# 项目根目录下的 runtime_mapping.toml

[factory_returns]
"getSphereBaseBySphereNo" = "SphereBase"

[data_tables.sphereDict]
"1001" = "SpaceSphere"
"1002" = "EarthSphere"
"1003" = "WaterSphere"

[module_paths]
"sphere" = ["game/spheres/", "entities/spheres/"]
```

然后在分析时加载：

```bash
pythonrag analyze /path/to/project --runtime-config runtime_mapping.toml
```

---

## 混入模式分析（Mixin Pattern）

### 问题场景

Python 2 常见的元类混入模式：

```python
# 扩展类文件: impSpireBoxC.py
class impSpireBoxC(object):
    def querySpireBoxC(self):
        """查询 SpireBox"""
        pass

# 主类文件: Avatar.py
avatar_fix_inherits_base = (
    impSpireBoxC,  # 动态混入
    impOtherC,
)

class AvatarBaseMeta(type):
    def __init__(cls, name, bases, dic):
        for inherit in avatar_fix_inherits_base:
            for name, memb in inherit.__dict__.iteritems():
                setattr(cls, name, memb)  # 运行时复制方法

class Avatar(iProxyWithCell):
    __metaclass__ = AvatarBaseMeta

# 使用
avatar = Avatar()
avatar.querySpireBoxC()  # 方法来自 impSpireBoxC
```

### 分析策略

PythonRAG 通过以下方式追踪混入关系：

#### 1. 识别混入列表变量

```python
# 识别模式
avatar_fix_inherits_base = (impSpireBoxC, ...)
xxx_inherits_xxx = (ClassA, ClassB)
xxx_mixins = (MixinA, MixinB)
```

#### 2. 识别元类中的混入逻辑

```python
# 识别元类中的 for 循环
class SomeMeta(type):
    def __init__(cls, name, bases, dic):
        for inherit in mixin_list:  # ← 识别这个模式
            setattr(cls, ...)
```

#### 3. 关联目标类

```python
# 识别使用该元类的类
class Avatar:
    __metaclass__ = AvatarBaseMeta  # ← Avatar 使用了 AvatarBaseMeta
```

### 输出结果

```
Mixin Analysis:
  Avatar <- impSpireBoxC (via metaclass, confidence: 0.9)
    Methods: querySpireBoxC, _spireBoxLogonC
  Avatar <- impOtherC (via metaclass, confidence: 0.9)
    Methods: otherMethod

Effective methods for Avatar:
  getAvatarInfo: from Avatar (confidence: 1.0)
  querySpireBoxC: from impSpireBoxC (confidence: 0.9)
  otherMethod: from impOtherC (confidence: 0.9)
```

### 调用链追踪

```
avatar.querySpireBoxC()
        ↓
PythonRAG 分析:
  1. Avatar 类没有直接定义 querySpireBoxC
  2. Avatar 使用 AvatarBaseMeta 元类
  3. AvatarBaseMeta 从 avatar_fix_inherits_base 复制方法
  4. avatar_fix_inherits_base 包含 impSpireBoxC
  5. impSpireBoxC 定义了 querySpireBoxC
        ↓
输出: Avatar.querySpireBoxC -> impSpireBoxC.querySpireBoxC (via mixin, confidence: 0.9)
```

### 模块级混入模式

识别 `imp*.py` 文件模式：

```
project/
├── Avatar.py          # 主类
├── impSpireBoxC.py    # 混入模块 (imp* 前缀)
├── impOtherC.py       # 混入模块
└── impBattleC.py      # 混入模块
```

PythonRAG 自动识别：
- 文件名匹配 `imp*.py` 模式
- 类名匹配 `imp*` 模式
- 建立混入关系

**实现：** `mixin_analyzer.py` 中的 `MixinPatternAnalyzer` 类
