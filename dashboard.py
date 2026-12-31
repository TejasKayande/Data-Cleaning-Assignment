

import io
import os

import boto3
import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

from dotenv import load_dotenv


# --------------------------------------------------
# Configuration
# --------------------------------------------------

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
S3_BUCKET = os.getenv("S3_BUCKET")

st.set_page_config(
    page_title="Data Analytics Dashboard",
    page_icon="📊",
    layout="wide",
)


# --------------------------------------------------
# Load Gold datasets from S3
# --------------------------------------------------

@st.cache_data(ttl=300)
def load_gold_data():

    s3 = boto3.client(
        "s3",
        region_name=AWS_REGION,
    )

    datasets = {
        "dim_product": "gold/dim_product/dim_product.parquet",
        "dim_customer": "gold/dim_customer/dim_customer.parquet",
        "fact_cart_items": "gold/fact_cart_items/fact_cart_items.parquet",
    }

    data = {}

    for table_name, key in datasets.items():

        response = s3.get_object(
            Bucket=S3_BUCKET,
            Key=key,
        )

        buffer = io.BytesIO(
            response["Body"].read()
        )

        data[table_name] = pd.read_parquet(buffer)

    return data


# --------------------------------------------------
# Initialize DuckDB
# --------------------------------------------------

def create_connection(data):

    con = duckdb.connect(database=":memory:")

    for table_name, dataframe in data.items():

        con.register(
            table_name,
            dataframe,
        )

    return con


# --------------------------------------------------
# Main Application
# --------------------------------------------------

def main():

    if not S3_BUCKET:
        st.error("S3_BUCKET is missing from .env")
        st.stop()

    st.title("Data Analytics Dashboard")

    st.caption(
        "Analytics powered by AWS S3, Parquet and DuckDB"
    )

    # Load datasets

    try:
        data = load_gold_data()
        con = create_connection(data)

    except Exception as error:
        st.error(f"Failed to load Gold datasets: {error}")
        st.stop()

    products = data["dim_product"]

    # --------------------------------------------------
    # Sidebar filters
    # --------------------------------------------------

    st.sidebar.header("Filters")

    categories = ["All"] + sorted(
        products["category"].dropna().unique().tolist()
    )

    selected_category = st.sidebar.selectbox(
        "Product Category",
        categories,
    )

    brands = ["All"] + sorted(
        products["brand"].dropna().unique().tolist()
    )

    selected_brand = st.sidebar.selectbox(
        "Brand",
        brands,
    )

    # --------------------------------------------------
    # SQL filter
    # --------------------------------------------------

    conditions = []
    params = []

    if selected_category != "All":
        conditions.append("p.category = ?")
        params.append(selected_category)

    if selected_brand != "All":
        conditions.append("p.brand = ?")
        params.append(selected_brand)

    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # --------------------------------------------------
    # KPI metrics
    # --------------------------------------------------

    st.header("Business Overview")

    metrics = con.execute(
        f"""
        SELECT
            COUNT(DISTINCT p.product_id),
            COUNT(DISTINCT f.user_id),
            COUNT(DISTINCT f.cart_id),
            COALESCE(SUM(f.quantity), 0),
            COALESCE(SUM(f.line_total), 0),
            COALESCE(SUM(f.discounted_total), 0)

        FROM fact_cart_items f

        JOIN dim_product p
            ON f.product_id = p.product_id

        {where_clause}
        """,
        params,
    ).fetchone()

    col1, col2, col3 = st.columns(3)

    col1.metric("Products", f"{metrics[0]:,}")
    col2.metric("Customers", f"{metrics[1]:,}")
    col3.metric("Carts", f"{metrics[2]:,}")

    col4, col5, col6 = st.columns(3)

    col4.metric("Units Purchased", f"{metrics[3]:,.0f}")

    col5.metric(
        "Gross Cart Item Value",
        f"${metrics[4]:,.2f}",
    )

    col6.metric(
        "Discounted Cart Item Value",
        f"${metrics[5]:,.2f}",
    )

    st.divider()

    # --------------------------------------------------
    # Revenue by category
    # --------------------------------------------------

    st.header("Sales Analytics")

    category_data = con.execute(
        f"""
        SELECT
            p.category,
            SUM(f.line_total) AS gross_revenue,
            SUM(f.discounted_total) AS discounted_revenue

        FROM fact_cart_items f

        JOIN dim_product p
            ON f.product_id = p.product_id

        {where_clause}

        GROUP BY p.category

        ORDER BY gross_revenue DESC
        """,
        params,
    ).df()

    if not category_data.empty:

        fig = px.bar(
            category_data,
            x="category",
            y="gross_revenue",
            title="Gross Value by Product Category",
            labels={
                "category": "Category",
                "gross_revenue": "Gross Value ($)",
            },
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
        )

    # --------------------------------------------------
    # Top products
    # --------------------------------------------------

    st.header("Product Analytics")

    top_products = con.execute(
        f"""
        SELECT
            p.title,
            p.category,
            SUM(f.quantity) AS units_sold,
            SUM(f.line_total) AS gross_revenue

        FROM fact_cart_items f

        JOIN dim_product p
            ON f.product_id = p.product_id

        {where_clause}

        GROUP BY
            p.product_id,
            p.title,
            p.category

        ORDER BY units_sold DESC

        LIMIT 10
        """,
        params,
    ).df()

    col1, col2 = st.columns(2)

    with col1:

        st.subheader("Top 10 Products")

        if not top_products.empty:

            fig = px.bar(
                top_products,
                x="units_sold",
                y="title",
                orientation="h",
                title="Products by Units Purchased",
            )

            fig.update_layout(
                yaxis={"categoryorder": "total ascending"}
            )

            st.plotly_chart(
                fig,
                use_container_width=True,
            )

    with col2:

        st.subheader("Product Details")

        st.dataframe(
            top_products,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()

    # --------------------------------------------------
    # Customer Analytics
    # --------------------------------------------------

    st.header("Customer Analytics")

    customer_data = con.execute(
        f"""
        SELECT
            c.user_id,
            c.first_name,
            c.last_name,
            COUNT(DISTINCT f.cart_id) AS total_carts,
            SUM(f.line_total) AS gross_spending

        FROM fact_cart_items f

        JOIN dim_customer c
            ON f.user_id = c.user_id

        JOIN dim_product p
            ON f.product_id = p.product_id

        {where_clause}

        GROUP BY
            c.user_id,
            c.first_name,
            c.last_name

        ORDER BY gross_spending DESC

        LIMIT 10
        """,
        params,
    ).df()

    st.subheader("Top Customers by Spending")

    st.dataframe(
        customer_data,
        use_container_width=True,
        hide_index=True,
    )

    st.divider()

    # --------------------------------------------------
    # Data Explorer
    # --------------------------------------------------

    st.header("Data Explorer")

    selected_table = st.selectbox(
        "Select Gold Dataset",
        [
            "dim_product",
            "dim_customer",
            "fact_cart_items",
        ],
    )

    st.dataframe(
        data[selected_table],
        use_container_width=True,
        hide_index=True,
    )

    st.caption(
        "Data is loaded from AWS S3 Gold Parquet datasets."
    )


if __name__ == "__main__":
    main()
