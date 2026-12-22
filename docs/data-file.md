# Data file: `Data/competitor_data.pkl`

Made by `build_pickle.py` from the workbook. It is a Python dict; the tables are pandas DataFrames in `["tables"]`:

```python
from competitors import schema
tables = schema.load()["tables"]
tables["reviews"].final_rating.max()      # never above 5
```

A pickle can run code when it is opened, so `schema.load()` accepts only the parts a table needs. Don't open a stranger's file with
`pickle.load` or `pandas.read_pickle`.

| Table | One row per | Main columns |
|---|---|---|
| `hotels` | hotel with at least one review | `avg_room_price`, `avg_rating`, `adjusted_rating`, `price_category`, `rating_category`, `category` |
| `reviews` | review | `final_rating` (1 to 5), `stars`, `sentiment`, `source`, `date`, `text`, `english`, `analysed`, `traveller`, `owner_replied`, `sub_*` |
| `mentions` | review and theme | `theme`, `tone`, `polarity` (-1 to 1), `snippet` (the critical words, if Negative) |
| `issues` | review and specific issue | `issue`, `theme`, `snippet` |
| `distributions` | hotel, distribution and bucket | `n`, `share`; shares of one hotel and distribution add up to 1 |

`competitors/schema.py` holds the exact types and allowed values. A file that breaks them is not saved.

## Rules

* **final_rating**: scores out of 10 are halved, then kept between 1 and 5 (Booking.com's 1/10 counts as 1 star).
* **sentiment**: 4 stars and more is Positive, 2 and less Negative, the rest Neutral.
* **tone** of a theme: Negative when any part of the review criticises it, even if another part praises it.
* **adjusted_rating**: the hotel's average as if all hotels had the same mix of review sites. Model: points lost
  (5 - rating) = hotel level x site level, fitted to the totals per hotel and per site.
* **price_category**: from `avg_room_price` (Budget under 6,000; Mid-range 6,000 to 12,000; Premium 12,000 and more, in
  rupees). Hotels without a price are "Price not listed"; no price is guessed.
* **rating_category**: from `adjusted_rating` (Lower rated under 4.5; Well rated 4.5 to 4.7; Top rated 4.7 and more).
  Fewer than 10 reviews: "Too few reviews".

The limits are in `competitors/config.py`.
