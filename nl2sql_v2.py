import json
import os
import duckdb
import openai
from dotenv import load_dotenv

load_dotenv()
client = openai.OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com/v1"
)

con = duckdb.connect()
con.execute("CREATE TABLE sales AS SELECT * FROM 'sales_data.csv'")

schema_df = con.execute("DESCRIBE sales").fetchdf()
schema_text = schema_df.to_string(index=False)

# 定义工具
tools = [
    {
        "type": "function",
        "function": {
            "name": "execute_sql",
            "description": "在 DuckDB 中执行一条 SQL 查询，返回查询结果",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "要执行的SQL查询语句"
                    }
                },
                "required": ["sql"]
            }
        }
    }
]

question = "各商品类别的平均单价是多少？"

messages = [
    {
        "role": "system",
        "content": f"""你是一个数据分析助手。你只能通过 execute_sql 工具查询数据库。
表名：sales
表结构：
{schema_text}

请根据用户问题，判断是否需要调用 execute_sql 工具。如果需要，返回正确的函数调用。"""
    },
    {"role": "user", "content": question}
]

# 第一次调用，获取模型的函数调用请求
response = client.chat.completions.create(
    model="deepseek-chat",
    messages=messages,
    tools=tools,
    tool_choice="auto",
    temperature=0
)

assistant_message = response.choices[0].message
print("模型返回:", assistant_message)

# 处理工具调用
if assistant_message.tool_calls:
    tool_call = assistant_message.tool_calls[0]
    function_name = tool_call.function.name
    arguments = json.loads(tool_call.function.arguments)
    print(f"工具调用: {function_name}, 参数: {arguments}")

    if function_name == "execute_sql":
        sql = arguments["sql"]
        try:
            result_df = con.execute(sql).fetchdf()
            result_str = result_df.to_string(index=False)
            print("SQL执行结果:\n", result_str)
        except Exception as e:
            result_str = f"SQL执行错误: {e}"
            print(result_str)

        # 把工具执行结果返回给模型，让它生成最终回答
        messages.append(assistant_message)  # 添加助手消息（包含工具调用）
        messages.append({
            "role": "tool",
            "tool_call_id": tool_call.id,
            "content": result_str
        })

        # 第二次调用模型，得到最终自然语言答案
        final_response = client.chat.completions.create(
            model="deepseek-chat",
            messages=messages,
            temperature=0
        )
        print("最终回答:", final_response.choices[0].message.content)
else:
    print("模型没有调用工具，直接回答:", assistant_message.content)