import os
import duckdb
import openai
from dotenv import load_dotenv

load_dotenv()
client = openai.OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com/v1"  # DeepSeek 的 OpenAI 兼容地址
)

# 连接数据库并建表
con = duckdb.connect()
con.execute("CREATE TABLE sales AS SELECT * FROM 'sales_data.csv'")

# 获取表结构（列名 + 类型）
schema_df = con.execute("DESCRIBE sales").fetchdf()
schema_text = schema_df.to_string(index=False)
print("表结构:\n", schema_text)

# 用户提问
question = "最近一个月的总销售额是多少？"

# 构造消息，把表结构作为 system prompt 的一部分
messages = [
    {
        "role": "system",
        "content": f"""你是一个数据分析助手。你只能使用下面这个表：
表名：sales
表结构：
{schema_text}

请根据用户问题，生成一条 DuckDB 可以执行的 SQL 查询。只输出 SQL 代码，不要输出其他任何解释。"""
    },
    {"role": "user", "content": question}
]

# 调用大模型
response = client.chat.completions.create(
    model="deepseek-chat",
    messages=messages,
    temperature=0  # 希望输出稳定
)

generated_sql = response.choices[0].message.content.strip()
print("生成的SQL:\n", generated_sql)

# 执行SQL并打印结果
try:
    result = con.execute(generated_sql).fetchdf()
    print("查询结果:\n", result)
except Exception as e:
    print("SQL执行出错:", e)