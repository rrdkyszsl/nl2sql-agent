import streamlit as st
from agent import DataAnalysisAgent

st.set_page_config(page_title="数据分析 Agent", layout="wide")

st.title("📊 自然语言数据分析 Agent")
st.caption("基于 DuckDB + DeepSeek + 工具调用。支持多表查询、自我纠错和可视化。")

# 在会话中保存 Agent 实例（只初始化一次）
if "agent" not in st.session_state:
    st.session_state.agent = DataAnalysisAgent(verbose=False)
    st.session_state.messages = []   # 存储 (role, content) 用于展示

agent = st.session_state.agent

# 显示历史消息
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# 用户输入
user_input = st.chat_input("请输入你的数据分析问题...")

if user_input:
    # 显示用户消息
    with st.chat_message("user"):
        st.markdown(user_input)
    st.session_state.messages.append({"role": "user", "content": user_input})

    # 调用 Agent
    with st.spinner("Agent 正在思考..."):
        try:
            answer = agent.chat(user_input)
        except Exception as e:
            answer = f"调用失败：{e}"

    # 显示助手消息
    with st.chat_message("assistant"):
        st.markdown(answer)     # markdown 会渲染 ![图片](路径)
    st.session_state.messages.append({"role": "assistant", "content": answer})

# 侧边栏显示数据库信息
with st.sidebar:
    st.subheader("数据库 Schema")
    st.code(agent.schema_text, language="text")
    st.subheader("本次会话生成的图表")
    for chart_path in agent.generated_charts:
        try:
            st.image(chart_path, use_container_width=True)
        except Exception:
            st.write(chart_path)