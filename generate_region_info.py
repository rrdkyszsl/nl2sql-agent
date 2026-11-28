import pandas as pd

data = {
    "region": ["华东", "华北", "华南", "西南", "东北"],
    "province_count": [7, 5, 6, 5, 3],
    "gdp_level": ["高", "高", "高", "中", "中"],
}
df = pd.DataFrame(data)
df.to_csv("region_info.csv", index=False)
print("region_info.csv 生成完毕")