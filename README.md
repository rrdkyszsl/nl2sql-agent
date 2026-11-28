# 自然语言数据分析 Agent

基于 DeepSeek API + DuckDB + Streamlit 的数据分析 Agent。用户用自然语言提问，Agent 自动完成 SQL 生成、执行、自我纠错，并可生成可视化图表。

## 演示

![演示](assets/screenshot.png)

## 核心特性

- **多表 NL2SQL**：支持 sales 与 region_info 两表 JOIN 查询
- **自我纠错循环**：SQL 执行失败后，Agent 根据错误信息重新生成 SQL，最多重试 3 轮
- **多轮对话**：保留完整对话历史，支持指代消解和上下文理解
- **可视化工具**：内置 generate_chart 工具，支持柱状图、折线图、饼图
- **评测驱动开发**：30 题评测集，严格匹配 100%，宽松匹配 100%

## 技术栈

- LLM：DeepSeek-Chat（OpenAI 兼容接口）
- 数据库：DuckDB（嵌入式分析型数据库）
- 前端：Streamlit
- 绘图：Matplotlib
- 语言：Python 3.10+

## 系统架构

```mermaid
flowchart LR
    A[用户] --> B[Streamlit 前端]
    B --> C[DataAnalysisAgent]
    C --> D[LLM]
    D -->|工具调用| C
    C --> E[execute_sql]
    C --> F[generate_chart]
    E --> G[DuckDB]
    F --> H[Matplotlib]
    G --> I[CSV 数据文件]
    H --> J["charts 目录"]
```

## 评测结果

| 指标 | 初始版本 | 优化后 |
|---|---|---|
| 严格匹配准确率 | 70%（14/20） | **100%**（30/30） |
| 宽松匹配准确率 | 100%（20/20） | **100%**（30/30） |

**初始版本的主要问题**：输出纪律缺陷（缺少 LIMIT、返回多余列、附带未要求的聚合）。

**优化手段**：构造 few-shot 示例、强化系统提示词约束、升级评测器支持语义等价判断。

## 快速开始

### 0. 环境要求

- Python 3.10+
- 一个 DeepSeek API Key（[免费注册](https://platform.deepseek.com)）

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key

在项目根目录创建 `.env` 文件，内容如下：

```
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx
```

### 3. 生成数据

```bash
python generate_data.py
python generate_region_info.py
```

### 4. 启动前端

```bash
streamlit run streamlit_app.py
```

浏览器访问 http://localhost:8501 ，输入自然语言问题即可。

### 5. 运行评测

```bash
python evaluate.py
```

## 项目结构

```
.
├── agent.py               # Agent 核心类（工具定义、循环、纠错）
├── evaluate.py            # 评测脚本（严格/宽松双口径）
├── eval_set.json          # 30 题评测集
├── generate_data.py       # 生成销售数据
├── generate_region_info.py
├── streamlit_app.py       # Streamlit 前端
├── requirements.txt
├── sales_data.csv
├── region_info.csv
├── assets/                # 演示图片/动图
└── charts/                # Agent 生成的图表（运行时出现）
```

## 后续计划

- [ ] 增加结果验证模块（反思查询结果合理性）
- [ ] 更多工具：导出 CSV、生成完整分析报告
- [ ] 上下文压缩与摘要（支持超长对话）
- [ ] 接入本地小模型（如 Qwen2.5-7B）降低成本

## License

MIT
