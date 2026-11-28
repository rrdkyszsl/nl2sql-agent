import pandas as pd
import numpy as np

np.random.seed(42)
n = 100000

data = {
    "order_id": np.arange(1, n + 1),
    "date": pd.date_range(start="2023-01-01", periods=n, freq="h"),
    "category": np.random.choice(["电子产品", "服装", "食品", "家居", "美妆"], n),
    "unit_price": np.round(np.random.uniform(10, 500, n), 2),
    "quantity": np.random.randint(1, 10, n),
    "region": np.random.choice(["华东", "华北", "华南", "西南", "东北"], n),
}
df = pd.DataFrame(data)
df["sales_amount"] = df["unit_price"] * df["quantity"]
df.to_csv("sales_data.csv", index=False)
print("数据生成完毕，共", len(df), "行")