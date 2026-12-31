
-- QUERY 1: Top 10 products by quantity added to carts

SELECT
    p.product_id,
    p.title,
    p.category,
    SUM(f.quantity) AS total_quantity
FROM dim_product p
JOIN fact_cart_items f
    ON p.product_id = f.product_id
GROUP BY p.product_id, p.title, p.category
ORDER BY total_quantity DESC
LIMIT 10;


-- QUERY 2: Top 10 customers by total cart value

SELECT
    c.user_id,
    c.first_name,
    c.last_name,
    c.email,
    ROUND(SUM(f.line_total), 2) AS total_cart_value
FROM dim_customer c
JOIN fact_cart_items f
    ON c.user_id = f.user_id
GROUP BY
    c.user_id,
    c.first_name,
    c.last_name,
    c.email
ORDER BY total_cart_value DESC
LIMIT 10;


-- QUERY 3: Overall cart statistics

SELECT
    COUNT(*) AS total_carts,
    ROUND(SUM(cart_value), 2) AS total_cart_value,
    ROUND(AVG(cart_value), 2) AS average_cart_value
FROM (
    SELECT
        cart_id,
        SUM(line_total) AS cart_value
    FROM fact_cart_items
    GROUP BY cart_id
);


-- QUERY 4: Category-wise product performance

SELECT
    p.category,
    COUNT(DISTINCT p.product_id) AS number_of_products,
    SUM(f.quantity) AS total_quantity,
    ROUND(SUM(f.line_total), 2) AS total_value
FROM dim_product p
JOIN fact_cart_items f
    ON p.product_id = f.product_id
GROUP BY p.category
ORDER BY total_value DESC;


-- QUERY 5: Discount analysis by product

SELECT
    p.product_id,
    p.title,
    ROUND(AVG(f.discount_percentage), 2) AS average_discount_percentage,
    ROUND(SUM(f.line_total - f.discounted_total), 2)
        AS total_discount_amount,
    ROUND(SUM(f.discounted_total), 2) AS total_discounted_value
FROM dim_product p
JOIN fact_cart_items f
    ON p.product_id = f.product_id
GROUP BY p.product_id, p.title
ORDER BY total_discount_amount DESC
LIMIT 10;
