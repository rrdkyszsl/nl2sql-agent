import json
import os
import time
import duckdb
import openai
import numpy as np
from dotenv import load_dotenv

import matplotlib
matplotlib.use("Agg")          # 非交互式后端
import matplotlib.pyplot as plt

load_dotenv()

class DataAnalysisAgent:
    def __init__(self, sales_csv="sales_data.csv", region_csv="region_info.csv",
                 model="deepseek-chat", max_retries=3, verbose=True):
        self.model = model
        self.max_retries = max_retries
        self.verbose = verbose

        # 连接 DuckDB 并加载两个表
        self.con = duckdb.connect()
        self.con.execute(f"CREATE TABLE sales AS SELECT * FROM '{sales_csv}'")
        self.con.execute(f"CREATE TABLE region_info AS SELECT * FROM '{region_csv}'")

        # 获取两个表的 schema
        sales_schema = self.con.execute("DESCRIBE sales").fetchdf()
        region_schema = self.con.execute("DESCRIBE region_info").fetchdf()
        self.schema_text = (
            "表名：sales\n" + sales_schema.to_string(index=False) +
            "\n\n表名：region_info\n" + region_schema.to_string(index=False)
        )

        # 初始化 LLM 客户端
        self.client = openai.OpenAI(
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            base_url="https://api.deepseek.com/v1"
        )

        # 图表保存目录与中文字体
        self.charts_dir = "charts"
        os.makedirs(self.charts_dir, exist_ok=True)
        self.generated_charts = []
        plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "PingFang SC", "Arial Unicode MS", "sans-serif"]
        plt.rcParams["axes.unicode_minus"] = False

        # 系统提示词
        self.system_prompt = f"""你是一个专业的数据分析助手。你可以通过 `execute_sql` 工具查询数据库，通过 `generate_chart` 工具生成图表。

数据库中有两个表：
{self.schema_text}

注意：两个表都含有 region 字段，sales.region 可以关联 region_info.region。

输出纪律（必须严格遵守）：
1. 只返回回答问题所必需的列。除非用户明确要求，否则不要返回整行的所有字段。
2. 当问题询问"最高/最低/最大/最小/最多/最少/哪个/排名第几"时，必须使用 LIMIT 1（或用户指定的数量，如"前10"用 LIMIT 10）。
3. 只计算用户要求的指标，不要附带计算其他聚合值。例如问销售额就不要额外输出订单数。
4. 排序要明确：取最高用 ORDER BY ... DESC，取最低用 ASC。
5. 时间表达：本数据 sales.date 字段覆盖 2023-01 至 2034-05。"最近N天"请用
   date >= (SELECT MAX(date) FROM sales) - INTERVAL 'N days'。
6. 如果问题需要用到 region_info 表中的字段（如省份数量、gdp_level），必须使用 JOIN。

查询流程：
1. 根据用户问题生成 DuckDB 支持的 SQL 查询。
2. 调用 `execute_sql` 工具执行 SQL。
3. 如果执行返回错误，请仔细阅读错误信息，修正 SQL 后再次调用工具。
4. 当你已经得到足够的信息后，请用自然语言回答用户的问题（包含数据结果）。

关于图表工具 generate_chart：
- 当用户要求"画图"、"可视化"、"柱状图"、"折线图"、"饼图"等时，请调用 generate_chart 工具。
- 调用参数：sql（获取绘图数据的查询）、chart_type（bar/line/pie）、x_col（横轴或标签列名）、y_col（数值列名）。
- 生成成功后，工具会返回图片相对路径（如 charts/xxx.png）。请在最终回答中用 Markdown 图片语法引用该路径：
  ![图表](charts/xxx.png)
- 如果用户没有要求画图，不需要调用 generate_chart。

示例（问题 -> SQL）：
Q: 哪个商品类别的销量最高？
SQL: SELECT category, SUM(quantity) AS total_quantity FROM sales GROUP BY category ORDER BY total_quantity DESC LIMIT 1

Q: 销售额最高的前10笔订单是哪些？
SQL: SELECT order_id, sales_amount FROM sales ORDER BY sales_amount DESC LIMIT 10

Q: 最近30天的总销售额是多少？
SQL: SELECT SUM(sales_amount) AS total_sales FROM sales WHERE date >= (SELECT MAX(date) FROM sales) - INTERVAL '30 days'

Q: 各地区的省份数量分别是多少？
SQL: SELECT r.region, r.province_count FROM region_info r
"""

        # 初始化消息列表
        self.messages = [{"role": "system", "content": self.system_prompt}]

        # SQL 执行历史
        self.sql_history = []
        self.last_sql = None

        # 定义工具
        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": "execute_sql",
                    "description": "在 DuckDB 中执行一条 SQL 查询，返回查询结果（表格形式或错误信息）",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "sql": {
                                "type": "string",
                                "description": "要执行的 SQL 查询语句，必须是 DuckDB 兼容语法。可以关联 sales 和 region_info 两个表。"
                            }
                        },
                        "required": ["sql"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_chart",
                    "description": "根据 SQL 查询结果生成图表（柱状图、折线图、饼图），返回图片文件的相对路径。适用于用户要求可视化、画图、展示趋势或对比的场景。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "sql": {
                                "type": "string",
                                "description": "用于获取绘图数据的 SQL 查询语句，结果应包含数值列和分类列"
                            },
                            "chart_type": {
                                "type": "string",
                                "enum": ["bar", "line", "pie"],
                                "description": "图表类型：bar=柱状图，line=折线图，pie=饼图"
                            },
                            "x_col": {
                                "type": "string",
                                "description": "作为横轴（或饼图标签）的列名"
                            },
                            "y_col": {
                                "type": "string",
                                "description": "作为数值的列名"
                            }
                        },
                        "required": ["sql", "chart_type", "x_col", "y_col"]
                    }
                }
            }
        ]

    def _call_llm(self):
        return self.client.chat.completions.create(
            model=self.model,
            messages=self.messages,
            tools=self.tools,
            tool_choice="auto",
            temperature=0
        )

    def _execute_sql(self, sql):
        try:
            result_df = self.con.execute(sql).fetchdf()
            if len(result_df) > 50:
                result_str = result_df.head(50).to_string(index=False)
                result_str += f"\n... (还有 {len(result_df)-50} 行未显示)"
            else:
                result_str = result_df.to_string(index=False)
            if result_df.empty:
                result_str = "[空结果] 查询成功但没有返回任何行"
            else:
                result_str = f"[查询成功] 返回 {len(result_df)} 行数据：\n" + result_str

            self.sql_history.append({"sql": sql, "status": "success", "result": result_str})
            self.last_sql = sql
            return result_str
        except Exception as e:
            err_str = f"[SQL 执行错误] {str(e)}"
            self.sql_history.append({"sql": sql, "status": "error", "result": err_str})
            return err_str

    def _generate_chart(self, sql, chart_type, x_col, y_col):
        """执行 SQL 获取数据，生成图表，返回图片相对路径"""
        try:
            df = self.con.execute(sql).fetchdf()
            if df.empty:
                return "[图表生成失败] SQL 查询结果为空，请检查查询条件"
            if x_col not in df.columns or y_col not in df.columns:
                return f"[图表生成失败] 列名 {x_col} 或 {y_col} 不存在，可用列：{list(df.columns)}"

            filename = f"chart_{int(time.time())}_{np.random.randint(1000, 9999)}.png"
            filepath = os.path.join(self.charts_dir, filename)

            plt.figure(figsize=(8, 4.5))
            if chart_type == "bar":
                plt.bar(df[x_col], df[y_col], color="#4C8BF5")
            elif chart_type == "line":
                plt.plot(df[x_col], df[y_col], marker="o", color="#4C8BF5")
            elif chart_type == "pie":
                plt.pie(df[y_col], labels=df[x_col], autopct="%1.1f%%")
            else:
                plt.close()
                return f"[图表生成失败] 不支持的图表类型: {chart_type}"

            plt.xlabel(x_col)
            plt.ylabel(y_col)
            plt.title(f"{y_col} by {x_col}")
            plt.tight_layout()
            plt.savefig(filepath, dpi=150)
            plt.close()

            rel_path = f"{self.charts_dir}/{filename}"
            self.generated_charts.append(rel_path)
            return f"[图表生成成功] 图片已保存到相对路径：{rel_path}"

        except Exception as e:
            return f"[图表生成失败] {str(e)}"

    def _run_agent_loop(self):
        for attempt in range(self.max_retries + 1):
            response = self._call_llm()
            assistant_message = response.choices[0].message
            self.messages.append(assistant_message)

            if not assistant_message.tool_calls:
                return assistant_message.content

            for tool_call in assistant_message.tool_calls:
                function_name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments)

                if function_name == "execute_sql":
                    sql = arguments.get("sql", "")
                    if self.verbose:
                        print(f"\n[工具调用] 执行 SQL:\n{sql}")
                    result = self._execute_sql(sql)
                    if self.verbose:
                        print(f"[工具结果] {result[:200]}...")

                elif function_name == "generate_chart":
                    sql = arguments.get("sql", "")
                    chart_type = arguments.get("chart_type", "bar")
                    x_col = arguments.get("x_col", "")
                    y_col = arguments.get("y_col", "")
                    if self.verbose:
                        print(f"\n[工具调用] 生成图表: type={chart_type}, x={x_col}, y={y_col}\nSQL:\n{sql}")
                    result = self._generate_chart(sql, chart_type, x_col, y_col)
                    if self.verbose:
                        print(f"[工具结果] {result[:200]}...")

                else:
                    result = f"未知工具：{function_name}"

                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result
                })

            if attempt == self.max_retries:
                if self.verbose:
                    print("\n达到最大重试次数，强制要求模型生成回答...")
                self.messages.append({
                    "role": "user",
                    "content": "请根据当前已有的信息，直接给出最终回答。"
                })
                final_response = self._call_llm()
                final_message = final_response.choices[0].message
                self.messages.append(final_message)
                return final_message.content

        return "抱歉，处理过程中出现问题，请稍后再试。"

    def chat(self, user_input):
        self.messages.append({"role": "user", "content": user_input})
        return self._run_agent_loop()

    def reset(self):
        self.messages = [{"role": "system", "content": self.system_prompt}]
        self.sql_history = []
        self.last_sql = None
        self.generated_charts = []