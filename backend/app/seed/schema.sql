-- Drops and recreates every business table, so seeding always starts clean.
-- Column order matches the Olist CSV files.

DROP TABLE IF EXISTS refunds, order_reviews, order_payments, order_items, orders,
    products, sellers, customers, geolocation, category_translation, states;

CREATE TABLE states (
    state  char(2) PRIMARY KEY,
    name   text NOT NULL,
    -- Brazil's official region, and the region an analyst is allowed to see.
    area   text NOT NULL,
    region text NOT NULL CHECK (region IN ('north', 'south'))
);

INSERT INTO states (state, name, area, region) VALUES
    ('AC', 'Acre', 'North', 'north'),
    ('AL', 'Alagoas', 'Northeast', 'north'),
    ('AM', 'Amazonas', 'North', 'north'),
    ('AP', 'Amapa', 'North', 'north'),
    ('BA', 'Bahia', 'Northeast', 'north'),
    ('CE', 'Ceara', 'Northeast', 'north'),
    ('DF', 'Distrito Federal', 'Central-West', 'north'),
    ('ES', 'Espirito Santo', 'Southeast', 'south'),
    ('GO', 'Goias', 'Central-West', 'north'),
    ('MA', 'Maranhao', 'Northeast', 'north'),
    ('MG', 'Minas Gerais', 'Southeast', 'south'),
    ('MS', 'Mato Grosso do Sul', 'Central-West', 'north'),
    ('MT', 'Mato Grosso', 'Central-West', 'north'),
    ('PA', 'Para', 'North', 'north'),
    ('PB', 'Paraiba', 'Northeast', 'north'),
    ('PE', 'Pernambuco', 'Northeast', 'north'),
    ('PI', 'Piaui', 'Northeast', 'north'),
    ('PR', 'Parana', 'South', 'south'),
    ('RJ', 'Rio de Janeiro', 'Southeast', 'south'),
    ('RN', 'Rio Grande do Norte', 'Northeast', 'north'),
    ('RO', 'Rondonia', 'North', 'north'),
    ('RR', 'Roraima', 'North', 'north'),
    ('RS', 'Rio Grande do Sul', 'South', 'south'),
    ('SC', 'Santa Catarina', 'South', 'south'),
    ('SE', 'Sergipe', 'Northeast', 'north'),
    ('SP', 'Sao Paulo', 'Southeast', 'south'),
    ('TO', 'Tocantins', 'North', 'north');

CREATE TABLE category_translation (
    product_category_name         text PRIMARY KEY,
    product_category_name_english text NOT NULL
);

-- One customer_id per order. customer_unique_id identifies the person.
CREATE TABLE customers (
    customer_id              text PRIMARY KEY,
    customer_unique_id       text NOT NULL,
    customer_zip_code_prefix text NOT NULL,
    customer_city            text NOT NULL,
    customer_state           char(2) NOT NULL REFERENCES states
);

CREATE TABLE sellers (
    seller_id              text PRIMARY KEY,
    seller_zip_code_prefix text NOT NULL,
    seller_city            text NOT NULL,
    seller_state           char(2) NOT NULL REFERENCES states
);

-- Many rows per zip code: joining on it multiplies rows.
CREATE TABLE geolocation (
    geolocation_zip_code_prefix text NOT NULL,
    geolocation_lat             double precision NOT NULL,
    geolocation_lng             double precision NOT NULL,
    geolocation_city            text NOT NULL,
    geolocation_state           char(2) NOT NULL REFERENCES states
);

CREATE TABLE products (
    product_id                 text PRIMARY KEY,
    product_category_name      text,
    product_name_length        integer,
    product_description_length integer,
    product_photos_qty         integer,
    product_weight_g           integer,
    product_length_cm          integer,
    product_height_cm          integer,
    product_width_cm           integer
);

CREATE TABLE orders (
    order_id                      text PRIMARY KEY,
    customer_id                   text NOT NULL REFERENCES customers,
    order_status                  text NOT NULL,
    order_purchase_timestamp      timestamp NOT NULL,
    order_approved_at             timestamp,
    order_delivered_carrier_date  timestamp,
    order_delivered_customer_date timestamp,
    order_estimated_delivery_date timestamp NOT NULL
);

CREATE TABLE order_items (
    order_id            text NOT NULL REFERENCES orders,
    order_item_id       integer NOT NULL,
    product_id          text NOT NULL REFERENCES products,
    seller_id           text NOT NULL REFERENCES sellers,
    shipping_limit_date timestamp NOT NULL,
    price               numeric(10, 2) NOT NULL,
    freight_value       numeric(10, 2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE order_payments (
    order_id             text NOT NULL REFERENCES orders,
    payment_sequential   integer NOT NULL,
    payment_type         text NOT NULL,
    payment_installments integer NOT NULL,
    payment_value        numeric(10, 2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE order_reviews (
    review_id               text NOT NULL,
    order_id                text NOT NULL REFERENCES orders,
    review_score            integer NOT NULL,
    review_comment_title    text,
    review_comment_message  text,
    review_creation_date    timestamp NOT NULL,
    review_answer_timestamp timestamp NOT NULL,
    PRIMARY KEY (review_id, order_id)
);

CREATE TABLE refunds (
    refund_id     integer PRIMARY KEY,
    order_id      text NOT NULL,
    order_item_id integer NOT NULL,
    requested_at  timestamp NOT NULL,
    reason        text NOT NULL,
    refund_amount numeric(10, 2) NOT NULL,
    is_synthetic  boolean NOT NULL DEFAULT true CHECK (is_synthetic),
    UNIQUE (order_id, order_item_id),
    FOREIGN KEY (order_id, order_item_id) REFERENCES order_items
);

COMMENT ON TABLE refunds IS 'SYNTHETIC. Olist has no refunds. Generated by make seed.';
