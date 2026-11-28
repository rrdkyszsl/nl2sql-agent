import json
import re
import duckdb
import numpy as np
import pandas as pd
from agent import DataAnalysisAgent

# 用于评测的 duckdb 连接
eval_con = duckdb.connect()
eval_con.execute("CREATE TABLE sales AS SELECT * FROM 'sales_data.csv'")
eval_con.execute("CREATE TABLE region_info AS SELECT * FROM 'region_info.csv'")

def normalize_col_name(name):
    return str(name).strip().lower()

def row_to_tuple(values):
    out = []
    for v in values:
        if pd.isna(v):
            out.append(None)
        elif isinstance(v, (bool, np.bool_)):
            out.append(bool(v))
        elif isinstance(v, (int, float, np.integer, np.floating)):
            out.append(round(float(v), 2))
        else:
            out.append(str(v))
    return tuple(out)

def df_row_set(df, cols):
    rows = set()
    if not cols:
        return rows
    for _, r in df[cols].iterrows():
        rows.add(row_to_tuple(r.tolist()))
    return rows

def numeric_values(df):
    """提取 DataFrame 中所有数值列的值，返回排序后的浮点数值列表（去除 NaN）。"""
    vals = []
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            for v in df[col].tolist():
                if not pd.isna(v):
                    vals.append(round(float(v), 2))
    return sorted(vals)

def extract_filtered_columns(sql):
    """
    从 SQL 的 WHERE 子句中提取被等值过滤的列名（如 WHERE region = '华东' 中的 region）。
    返回小写列名集合。
    """
    sql_upper = sql.upper()
    where_match = re.search(r'\bWHERE\b', sql_upper)
    if not where_match:
        return set()

    start = where_match.end()
    boundary_keywords = ['GROUP BY', 'ORDER BY', 'LIMIT', 'HAVING']
    end = len(sql)
    for kw in boundary_keywords:
        pos = sql_upper.find(kw, start)
        if pos != -1 and pos < end:
            end = pos

    where_clause = sql[start:end]
    pattern = r'(?:[a-zA-Z_][\w]*\.)?([a-zA-Z_][\w]*)\s*=\s*(?:\'[^\']*\'|\d+(?:\.\d+)?)'
    matches = re.findall(pattern, where_clause)
    return set(m.lower() for m in matches)

def compare_results(std_df, agent_df, mode="strict", expected_sql=None):
    """
    strict（严格）：语义层面比较，容忍列名别名、行序差异，但不容忍数值错误或无关多余列。
        - 行数必须一致
        - 标准结果的所有维度列（非数值列）必须在 Agent 结果中存在
        - 维度列的行集合必须一致
        - 所有数值列的多重集必须一致
        - Agent 多出的非数值列必须全部属于标准 SQL 中被 WHERE 等值过滤的列
    lenient（宽松）：标准结果的行（基于共同列）全部包含在 Agent 结果中即可。
    """
    std_df2 = std_df.rename(columns=normalize_col_name)
    agent_df2 = agent_df.rename(columns=normalize_col_name)

    std_numeric_cols = [c for c in std_df2.columns if pd.api.types.is_numeric_dtype(std_df2[c])]
    std_dim_cols = [c for c in std_df2.columns if c not in std_numeric_cols]
    agent_numeric_cols = [c for c in agent_df2.columns if pd.api.types.is_numeric_dtype(agent_df2[c])]
    agent_dim_cols = [c for c in agent_df2.columns if c not in agent_numeric_cols]

    if mode == "strict":
        # 1. 行数必须一致
        if len(std_df2) != len(agent_df2):
            return False

        # 2. 标准结果的所有维度列必须在 Agent 结果中存在
        if not set(std_dim_cols).issubset(set(agent_dim_cols)):
            return False

        # 3. 维度列的行集合必须一致
        std_dim_rows = df_row_set(std_df2, std_dim_cols)
        agent_dim_rows = df_row_set(agent_df2, std_dim_cols)
        if std_dim_rows != agent_dim_rows:
            return False

        # 4. 数值多重集必须一致
        if numeric_values(std_df2) != numeric_values(agent_df2):
            return False

        # 5. Agent 多出的维度列必须属于被过滤列
        extra_dim_cols = set(agent_dim_cols) - set(std_dim_cols)
        if extra_dim_cols:
            if not expected_sql:
                return False
            filtered = extract_filtered_columns(expected_sql)
            if not extra_dim_cols.issubset(filtered):
                return False

        return True

    # lenient 模式：基于共同列的行集合，标准结果的行全部在 Agent 结果中
    common = [c for c in std_df2.columns if c in agent_df2.columns]
    if common:
        std_rows = df_row_set(std_df2, common)
        agent_rows = df_row_set(agent_df2, common)
        return std_rows.issubset(agent_rows)

    # 没有共同列：退化为数值多重集比较
    std_vals = numeric_values(std_df2)
    agent_vals = numeric_values(agent_df2)
    return bool(std_vals) and all(v in agent_vals for v in std_vals)

# 加载评测集
with open("eval_set.json", "r", encoding="utf-8") as f:
    eval_set = json.load(f)

print(f"共 {len(eval_set)} 道评测题，开始评估...\n")

results = []

for i, item in enumerate(eval_set):
    question = item["question"]
    expected_sql = item["expected_sql"]

    # 1. 标准答案
    try:
        std_df = eval_con.execute(expected_sql).fetchdf()
    except Exception as e:
        print(f"[题{i+1}] 标准 SQL 执行失败: {e}")
        continue

    # 2. Agent 独立回答
    agent = DataAnalysisAgent(verbose=False)
    try:
        agent.chat(question)
    except Exception as e:
        results.append({"question": question, "strict": False, "lenient": False, "reason": f"Agent 调用失败: {e}"})
        print(f"[题{i+1}] ✗ Agent 调用失败: {e}")
        continue

    agent_sql = agent.last_sql
    if agent_sql is None:
        results.append({"question": question, "strict": False, "lenient": False, "reason": "没有执行 SQL"})
        print(f"[题{i+1}] ✗ 没有执行 SQL")
        continue

    # 3. 执行 Agent 的 SQL
    try:
        agent_df = eval_con.execute(agent_sql).fetchdf()
    except Exception as e:
        results.append({"question": question, "strict": False, "lenient": False, "reason": f"SQL 执行错误: {e}"})
        print(f"[题{i+1}] ✗ SQL 执行错误: {e}")
        continue

    # 4. 双口径判断
    strict_ok = compare_results(std_df, agent_df, mode="strict", expected_sql=expected_sql)
    lenient_ok = compare_results(std_df, agent_df, mode="lenient")

    results.append({
        "question": question,
        "strict": strict_ok,
        "lenient": lenient_ok,
        "expected_sql": expected_sql,
        "agent_sql": agent_sql,
    })

    if strict_ok:
        mark = "✓"
    elif lenient_ok:
        mark = "△"
    else:
        mark = "✗"
    print(f"[题{i+1}] {mark} | {question}")

# 汇总
print("\n" + "="*60)
strict_pass = sum(1 for r in results if r["strict"])
lenient_pass = sum(1 for r in results if r["lenient"])
total = len(results)
print(f"严格匹配准确率: {strict_pass}/{total} ({100*strict_pass/total:.1f}%)")
print(f"宽松匹配准确率: {lenient_pass}/{total} ({100*lenient_pass/total:.1f}%)")

strict_failed = [r for r in results if not r["strict"]]
if strict_failed:
    print("\n严格口径失败题目（△ 表示信息对但不精确，✗ 表示真正答错）：")
    for r in strict_failed:
        mark = "△" if r["lenient"] else "✗"
        print(f"\n{mark} {r['question']}")
        print(f"  标准 SQL: {r['expected_sql']}")
        print(f"  Agent SQL: {r['agent_sql']}")