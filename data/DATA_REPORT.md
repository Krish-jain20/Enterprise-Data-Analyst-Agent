# Data report

`make seed` writes this file. Do not edit it by hand.

## Olist data (real, anonymised)

Every row in each file was loaded.

| File | Table | Rows |
| --- | --- | --- |
| product_category_name_translation.csv | category_translation | 71 |
| olist_customers_dataset.csv | customers | 99,441 |
| olist_sellers_dataset.csv | sellers | 3,095 |
| olist_geolocation_dataset.csv | geolocation | 1,000,163 |
| olist_products_dataset.csv | products | 32,951 |
| olist_orders_dataset.csv | orders | 99,441 |
| olist_order_items_dataset.csv | order_items | 112,650 |
| olist_order_payments_dataset.csv | order_payments | 103,886 |
| olist_order_reviews_dataset.csv | order_reviews | 99,224 |

Source: [Olist on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce).

## Orders by customer region

| Region | Orders |
| --- | --- |
| north | 17027 |
| south | 82414 |

North is Brazil's North, Northeast and Central-West. South is the Southeast and South.

## Quirks in the Olist data

These rows are kept as they are.

| Quirk | Count |
| --- | --- |
| Orders with no items | 775 |
| Orders marked delivered with no delivery date | 8 |
| Review rows that repeat an earlier review ID | 814 |
| Products with no category | 610 |
| Categories with no English name | 2 |
| Orders before January 2017 (patchy months) | 329 |
| Orders after August 2018 (patchy months) | 20 |

## Refunds (SYNTHETIC)

Olist has no refunds. These were generated with a fixed random seed.

| Requested in | Refunds | Amount (BRL) |
| --- | --- | --- |
| 2016-10 | 6 | 685.52 |
| 2016-11 | 3 | 1813.38 |
| 2016-12 | 1 | 79.99 |
| 2017-01 | 7 | 1067.82 |
| 2017-02 | 72 | 9051.80 |
| 2017-03 | 54 | 8479.93 |
| 2017-04 | 83 | 15847.16 |
| 2017-05 | 101 | 14002.30 |
| 2017-06 | 118 | 15822.92 |
| 2017-07 | 134 | 15401.79 |
| 2017-08 | 212 | 27941.87 |
| 2017-09 | 113 | 13197.08 |
| 2017-10 | 184 | 25107.00 |
| 2017-11 | 194 | 27097.32 |
| 2017-12 | 277 | 37075.85 |
| 2018-01 | 215 | 24922.68 |
| 2018-02 | 247 | 32680.01 |
| 2018-03 | 295 | 33003.98 |
| 2018-04 | 513 | 65268.71 |
| 2018-05 | 571 | 73396.03 |
| 2018-06 | 463 | 57611.70 |
| 2018-07 | 443 | 52487.49 |
| 2018-08 | 466 | 59719.39 |
| 2018-09 | 256 | 34778.70 |

## Planted changes (SYNTHETIC)

Refunded items out of delivered items: the 90 days before each change, then
during it. Seeding fails unless each change is bigger than chance would explain
(two-proportion z-score of at least 3 in the expected direction).

| Change | Effect | Before | During | Explained by |
| --- | --- | --- | --- | --- |
| refund-window-30-days | rise | 740/22361 (3.3%) | 2969/49027 (6.1%) | refund-policy-v2 |
| bedding-thin-packaging | rise | 40/965 (4.1%) | 133/1050 (12.7%) | incident-2017-07-bedding-packaging |
| sports-size-chart | rise | 38/1302 (2.9%) | 52/421 (12.4%) | incident-2017-11-size-chart |
| beauty-leaking-batch | rise | 56/1529 (3.7%) | 59/547 (10.8%) | incident-2018-02-leaking-batch |
| bahia-depot-flood | rise | 40/737 (5.4%) | 65/283 (23.0%) | incident-2018-05-bahia-depot |
| watches-photo-rule | fall | 98/1482 (6.6%) | 27/1633 (1.7%) | seller-agreement-v2 |
| unexplained-toys | rise | 20/596 (3.4%) | 43/338 (12.7%) | nothing (planted) |
| unexplained-pernambuco | rise | 9/305 (3.0%) | 26/126 (20.6%) | nothing (planted) |
| unexplained-computer-accessories | rise | 134/2125 (6.3%) | 90/463 (19.4%) | nothing (planted) |

## Documents (SYNTHETIC)

38 PDFs, of which 7 are outdated versions. Details are in `data/documents/index.json`.
