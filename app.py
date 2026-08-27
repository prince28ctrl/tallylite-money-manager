import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date
import sqlite3
import hashlib
import io

# ReportLab modules for PDF Generation
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

# ---------------------------------------------------------
# 1. DATABASE SETUP & HELPER FUNCTIONS
# ---------------------------------------------------------
DB_FILE = "tally_data.db"

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            date TEXT,
            title TEXT,
            type TEXT,
            category TEXT,
            payment_method TEXT,
            amount REAL,
            FOREIGN KEY (username) REFERENCES users (username)
        )
    ''')
    conn.commit()
    conn.close()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def register_user(username, password):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    try:
        c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, hash_password(password)))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def verify_user(username, password):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT password FROM users WHERE username = ?", (username,))
    res = c.fetchone()
    conn.close()
    if res and res[0] == hash_password(password):
        return True
    return False

def load_user_transactions(username):
    conn = sqlite3.connect(DB_FILE)
    # Fetch internal database 'id' alongside data for accurate deletion
    df = pd.read_sql_query(
        "SELECT id, date as Date, title as Title, type as Type, category as Category, payment_method as 'Payment Method', amount as Amount FROM transactions WHERE username = ?",
        conn,
        params=(username,)
    )
    conn.close()
    if not df.empty:
        df["Date"] = pd.to_datetime(df["Date"])
    return df

def save_transaction(username, trans_date, title, trans_type, category, payment_method, amount):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute(
        "INSERT INTO transactions (username, date, title, type, category, payment_method, amount) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (username, str(trans_date), title, trans_type, category, payment_method, amount)
    )
    conn.commit()
    conn.close()

def delete_transaction(trans_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM transactions WHERE id = ?", (trans_id,))
    conn.commit()
    conn.close()

def bulk_save_transactions(username, df):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    for _, row in df.iterrows():
        c.execute(
            "INSERT INTO transactions (username, date, title, type, category, payment_method, amount) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                username,
                pd.to_datetime(row["Date"]).strftime('%Y-%m-%d'),
                row["Title"],
                row["Type"],
                row["Category"],
                row.get("Payment Method", "Other"),
                float(row["Amount"])
            )
        )
    conn.commit()
    conn.close()

def format_inr(number):
    return f"₹{number:,.2f}"

def generate_pdf_report(username, df, total_income, total_expense, net_balance):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
    elements = []
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'TitleStyle', parent=styles['Heading1'], fontSize=18, textColor=colors.HexColor('#0f172a'), spaceAfter=4
    )
    subtitle_style = ParagraphStyle(
        'SubTitleStyle', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#64748b'), spaceAfter=15
    )

    elements.append(Paragraph("TallyLite Financial Statement", title_style))
    elements.append(Paragraph(f"Account Holder: <b>{username}</b> | Generated On: {date.today().strftime('%Y-%m-%d')}", subtitle_style))

    summary_data = [
        ["Total Income", "Total Expenses", "Net Balance"],
        [format_inr(total_income), format_inr(total_expense), format_inr(net_balance)]
    ]
    summary_table = Table(summary_data, colWidths=[180, 180, 180])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f5f9')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.HexColor('#475569')),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 10),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('TEXTCOLOR', (0,1), (0,1), colors.HexColor('#16a34a')),
        ('TEXTCOLOR', (1,1), (1,1), colors.HexColor('#dc2626')),
        ('TEXTCOLOR', (2,1), (2,1), colors.HexColor('#2563eb')),
        ('FONTNAME', (0,1), (-1,1), 'Helvetica-Bold'),
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 20))

    display_df = df.copy()
    display_df["Date"] = display_df["Date"].dt.strftime('%Y-%m-%d')
    
    table_data = [["Date", "Title / Vendor", "Type", "Category", "Payment Method", "Amount"]]
    for _, row in display_df.iterrows():
        table_data.append([
            row['Date'],
            row['Title'],
            row['Type'],
            row['Category'],
            row['Payment Method'],
            format_inr(row['Amount'])
        ])

    ledger_table = Table(table_data, colWidths=[70, 120, 55, 95, 110, 90])
    ledger_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0f172a')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('ALIGN', (0,0), (-2,-1), 'LEFT'),
        ('ALIGN', (-1,0), (-1,-1), 'RIGHT'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
    ]))
    
    elements.append(ledger_table)
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()

init_db()

# ---------------------------------------------------------
# 2. APPLICATION CONFIG & SESSION STATE
# ---------------------------------------------------------
st.set_page_config(page_title="TallyLite - Money Manager", page_icon="₹", layout="wide")

if "authenticated_user" not in st.session_state:
    st.session_state.authenticated_user = None

# ---------------------------------------------------------
# 3. AUTHENTICATION UI
# ---------------------------------------------------------
if st.session_state.authenticated_user is None:
    st.title("💰 Welcome to TallyLite")
    tab_login, tab_signup = st.tabs(["🔒 Login", "📝 Sign Up"])

    with tab_login:
        st.subheader("Login to your account")
        login_user = st.text_input("Username", key="login_user")
        login_pass = st.text_input("Password", type="password", key="login_pass")
        if st.button("Login", type="primary"):
            if verify_user(login_user, login_pass):
                st.session_state.authenticated_user = login_user
                st.success("Login successful!")
                st.rerun()
            else:
                st.error("Invalid Username or Password")

    with tab_signup:
        st.subheader("Create a new account")
        new_user = st.text_input("Choose Username", key="new_user")
        new_pass = st.text_input("Choose Password", type="password", key="new_pass")
        confirm_pass = st.text_input("Confirm Password", type="password", key="confirm_pass")
        if st.button("Sign Up"):
            if not new_user or not new_pass:
                st.warning("Please fill in all fields.")
            elif new_pass != confirm_pass:
                st.error("Passwords do not match!")
            else:
                if register_user(new_user, new_pass):
                    st.success("Account created successfully!")
                else:
                    st.error("Username already exists!")

# ---------------------------------------------------------
# 4. MAIN DASHBOARD UI
# ---------------------------------------------------------
else:
    current_user = st.session_state.authenticated_user
    df = load_user_transactions(current_user)

    st.sidebar.title(f"👤 Account: {current_user}")
    if st.sidebar.button("Log Out"):
        st.session_state.authenticated_user = None
        st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.header("📝 Add Entry")
    
    trans_date = st.sidebar.date_input("Date", date.today())
    title = st.sidebar.text_input("Title / Vendor")
    trans_type = st.sidebar.selectbox("Type", ["Income", "Expense"])
    category = st.sidebar.text_input("Category", placeholder="e.g., Groceries, Rent, Salary")
    payment_method = st.sidebar.selectbox(
        "Payment Method", 
        ["UPI (GPay / PhonePe / Paytm)", "Credit Card", "Debit Card", "Bank Transfer / Net Banking", "Cash", "Other"]
    )
    amount = st.sidebar.number_input("Amount (₹)", min_value=0.01, step=10.0)

    if st.sidebar.button("Add Transaction", type="primary"):
        if title and category:
            save_transaction(
                current_user,
                trans_date,
                title,
                trans_type,
                category.strip().capitalize(),
                payment_method,
                amount
            )
            st.sidebar.success("Saved to database!")
            st.rerun()
        else:
            st.sidebar.warning("Please enter both Title and Category.")

    # ---------------------------------------------------------
    # DELETE ENTRY SECTION (NEW)
    # ---------------------------------------------------------
    if not df.empty:
        st.sidebar.markdown("---")
        st.sidebar.header("🗑️ Delete Entry")
        
        # Prepare DataFrame with 1-based Sr. No. indexing matching the UI display table
        sorted_df = df.copy().sort_values(by="Date", ascending=False).reset_index(drop=True)
        sorted_df.index = range(1, len(sorted_df) + 1)

        # Dropdown options formatted as: "Sr. No 1: Title (₹Amount)"
        delete_options = {
            f"Sr. No {idx}: {row['Title']} ({format_inr(row['Amount'])})": row['id']
            for idx, row in sorted_df.iterrows()
        }
        
        selected_option = st.sidebar.selectbox("Select row to delete", list(delete_options.keys()))
        
        if st.sidebar.button("Delete Transaction", type="secondary"):
            target_id = delete_options[selected_option]
            delete_transaction(target_id)
            st.sidebar.success("Transaction deleted successfully!")
            st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.header("📁 Import & Export")
    
    uploaded_file = st.sidebar.file_uploader("Upload Excel File", type=["xlsx", "xls"])
    if uploaded_file is not None:
        try:
            imported_df = pd.read_excel(uploaded_file)
            bulk_save_transactions(current_user, imported_df)
            st.sidebar.success("Excel data imported!")
            st.rerun()
        except Exception as e:
            st.sidebar.error(f"Failed to import: {e}")

    if not df.empty:
        excel_buffer = io.BytesIO()
        df_export = df.drop(columns=["id"]).copy()
        df_export["Date"] = df_export["Date"].dt.strftime('%Y-%m-%d')
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            df_export.to_excel(writer, index=False, sheet_name='Transactions')
        
        st.sidebar.download_button(
            label="📊 Export Excel Report",
            data=excel_buffer.getvalue(),
            file_name=f"{current_user}_statement.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        total_income = df[df["Type"] == "Income"]["Amount"].sum()
        total_expense = df[df["Type"] == "Expense"]["Amount"].sum()
        net_balance = total_income - total_expense
        
        pdf_data = generate_pdf_report(current_user, df, total_income, total_expense, net_balance)
        st.sidebar.download_button(
            label="📄 Export PDF Statement",
            data=pdf_data,
            file_name=f"{current_user}_statement.pdf",
            mime="application/pdf"
        )

    st.title("📊 Financial Overview")
    
    if df.empty:
        st.info("No records found in database. Use the sidebar to add your first transaction.")
    else:
        total_income = df[df["Type"] == "Income"]["Amount"].sum()
        total_expense = df[df["Type"] == "Expense"]["Amount"].sum()
        net_balance = total_income - total_expense

        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.markdown(f"""
                <div style="padding: 12px; border-radius: 8px; background-color: rgba(255,255,255,0.05);">
                    <p style="margin: 0; font-size: 14px; opacity: 0.8;">Total Income</p>
                    <p style="margin: 0; font-size: 28px; font-weight: bold; color: #2ecc71;">↑ {format_inr(total_income)}</p>
                </div>
            """, unsafe_allow_html=True)

        with col2:
            st.markdown(f"""
                <div style="padding: 12px; border-radius: 8px; background-color: rgba(255,255,255,0.05);">
                    <p style="margin: 0; font-size: 14px; opacity: 0.8;">Total Expense</p>
                    <p style="margin: 0; font-size: 28px; font-weight: bold; color: #e74c3c;">↓ {format_inr(total_expense)}</p>
                </div>
            """, unsafe_allow_html=True)

        with col3:
            net_color = "#2ecc71" if net_balance >= 0 else "#e74c3c"
            net_arrow = "↑" if net_balance >= 0 else "↓"
            st.markdown(f"""
                <div style="padding: 12px; border-radius: 8px; background-color: rgba(255,255,255,0.05);">
                    <p style="margin: 0; font-size: 14px; opacity: 0.8;">Net Balance</p>
                    <p style="margin: 0; font-size: 28px; font-weight: bold; color: {net_color};">{net_arrow} {format_inr(net_balance)}</p>
                </div>
            """, unsafe_allow_html=True)

        st.markdown("---")

        col_pie, col_bar = st.columns(2)

        with col_pie:
            st.subheader("Expenses by Category")
            expense_df = df[df["Type"] == "Expense"]
            if not expense_df.empty:
                fig_pie = px.pie(
                    expense_df, 
                    values="Amount", 
                    names="Category", 
                    hole=0.4,
                    color_discrete_sequence=px.colors.qualitative.Set3
                )
                fig_pie.update_traces(textinfo="label+percent", hovertemplate="%{label}: ₹%{value:,.2f}")
                st.plotly_chart(fig_pie, use_container_width=True)
            else:
                st.write("No expense records logged yet.")

        with col_bar:
            st.subheader("Expenses by Payment Method")
            if not expense_df.empty:
                pay_df = expense_df.groupby("Payment Method")["Amount"].sum().reset_index()
                fig_bar = px.bar(
                    pay_df,
                    x="Payment Method",
                    y="Amount",
                    text_auto=".2f",
                    color="Payment Method",
                    color_discrete_sequence=px.colors.qualitative.Bold
                )
                fig_bar.update_layout(yaxis_title="Amount (₹)", showlegend=False)
                st.plotly_chart(fig_bar, use_container_width=True)
            else:
                st.write("No payment data available.")

        # ---------------------------------------------------------
        # GRAPHICAL REPRESENTATION: INCOME VS EXPENSE (NEW)
        # ---------------------------------------------------------
        st.subheader("Income vs Expense Comparison & Trend")
        
        tab_bar, tab_line = st.tabs(["📊 Total Comparison (Bar Chart)", "📈 Timeline Trend (Line Chart)"])
        
        with tab_bar:
            summary_df = pd.DataFrame({
                "Type": ["Income", "Expense"],
                "Amount": [total_income, total_expense]
            })
            fig_compare = px.bar(
                summary_df,
                x="Type",
                y="Amount",
                color="Type",
                text_auto=".2f",
                color_discrete_map={"Income": "#2ecc71", "Expense": "#e74c3c"}
            )
            fig_compare.update_layout(yaxis_title="Amount (₹)", showlegend=False)
            st.plotly_chart(fig_compare, use_container_width=True)

        with tab_line:
            daily_df = df.groupby(["Date", "Type"])["Amount"].sum().reset_index()
            fig_line = px.line(
                daily_df, 
                x="Date", 
                y="Amount", 
                color="Type", 
                markers=True,
                color_discrete_map={"Income": "#2ecc71", "Expense": "#e74c3c"}
            )
            fig_line.update_layout(yaxis_title="Amount (₹)")
            st.plotly_chart(fig_line, use_container_width=True)

        # ---------------------------------------------------------
        # TRANSACTION RECORDS TABLE
        # ---------------------------------------------------------
        st.subheader("Transaction Records")
        display_df = df.drop(columns=["id"]).copy().sort_values(by="Date", ascending=False)
        display_df["Amount"] = display_df["Amount"].apply(lambda x: format_inr(x))
        
        display_df.index = range(1, len(display_df) + 1)
        display_df.index.name = "Sr. No."
        
        st.dataframe(display_df, use_container_width=True)
