"""
Streamlit Chat Interface for the monday.com AI Agent.
Provides a conversational UI for querying Deals and Work Orders.
"""
import streamlit as st
from agent import Agent
from data_layer import clear_cache

# ─── Page Config ───
st.set_page_config(
    page_title="Skylark Business Intelligence",
    page_icon="🦅",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# ─── Custom Styling ───
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
    
    /* Global */
    .stApp {
        font-family: 'Inter', sans-serif;
    }
    
    /* Header */
    .header-container {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 50%, #334155 100%);
        padding: 2rem 2rem 1.5rem 2rem;
        border-radius: 16px;
        margin-bottom: 1.5rem;
        border: 1px solid rgba(99, 102, 241, 0.2);
        box-shadow: 0 4px 24px rgba(0, 0, 0, 0.15);
    }
    
    .header-title {
        color: #f8fafc;
        font-size: 1.75rem;
        font-weight: 700;
        margin: 0;
        letter-spacing: -0.02em;
    }
    
    .header-subtitle {
        color: #94a3b8;
        font-size: 0.9rem;
        margin-top: 0.5rem;
        font-weight: 400;
    }
    
    .header-badge {
        display: inline-block;
        background: rgba(99, 102, 241, 0.15);
        color: #818cf8;
        padding: 0.25rem 0.75rem;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 500;
        margin-top: 0.75rem;
        border: 1px solid rgba(99, 102, 241, 0.2);
    }
    
    /* Starter questions */
    .starter-container {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin: 1rem 0;
    }
    
    /* Source footnote */
    .source-footnote {
        color: #64748b;
        font-size: 0.75rem;
        margin-top: 0.5rem;
        padding-top: 0.5rem;
        border-top: 1px solid rgba(100, 116, 139, 0.15);
    }
    
    /* Chat messages */
    .stChatMessage {
        font-family: 'Inter', sans-serif !important;
    }
    
    /* Thinking indicator */
    .thinking-dot {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #818cf8;
        animation: pulse 1.5s ease-in-out infinite;
    }
    
    @keyframes pulse {
        0%, 100% { opacity: 0.3; }
        50% { opacity: 1; }
    }
    
    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    
    /* Button styling */
    .stButton > button {
        border-radius: 8px;
        font-family: 'Inter', sans-serif;
        font-weight: 500;
        font-size: 0.85rem;
        padding: 0.5rem 1rem;
        border: 1px solid rgba(99, 102, 241, 0.3);
        background: rgba(99, 102, 241, 0.05);
        color: #c7d2fe;
        transition: all 0.2s ease;
    }
    
    .stButton > button:hover {
        background: rgba(99, 102, 241, 0.15);
        border-color: rgba(99, 102, 241, 0.5);
    }
</style>
""", unsafe_allow_html=True)

# ─── Header ───
st.markdown("""
<div class="header-container">
    <p class="header-title">🦅 Skylark Business Intelligence</p>
    <p class="header-subtitle">Ask questions about your pipeline, work orders, and operations — powered by live monday.com data.</p>
    <span class="header-badge">⚡ Live Data · Deals & Work Orders</span>
</div>
""", unsafe_allow_html=True)

# ─── Session State ───
if "messages" not in st.session_state:
    st.session_state.messages = []
if "agent" not in st.session_state:
    try:
        st.session_state.agent = Agent()
        st.session_state.agent_error = None
    except ValueError as e:
        st.session_state.agent = None
        st.session_state.agent_error = str(e)

# ─── Starter Questions ───
STARTER_QUESTIONS = [
    "How's our pipeline looking for Renewables this quarter?",
    "Which work orders are currently behind schedule or paused?",
    "Give me a leadership update for this quarter",
    "What's the data quality like across our boards?",
    "Which sectors have open deals but no active work orders?",
    "What's the total value of our Mining pipeline?",
]

# Show starters if no messages yet
if not st.session_state.messages:
    st.markdown("**Try one of these to get started:**")
    
    cols = st.columns(2)
    for i, question in enumerate(STARTER_QUESTIONS):
        col = cols[i % 2]
        with col:
            if st.button(question, key=f"starter_{i}", use_container_width=True):
                st.session_state.messages.append({"role": "user", "content": question})
                st.rerun()

# ─── Display Chat History ───
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="🧑‍💼" if msg["role"] == "user" else "🦅"):
        st.markdown(msg["content"])
        
        # Show source footnote for assistant messages
        if msg["role"] == "assistant" and msg.get("boards"):
            boards_str = " + ".join(sorted(msg["boards"]))
            st.markdown(
                f'<div class="source-footnote">📋 Source: {boards_str} board{"s" if len(msg["boards"]) > 1 else ""}</div>',
                unsafe_allow_html=True
            )

# ─── Chat Input ───
if prompt := st.chat_input("Ask about your pipeline, operations, or data quality..."):
    # Check for agent
    if st.session_state.agent is None:
        st.error(f"⚠️ {st.session_state.agent_error}")
        st.stop()
    
    # Display user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💼"):
        st.markdown(prompt)
    
    # Generate response
    with st.chat_message("assistant", avatar="🦅"):
        with st.spinner("Querying monday.com and analyzing..."):
            try:
                response_text, boards_queried = st.session_state.agent.chat(prompt)
                
                st.markdown(response_text)
                
                # Source footnote
                if boards_queried:
                    boards_str = " + ".join(sorted(boards_queried))
                    st.markdown(
                        f'<div class="source-footnote">📋 Source: {boards_str} board{"s" if len(boards_queried) > 1 else ""}</div>',
                        unsafe_allow_html=True
                    )
                
                # Save to history
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": response_text,
                    "boards": boards_queried
                })
                
            except Exception as e:
                error_msg = f"Something went wrong: {str(e)}\n\nTry again in a moment, or rephrase your question."
                st.error(error_msg)
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_msg,
                    "boards": set()
                })

# ─── Sidebar ───
with st.sidebar:
    st.markdown("### ⚙️ Settings")
    
    if st.button("🔄 Clear Cache", help="Force refresh data from monday.com"):
        clear_cache()
        st.success("Cache cleared — next query will fetch fresh data.")
    
    if st.button("🗑️ New Conversation", help="Clear chat history"):
        st.session_state.messages = []
        if st.session_state.agent:
            st.session_state.agent.reset()
        st.rerun()
    
    st.markdown("---")
    st.markdown("""
    **About**  
    This agent queries your monday.com Deals and Work Orders boards in real time. 
    No data is stored locally — every answer comes from a live API query.
    
    **Boards connected:**
    - 📊 Deal Funnel  
    - 🔧 Work Orders
    
    **Data notes:**
    - ~52% of deals are missing deal value
    - ~92% are missing actual close date
    - Tentative Close Date is used for date filtering
    - "This quarter" = current calendar quarter
    """)
