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
    H --> J["charts 目录"]git status