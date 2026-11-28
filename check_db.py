import duckdb

con = duckdb.connect()
con.execute("CREATE TABLE sales AS SELECT * FROM 'sales_data.csv'")
print(con.execute("DESCRIBE sales").fetchdf())
print(con.execute("SELECT COUNT(*) FROM sales").fetchone())